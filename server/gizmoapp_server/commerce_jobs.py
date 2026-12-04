"""Run once per minute from the protected production service environment."""
import json
import time
from datetime import datetime
from zoneinfo import ZoneInfo
from flask import current_app, render_template
from .account_email_design import _brand
from .account_invites import _deliver
from .commerce import grant_promotion_due, PLANS, public_origin
from .db import get_db, WRITE_LOCK


def email_content(kind, context):
    brand,attachments=_brand()
    if kind=='membership':
        title='More room for your ideas.'
        intro=f"Your {PLANS[context['plan']]['name']} membership is ready."
        highlight=f"{context['replies']} AI replies added"
        amount=f"CAD ${context['amount']/100:.2f}"
        renewal=datetime.fromtimestamp(context['periodEnd'],ZoneInfo('America/Vancouver')).strftime('%B %d, %Y')
        detail=f'{amount} per month. This paid period ends {renewal}. Manage or cancel renewal in your billing settings.'
        if context.get('managed'):
            detail=f'This paid period ends {renewal}. Your payment receipt, taxes and renewal details are available in your billing settings. You can cancel renewal there at any time.'
        action='Manage membership'; path='membership'
    elif kind=='donation':
        title='A little support. A big thank-you.'
        intro='Thanks for helping good conversations happen.'
        highlight=f"CAD ${context['amount']/100:.2f} received"
        detail='Thank you for your one-time tip for using Debate Agora. It does not add replies or start a subscription. This is a payment confirmation, not a charitable tax receipt.'
        action='Back to the conversation'; path='app'
    else:
        title='A little luck came your way.'
        intro='Thanks for being part of Debate Agora.'
        highlight=context['label']
        if context['kind']=='membership':
            detail=f"Enjoy {context['months']} month(s) of Explore, with 250 replies added each month. No card and no automatic payment. Your first replies are ready."
        elif context['kind']=='credits': detail='Your replies are already in your account. Use them on the website or school workspace.'
        elif context['kind']=='cash': detail='Open your prize page to save your e-transfer email. The organizer will send your CAD $20 prize manually.'
        else: detail='Show your claim code to the organizer at the event to pick up your candy.'
        action='View your prize'; path='spin'
    url=public_origin()+path
    return {'subject':title+' · Debate Agora','text':f"{title}\n\n{intro}\n{highlight}\n{detail}\n"+(f"Claim code: {context['claimCode']}\n" if context.get('claimCode') else '')+f'\n{action}: {url}',
        'html':render_template('emails/commerce.html',**brand,subject=title,preheader=intro,title=title,intro=intro,highlight=highlight,detail=detail,url=url,action=action,claim_code=context.get('claimCode')),
        'attachments':attachments}


def run_jobs():
    db=get_db(); now=int(time.time())
    with WRITE_LOCK:
        db.execute('BEGIN IMMEDIATE')
        for row in db.execute('SELECT DISTINCT user_id FROM promotional_memberships WHERE granted_months<months').fetchall():
            grant_promotion_due(db,row['user_id'],now)
        db.commit()
    if not current_app.config.get('RESEND_API_KEY') or not current_app.config.get('RESEND_FROM_EMAIL'):
        return 0
    sent=0
    for _ in range(30):
        with WRITE_LOCK:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("SELECT m.*,u.email,u.name FROM billing_mail m JOIN account_users u ON u.id=m.user_id WHERE m.state IN ('pending','sending') AND m.next_attempt<=? ORDER BY m.created_at LIMIT 1",(now,)).fetchone()
            if not row:
                db.commit(); break
            payload=row['payload_json']
            if not payload:
                content=email_content(row['kind'],json.loads(row['context_json']))
                payload=json.dumps({'from':current_app.config['RESEND_FROM_EMAIL'],'to':[row['email']],**content})
            db.execute("UPDATE billing_mail SET state='sending',attempts=attempts+1,next_attempt=?,payload_json=? WHERE id=?",(now+300,payload,row['id']))
            db.commit()
        # The transport uses a stable idempotency key and returns no sensitive errors.
        ok=_deliver({'id':'commerce-'+row['id'],'payload_json':payload},current_app.config['RESEND_API_KEY'])
        with WRITE_LOCK:
            db.execute('UPDATE billing_mail SET state=?,next_attempt=? WHERE id=?',('sent' if ok else 'pending',now+min(3600,60*2**min(row['attempts'],6)),row['id']))
            db.commit()
        sent+=int(ok)
    return sent


if __name__=='__main__':
    from . import create_app
    app=create_app(shell_variant='text')
    with app.app_context():
        print('Commerce maintenance completed. Emails sent:',run_jobs())
