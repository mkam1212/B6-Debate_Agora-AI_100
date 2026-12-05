"""Free, one-entry-per-verified-account giveaway with transactional inventory."""
import hmac
import json
import secrets
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import jsonify, request, session, render_template, abort
from .account_api import AccountError, _require_user, _email, _rate_limit
from .commerce import payload, credit, grant_promotion_due, queue_mail, PLANS
from .db import get_db, WRITE_LOCK
from .config import scoped_path
from .views import _public_prefix
from .admin_console import _require_admin, _audit
from .admin_auth import admin_path

EVENT_ID='launch-2026-12-04'
TZ=ZoneInfo('America/Vancouver')


def event_info(db):
    row=db.execute('SELECT * FROM giveaway_events WHERE id=?',(EVENT_ID,)).fetchone()
    if not row:
        raise AccountError('The giveaway is not available yet.',503)
    return dict(row)


def probabilities(event, prizes):
    available=[p for p in prizes if p['weight']>0 and (p['stock'] is None or p['claimed']<p['stock'])]
    total=sum(p['weight'] for p in available)
    return {p['id']:((100-event['thanks_percent'])*p['weight']/total if p in available and total else 0) for p in prizes}


def result_info(db,row):
    if not row:
        return None
    prize=db.execute('SELECT * FROM giveaway_prizes WHERE id=?',(row['prize_id'],)).fetchone() if row['prize_id'] else None
    return {'id':row['id'],'prize':prize['id'] if prize else 'thanks','label':prize['label'] if prize else 'Thanks for being here',
            'kind':prize['kind'] if prize else 'thanks','value':prize['value'] if prize else 0,
            'claimCode':row['claim_code'], 'contactSaved':bool(row['contact_email']), 'fulfilled':bool(row['fulfilled_at'])}


def draw(user, revision=None):
    db=get_db()
    _rate_limit('giveaway:'+user['id'],20,3600)
    with WRITE_LOCK:
        db.execute('BEGIN IMMEDIATE')
        try:
            previous=db.execute('SELECT * FROM giveaway_entries WHERE event_id=? AND user_id=?',(EVENT_ID,user['id'])).fetchone()
            if previous:
                result=result_info(db,previous); db.commit(); return result
            event=event_info(db); now=int(time.time())
            if revision is not None and revision != event['revision']:
                raise AccountError('The prize pool changed. Review the updated odds and spin again.',409)
            if not event['enabled'] or not event['starts_at']<=now<event['ends_at']:
                raise AccountError('The giveaway is not open right now.',409)
            count=db.execute('SELECT COUNT(*) FROM giveaway_entries WHERE event_id=?',(EVENT_ID,)).fetchone()[0]
            if count>=event['max_entries']:
                raise AccountError('All giveaway entries have been used. Thanks for joining us.',409)
            prizes=[dict(r) for r in db.execute('SELECT * FROM giveaway_prizes WHERE event_id=? AND retired=0 AND weight>0 AND (stock IS NULL OR claimed<stock) ORDER BY position',(EVENT_ID,))]
            if not prizes:
                raise AccountError('The giveaway is paused while prizes are updated.',409)
            prize=None
            if secrets.randbelow(100)>=event['thanks_percent']:
                ticket=secrets.randbelow(sum(p['weight'] for p in prizes))
                for candidate in prizes:
                    ticket-=candidate['weight']
                    if ticket<0:
                        prize=candidate; break
            eid=secrets.token_hex(16)
            code='DA-'+secrets.token_hex(5).upper() if prize and prize['kind'] in ('cash','candy') else None
            db.execute('INSERT INTO giveaway_entries(id,event_id,user_id,prize_id,claim_code,created_at) VALUES (?,?,?,?,?,?)',
                       (eid,EVENT_ID,user['id'],prize['id'] if prize else None,code,now))
            if prize:
                changed=db.execute('UPDATE giveaway_prizes SET claimed=claimed+1 WHERE id=? AND (stock IS NULL OR claimed<stock)',(prize['id'],)).rowcount
                if not changed:
                    raise AccountError('The prize pool changed. Please try again.',409)
                if prize['kind']=='credits':
                    credit(db,user['id'],'giveaway',eid,prize['value'])
                elif prize['kind']=='membership':
                    db.execute('INSERT INTO promotional_memberships(id,user_id,plan,starts_at,months) VALUES (?,?,?,?,?)',(eid,user['id'],'explore',now,prize['value']))
                    grant_promotion_due(db,user['id'],now)
                queue_mail(db,'prize:'+eid,user['id'],'prize',{'label':prize['label'],'kind':prize['kind'],'claimCode':code,'months':prize['value'] if prize['kind']=='membership' else 0})
            row=db.execute('SELECT * FROM giveaway_entries WHERE id=?',(eid,)).fetchone()
            result=result_info(db,row); db.commit(); return result
        except BaseException:
            db.rollback(); raise


def _integer(value,low,high):
    try:
        if isinstance(value,bool) or str(int(value))!=str(value): raise ValueError()
        value=int(value)
    except (ValueError,TypeError):
        raise AccountError('Enter whole numbers.') from None
    if not low<=value<=high: raise AccountError(f'Choose a value between {low} and {high}.')
    return value


def register_giveaway_routes(app):
    prefix=app.config['URL_PREFIX']

    @app.get(scoped_path(prefix,'api/giveaway'))
    def giveaway_info():
        from .account_api import current_user
        db=get_db(); event=event_info(db); user=current_user()
        prizes=[dict(row) for row in db.execute('SELECT * FROM giveaway_prizes WHERE event_id=? AND retired=0 ORDER BY position',(EVENT_ID,))]
        chances=probabilities(event,prizes)
        count=db.execute('SELECT COUNT(*) FROM giveaway_entries WHERE event_id=?',(EVENT_ID,)).fetchone()[0]
        now=int(time.time())
        state='paused' if not event['enabled'] else 'upcoming' if now<event['starts_at'] else 'closed' if now>=event['ends_at'] or count>=event['max_entries'] else 'open'
        row=db.execute('SELECT * FROM giveaway_entries WHERE event_id=? AND user_id=?',(EVENT_ID,user['id'])).fetchone() if user else None
        return jsonify(title=event['title'],state=state,startsAt=event['starts_at'],endsAt=event['ends_at'],serverTime=now,revision=event['revision'],
            entriesLeft=max(0,event['max_entries']-count),thanksPercent=event['thanks_percent'],result=result_info(db,row),
            prizes=[{'id':p['id'],'label':p['label'],'kind':p['kind'],'probability':round(chances[p['id']],4),'remaining':None if p['stock'] is None else p['stock']-p['claimed']} for p in prizes])

    @app.post(scoped_path(prefix,'api/giveaway/spin'))
    def giveaway_spin():
        user=_require_user(); data=payload()
        return jsonify(result=draw(user, _integer(data.get('revision'),1,1_000_000)))

    @app.post(scoped_path(prefix,'api/giveaway/claim'))
    def giveaway_claim():
        user=_require_user(); data=payload(); email=_email(data)
        _rate_limit('prize-claim:'+user['id'],10,3600)
        db=get_db()
        with WRITE_LOCK:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("SELECT e.* FROM giveaway_entries e JOIN giveaway_prizes p ON p.id=e.prize_id WHERE e.event_id=? AND e.user_id=? AND p.kind='cash'",(EVENT_ID,user['id'])).fetchone()
            if not row: raise AccountError('There is no cash prize to claim.',404)
            if row['fulfilled_at']: raise AccountError('This prize has already been sent.',409)
            db.execute('UPDATE giveaway_entries SET contact_email=? WHERE id=?',(email,row['id']))
            db.commit()
        return jsonify(saved=True)

    admin=scoped_path(prefix,admin_path(app.config)+'/commerce')

    @app.get(admin)
    def commerce_admin():
        actor=_require_admin(); db=get_db()
        session.setdefault('csrf',secrets.token_urlsafe(32))
        with WRITE_LOCK:
            _audit(db,actor,'view_commerce'); db.commit()
        event=event_info(db)
        event['start_local']=datetime.fromtimestamp(event['starts_at'],TZ).strftime('%Y-%m-%dT%H:%M')
        event['end_local']=datetime.fromtimestamp(event['ends_at'],TZ).strftime('%Y-%m-%dT%H:%M')
        prizes=[dict(r) for r in db.execute('SELECT * FROM giveaway_prizes WHERE retired=0 ORDER BY position')]
        entries=[dict(r) for r in db.execute('SELECT e.id,e.claim_code,e.contact_email,e.fulfilled_at,e.created_at,u.name,u.email,p.label,p.kind FROM giveaway_entries e JOIN account_users u ON u.id=e.user_id LEFT JOIN giveaway_prizes p ON p.id=e.prize_id ORDER BY e.created_at DESC LIMIT 300')]
        subscriptions=[dict(r) for r in db.execute('SELECT s.*,u.name,u.email FROM billing_subscriptions s JOIN account_users u ON u.id=s.user_id ORDER BY s.updated_at DESC LIMIT 100')]
        donations=[dict(r) for r in db.execute("SELECT o.amount,o.created_at,u.name FROM billing_orders o JOIN account_users u ON u.id=o.user_id WHERE o.kind='donation' AND o.state='paid' ORDER BY o.created_at DESC LIMIT 100")]
        return render_template('commerce_admin.html',admin_base=scoped_path(_public_prefix(),admin_path()),base=scoped_path(_public_prefix()),csrf=session['csrf'],event=event,prizes=prizes,entries=entries,chances=probabilities(event,prizes),subscriptions=subscriptions,donations=donations,operation=secrets.token_hex(16))

    @app.post(admin)
    def commerce_admin_action():
        actor=_require_admin(); data=payload(); db=get_db()
        op=data.get('operation',''); reason=data.get('reason','')
        if not isinstance(reason,str) or not reason.strip() or len(reason)>300 or not isinstance(op,str) or len(op)!=32 or any(c not in '0123456789abcdef' for c in op):
            raise AccountError('Add a short reason and reopen the form if needed.')
        with WRITE_LOCK:
            db.execute('BEGIN IMMEDIATE')
            try:
                if db.execute('SELECT 1 FROM admin_audit WHERE operation_id=?',(op,)).fetchone():
                    raise AccountError('This form has already been submitted. Refresh the page.',409)
                if data.get('action')=='settings':
                    old=event_info(db)
                    if _integer(data.get('revision'),1,1_000_000)!=old['revision']:
                        raise AccountError('Settings changed. Refresh before saving.',409)
                    thanks=_integer(data.get('thanksPercent'),0,100)
                    count=db.execute('SELECT COUNT(*) FROM giveaway_entries').fetchone()[0]
                    maximum=_integer(data.get('maxEntries'),max(1,count),3000)
                    raw=data.get('prizes')
                    expected=[dict(r) for r in db.execute('SELECT * FROM giveaway_prizes WHERE retired=0 ORDER BY position')]
                    if not isinstance(raw,list) or len(raw)!=len(expected) or any(not isinstance(p,dict) or not isinstance(p.get('id'),str) for p in raw) or {p['id'] for p in raw}!={p['id'] for p in expected}:
                        raise AccountError('The prize list changed. Refresh this page.')
                    changes=[]
                    for p in expected:
                        item=next(x for x in raw if x['id']==p['id'])
                        weight=_integer(item.get('weight'),0,10000)
                        stock=None if item.get('stock') is None else _integer(item['stock'],p['claimed'],3000)
                        if p['kind'] in ('cash','candy','membership') and stock is None:
                            raise AccountError('Physical and membership prizes need a finite stock.')
                        if p['kind']=='cash' and stock!=1:
                            raise AccountError('The CAD $20 prize is limited to one winner.')
                        if p['kind']=='credits' and stock is not None:
                            raise AccountError('Reply rewards must remain available as the fallback prize.')
                        changes.append((weight,stock,p['id']))
                    if not any(weight>0 and pid in ('ten','hundred','thirty') for weight,stock,pid in changes):
                        raise AccountError('Keep at least one reply reward in the pool.')
                    active=data.get('enabled')
                    if type(active)is not bool: raise AccountError('Choose whether the event is open.')
                    for weight,stock,pid in changes:
                        db.execute('UPDATE giveaway_prizes SET weight=?,stock=? WHERE id=?',(weight,stock,pid))
                    db.execute('UPDATE giveaway_events SET thanks_percent=?,max_entries=?,enabled=?,revision=revision+1 WHERE id=?',(thanks,maximum,int(active),EVENT_ID))
                    detail={'reason':reason,'thanksPercent':thanks,'maxEntries':maximum,'enabled':active,'prizes':changes}
                elif data.get('action')=='fulfill':
                    row=db.execute("SELECT e.*,p.kind FROM giveaway_entries e JOIN giveaway_prizes p ON p.id=e.prize_id WHERE e.id=? AND p.kind IN ('cash','candy')",(data.get('entry'),)).fetchone()
                    if not row: raise AccountError('Prize not found.',404)
                    if row['kind']=='cash' and not row['contact_email']: raise AccountError('The winner must supply an e-transfer email first.')
                    if row['fulfilled_at']: raise AccountError('This prize is already marked as delivered.',409)
                    db.execute('UPDATE giveaway_entries SET fulfilled_at=?,fulfilled_by=? WHERE id=?',(int(time.time()),actor['id'],row['id']))
                    detail={'reason':reason,'entry':row['id']}
                else: raise AccountError('Unknown action.')
                _audit(db,actor,'commerce_'+data['action'],EVENT_ID,detail,op)
                db.commit()
            except BaseException:
                db.rollback(); raise
        return jsonify(saved=True)
