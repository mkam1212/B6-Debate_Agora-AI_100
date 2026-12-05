"""Owner-only administration, isolated from the existing client API contract."""
import hmac
import io
import json
import re
import secrets
import time
from datetime import datetime, UTC

from flask import abort, current_app, jsonify, redirect, render_template, request, send_file, session

from .account_api import AccountError, _name, _avatar_color, is_credit_reviewer
from .account_usage import ensure_wallet, finish_reply
from .config import scoped_path
from .db import WRITE_LOCK, get_db
from .debate_sessions import fetch_session
from .views import _public_prefix
from .site_traffic import traffic_summary
from .admin_auth import admin_user, admin_path, register_admin_auth

PAGE_SIZE = 50


def _audit(connection, actor, action, target='', detail=None, operation=None):
    connection.execute('INSERT INTO admin_audit(actor_id,action,target_id,detail_json,created_at,operation_id) VALUES (?,?,?,?,?,?)',
                       (actor['id'], action, target, json.dumps(detail or {}, ensure_ascii=False), int(time.time()), operation))


def _require_admin():
    user = admin_user()
    if not is_credit_reviewer(user):
        abort(404)
    return user


def _rows(sql, args=()):
    return [dict(row) for row in get_db().execute(sql, args)]


def _offset():
    value = request.args.get('offset', '0')
    if not re.fullmatch(r'\d{1,8}', value):
        abort(400)
    return int(value)


def _user(user_id):
    rows = _rows('SELECT u.id,u.name,u.email,u.avatar_color,u.created_at,u.suspended,u.invites_disabled, '
                 'COALESCE(w.balance,0) AS balance,COALESCE(w.spent,0) AS spent, '
                 '(SELECT COUNT(*) FROM account_invite_slots i WHERE i.inviter_id=u.id) AS invited, '
                 '(SELECT COUNT(*) FROM account_referrals r WHERE r.inviter_id=u.id) AS referrals '
                 'FROM account_users u LEFT JOIN account_wallets w ON w.user_id=u.id WHERE u.id=?', (user_id,))
    if not rows:
        abort(404)
    return rows[0]


def _conversation(session_id):
    saved = fetch_session(get_db(), session_id)
    if not saved:
        abort(404)
    saved['blocked'] = bool(get_db().execute('SELECT admin_blocked FROM debate_sessions WHERE id=?', (session_id,)).fetchone()[0])
    saved['summary'] = _rows('SELECT body,content_hash,message_count,source_revision,updated_at FROM debate_session_summaries WHERE session_id=?', (session_id,))
    saved['members'] = _rows('SELECT m.user_id,u.name,u.email,m.state,m.joined_at FROM debate_members m JOIN account_users u ON u.id=m.user_id WHERE m.session_id=? ORDER BY m.joined_at', (session_id,))
    saved['invitations'] = _rows('SELECT id,email,state,delivery,created_at,expires_at FROM debate_conversation_invites WHERE session_id=? ORDER BY created_at', (session_id,))
    saved['sources'] = _rows('SELECT source_id,url,title,excerpt,fetched_at FROM debate_web_sources WHERE session_id=?', (session_id,))
    saved['attachments'] = _rows('SELECT a.id,a.name,a.kind,a.byte_size,a.extracted_text FROM debate_attachments a JOIN debate_attachment_links l ON l.attachment_id=a.id WHERE l.session_id=?', (session_id,))
    saved['drafts'] = _rows('SELECT user_id,body,attachments_json FROM debate_personal_drafts WHERE session_id=?', (session_id,))
    return saved


def _stop(connection, session_id):
    from .turn_decisions import supersede_decisions
    connection.execute('UPDATE debate_sessions SET paused=1,revision=revision+1 WHERE id=?', (session_id,))
    connection.execute('UPDATE debate_rooms SET epoch=epoch+1,controller_id=NULL,lease_until=0,requested_role=NULL WHERE session_id=?', (session_id,))
    connection.execute('UPDATE debate_director_state SET generation=generation+1 WHERE session_id=?', (session_id,))
    supersede_decisions(connection, session_id)
    for hold in connection.execute("SELECT id FROM account_reply_reservations WHERE session_id=? AND state='pending'", (session_id,)).fetchall():
        finish_reply(hold['id'], False, commit=False)


def _integer(value, minimum, maximum):
    if not isinstance(value, str) or not re.fullmatch(r'-?\d{1,9}', value):
        raise AccountError('Enter a whole number.')
    result = int(value)
    if not minimum <= result <= maximum:
        raise AccountError(f'Choose a number from {minimum} to {maximum}.')
    return result


def apply_action(actor, data):
    """One authorized, CSRF-protected, auditable transaction per command."""
    operation = data.get('operation', '')
    reason = data.get('reason', '').strip()
    action, target = data.get('action', ''), data.get('target', '')
    if not re.fullmatch(r'[a-f0-9]{32}', operation) or not reason or len(reason) > 300:
        raise AccountError('Add a short reason and reopen the form if needed.')
    connection = get_db()
    with WRITE_LOCK:
        connection.execute('BEGIN IMMEDIATE')
        try:
            previous = connection.execute('SELECT actor_id,action,target_id FROM admin_audit WHERE operation_id=?', (operation,)).fetchone()
            if previous:
                if (previous['actor_id'], previous['action'], previous['target_id']) != (actor['id'], action, target):
                    raise AccountError('This form has already been used.', 409)
                connection.rollback()
                return
            detail = {'reason': reason}
            if action in {'credits', 'suspend', 'restore', 'logout', 'disable_invites', 'enable_invites', 'profile'}:
                user = _user(target)
                if target == actor['id'] and action in {'suspend', 'logout', 'disable_invites'}:
                    raise AccountError('Your administrator account cannot be disabled here.', 409)
                if action == 'credits':
                    amount = _integer(data.get('amount'), 0, 1_000_000)
                    wallet = ensure_wallet(connection, target)
                    # Pending requests are refunded before setting an exact available balance.
                    for row in connection.execute("SELECT DISTINCT session_id FROM account_reply_reservations WHERE user_id=? AND state='pending' AND session_id IS NOT NULL", (target,)).fetchall():
                        _stop(connection, row['session_id'])
                    for hold in connection.execute("SELECT id FROM account_reply_reservations WHERE user_id=? AND state='pending'", (target,)).fetchall():
                        finish_reply(hold['id'], False, commit=False)
                    before = connection.execute('SELECT balance FROM account_wallets WHERE user_id=?', (target,)).fetchone()[0]
                    connection.execute('UPDATE account_wallets SET balance=? WHERE user_id=?', (amount, target))
                    connection.execute('INSERT INTO account_usage_entries VALUES (?,?,?,?,?,?)', (secrets.token_hex(16), target, 'admin_adjustment', amount-before, operation, int(time.time())))
                    detail.update(before=before, after=amount)
                    if amount == 0:
                        for row in connection.execute('SELECT id FROM debate_sessions WHERE owner_id=?', (target,)).fetchall():
                            _stop(connection, row['id'])
                elif action in {'suspend', 'restore'}:
                    connection.execute('UPDATE account_users SET suspended=? WHERE id=?', (int(action == 'suspend'), target))
                    if action == 'suspend':
                        connection.execute('DELETE FROM account_sessions WHERE user_id=?', (target,))
                        connection.execute('DELETE FROM account_challenges WHERE user_id=? OR email=?', (target, user['email']))
                        for row in connection.execute('SELECT DISTINCT s.id FROM debate_sessions s LEFT JOIN debate_rooms r ON r.session_id=s.id WHERE s.owner_id=? OR r.controller_id=?', (target, target)).fetchall():
                            _stop(connection, row['id'])
                elif action == 'logout':
                    connection.execute('DELETE FROM account_sessions WHERE user_id=?', (target,))
                elif action in {'disable_invites', 'enable_invites'}:
                    connection.execute('UPDATE account_users SET invites_disabled=? WHERE id=?', (int(action == 'disable_invites'), target))
                else:
                    name = _name(data)
                    color = _avatar_color(data, user['avatar_color'])
                    connection.execute('UPDATE account_users SET name=?,avatar_color=? WHERE id=?', (name, color, target))
                    detail.update(beforeName=user['name'], afterName=name)
            elif action in {'pause', 'block', 'unblock', 'archive', 'unarchive', 'revoke_share', 'clear_summary', 'remove_member', 'cancel_invite'}:
                saved = _conversation(target)
                if action in {'pause', 'block', 'archive', 'remove_member'}:
                    _stop(connection, target)
                if action in {'block', 'unblock'}:
                    connection.execute('UPDATE debate_sessions SET admin_blocked=?,share_hash=NULL WHERE id=?', (int(action=='block'), target))
                    if action == 'block':
                        connection.execute("UPDATE debate_conversation_invites SET state='cancelled' WHERE session_id=? AND state='pending'", (target,))
                elif action in {'archive', 'unarchive'}:
                    connection.execute('UPDATE debate_sessions SET archived=?,revision=revision+1 WHERE id=?', (int(action=='archive'), target))
                elif action == 'revoke_share':
                    connection.execute('UPDATE debate_sessions SET share_hash=NULL,revision=revision+1 WHERE id=?', (target,))
                elif action == 'clear_summary':
                    connection.execute('DELETE FROM debate_session_summaries WHERE session_id=?', (target,))
                elif action == 'remove_member':
                    member_id = data.get('member', '')
                    if member_id == saved['ownerId']:
                        raise AccountError('The host cannot be removed.')
                    member = connection.execute('SELECT u.email FROM debate_members m JOIN account_users u ON u.id=m.user_id WHERE m.session_id=? AND m.user_id=?', (target, member_id)).fetchone()
                    if not member:
                        raise AccountError('Member not found.', 404)
                    connection.execute("UPDATE debate_members SET state='removed' WHERE session_id=? AND user_id=?", (target, member_id))
                    connection.execute("UPDATE debate_conversation_invites SET state='cancelled' WHERE session_id=? AND email=?", (target, member['email']))
                    detail['member'] = member_id
                elif action == 'cancel_invite':
                    connection.execute("UPDATE debate_conversation_invites SET state='cancelled' WHERE session_id=? AND id=?", (target, data.get('invite', '')))
            elif action in {'approve_credit', 'decline_credit'}:
                row = connection.execute("SELECT * FROM account_credit_requests WHERE id=? AND state='pending'", (target,)).fetchone()
                if not row:
                    raise AccountError('This request has already been reviewed.', 409)
                amount = _integer(data.get('amount', '0'), 1, 1_000_000) if action == 'approve_credit' else 0
                connection.execute('UPDATE account_credit_requests SET state=?,resolved_at=? WHERE id=?', ('approved' if amount else 'declined', int(time.time()), target))
                if amount:
                    ensure_wallet(connection, row['user_id'])
                    connection.execute('UPDATE account_wallets SET balance=balance+? WHERE user_id=?', (amount, row['user_id']))
                    connection.execute('INSERT INTO account_usage_entries VALUES (?,?,?,?,?,?)', (secrets.token_hex(16), row['user_id'], 'credit_request', amount, target, int(time.time())))
                detail.update(userId=row['user_id'], replies=amount)
            else:
                raise AccountError('Unknown action.')
            _audit(connection, actor, action, target, detail, operation)
            connection.commit()
        except BaseException:
            connection.rollback()
            raise


def register_admin_routes(app):
    register_admin_auth(app)
    prefix = app.config['URL_PREFIX']
    route = scoped_path(prefix, admin_path(app.config))

    @app.after_request
    def protect_admin_response(response):
        if request.path.startswith(scoped_path(prefix, 'admin')):
            response.headers['Cache-Control'] = 'private, no-store'
            response.headers['X-Robots-Tag'] = 'noindex, nofollow'
            response.headers['X-Frame-Options'] = 'DENY'
            response.headers['Content-Security-Policy'] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'"
            response.headers['Referrer-Policy'] = 'no-referrer'
        return response

    @app.template_filter('admin_date')
    def admin_date(value):
        if isinstance(value, (float, int)):
            return datetime.fromtimestamp(value, UTC).strftime('%Y-%m-%d %H:%M UTC')
        return str(value or '—').replace('T', ' ')[:19]

    @app.get(route, strict_slashes=False)
    def admin_console():
        user = admin_user()
        base = scoped_path(_public_prefix(), admin_path())
        assets = scoped_path(_public_prefix(), 'app/admin/')
        if user and not is_credit_reviewer(user):
            abort(404)
        session.setdefault('admin_login_csrf', secrets.token_urlsafe(32))
        if not user:
            return render_template('admin_console.html', signed_in=False, base=base, assets=assets, app_base=scoped_path(_public_prefix(), 'app'), api=scoped_path(_public_prefix(), 'api/account/')), 401
        session.setdefault('csrf', secrets.token_urlsafe(32))
        view = request.args.get('view', 'users')
        if view not in {'users', 'conversations', 'requests', 'surveys', 'usage', 'audit'}:
            abort(404)
        offset, query = _offset(), request.args.get('q', '').strip()[:200]
        args = {'signed_in': True, 'base': base, 'assets': assets, 'app_base': scoped_path(_public_prefix(), 'app'), 'api': scoped_path(_public_prefix(), 'api/account/'), 'view': view, 'query': query, 'offset': offset, 'csrf': session['csrf'], 'operation': lambda: secrets.token_hex(16), 'person': None, 'conversation': None}
        db = get_db()
        args['traffic'] = traffic_summary(db)
        origin = current_app.config.get('PUBLIC_APP_URL','').rstrip('/') or request.host_url.rstrip('/')
        args['qr_link'] = origin + scoped_path(_public_prefix()) + '?source=qr'
        args['stats'] = dict(db.execute('SELECT (SELECT COUNT(*) FROM account_users) AS users, (SELECT COUNT(*) FROM account_users WHERE suspended=1) AS suspended, (SELECT COUNT(*) FROM debate_sessions) AS conversations, (SELECT COALESCE(SUM(spent),0) FROM account_wallets) AS replies, (SELECT COALESCE(SUM(balance),0) FROM account_wallets) AS balance, (SELECT COUNT(*) FROM account_credit_requests WHERE state=\'pending\') AS pending').fetchone())
        if request.args.get('user'):
            person = args['person'] = _user(request.args['user'])
            uid = person['id']
            args['ledger'] = _rows('SELECT kind,delta,created_at,reference FROM account_usage_entries WHERE user_id=? ORDER BY created_at DESC,rowid DESC LIMIT 51 OFFSET ?', (uid, offset))
            args['folders'] = _rows('SELECT id,name FROM debate_folders WHERE owner_id=? ORDER BY created_at', (uid,))
            args['referrals'] = _rows('SELECT s.email,s.created_at,r.reward FROM account_invite_slots s LEFT JOIN account_users u ON u.email=s.email LEFT JOIN account_referrals r ON r.invitee_id=u.id AND r.inviter_id=s.inviter_id WHERE s.inviter_id=? ORDER BY s.created_at', (uid,))
            args['user_sessions'] = _rows('SELECT s.id,s.question,s.created_at,s.admin_blocked,s.owner_id FROM debate_sessions s WHERE s.owner_id=? OR EXISTS (SELECT 1 FROM debate_members m WHERE m.session_id=s.id AND m.user_id=?) ORDER BY s.created_at DESC LIMIT 51 OFFSET ?', (uid, uid, offset))
            args['user_files'] = _rows('SELECT id,name,kind,byte_size FROM debate_attachments WHERE owner_id=? ORDER BY created_at DESC,id LIMIT 51 OFFSET ?', (uid, offset))
            args['token_totals'] = dict(db.execute('SELECT COUNT(*) AS calls,COALESCE(SUM(input_tokens),0) AS input,COALESCE(SUM(output_tokens),0) AS output,SUM(input_tokens IS NULL OR output_tokens IS NULL) AS unknown FROM model_usage WHERE payer_id=?', (uid,)).fetchone())
            with WRITE_LOCK:
                _audit(db, user, 'view_user', uid)
                db.commit()
        elif request.args.get('conversation'):
            args['conversation'] = _conversation(request.args['conversation'])
            with WRITE_LOCK:
                _audit(db, user, 'view_conversation', args['conversation']['id'])
                db.commit()
        else:
            pattern = '%' + query + '%'
            if view == 'users':
                args['rows'] = _rows('SELECT u.id,u.name,u.email,u.created_at,u.suspended,COALESCE(w.balance,0) AS balance,COALESCE(w.spent,0) AS spent,(SELECT COUNT(*) FROM account_invite_slots i WHERE i.inviter_id=u.id) AS invited FROM account_users u LEFT JOIN account_wallets w ON w.user_id=u.id WHERE u.name LIKE ? OR u.email LIKE ? ORDER BY u.created_at DESC,u.id LIMIT 51 OFFSET ?', (pattern, pattern, offset))
            elif view == 'conversations':
                args['rows'] = _rows('SELECT s.id,s.question,s.title,s.created_at,s.admin_blocked,s.archived,u.name,u.id AS user_id FROM debate_sessions s LEFT JOIN account_users u ON u.id=s.owner_id WHERE s.question LIKE ? OR s.title LIKE ? OR s.messages_json LIKE ? ORDER BY s.created_at DESC,s.id LIMIT 51 OFFSET ?', (pattern, pattern, pattern, offset))
            elif view == 'requests':
                args['rows'] = _rows("SELECT r.*,u.name,u.email,w.balance FROM account_credit_requests r JOIN account_users u ON u.id=r.user_id LEFT JOIN account_wallets w ON w.user_id=u.id ORDER BY CASE r.state WHEN 'pending' THEN 0 ELSE 1 END,r.created_at DESC LIMIT 51 OFFSET ?", (offset,))
            elif view == 'surveys':
                args['rows'] = _rows('SELECT s.*,u.name,u.email FROM first_conversation_surveys s JOIN account_users u ON u.id=s.user_id WHERE s.submitted_at IS NOT NULL ORDER BY s.submitted_at DESC,s.user_id LIMIT 51 OFFSET ?', (offset,))
            elif view == 'usage':
                args['rows'] = _rows('SELECT m.*,u.name,p.name AS payer_name FROM model_usage m LEFT JOIN account_users u ON u.id=m.user_id LEFT JOIN account_users p ON p.id=m.payer_id ORDER BY m.id DESC LIMIT 51 OFFSET ?', (offset,))
                args['totals'] = dict(db.execute('SELECT COUNT(*) AS calls,COALESCE(SUM(input_tokens),0) AS input,COALESCE(SUM(output_tokens),0) AS output,SUM(input_tokens IS NULL OR output_tokens IS NULL) AS unknown FROM model_usage').fetchone())
            else:
                args['rows'] = _rows('SELECT id,action,target_id,detail_json,created_at FROM admin_audit ORDER BY id DESC LIMIT 51 OFFSET ?', (offset,))
        return render_template('admin_console.html', **args)

    @app.get(route + '/traffic')
    def admin_traffic():
        _require_admin()
        return jsonify(traffic_summary(get_db()))

    @app.post(route + '/actions')
    def admin_action():
        actor = _require_admin()
        csrf, supplied = session.get('csrf'), request.form.get('csrf', '')
        if not isinstance(csrf, str) or not hmac.compare_digest(csrf.encode(), supplied.encode()):
            abort(403)
        apply_action(actor, request.form)
        return jsonify(ok=True)

    @app.get(route + '/export/<kind>/<target>')
    def admin_export(kind, target):
        actor = _require_admin()
        if kind == 'conversation':
            result = _conversation(target)
        elif kind == 'user':
            result = {'user': _user(target)}
            result['conversations'] = [_conversation(row['id']) for row in _rows('SELECT s.id FROM debate_sessions s WHERE s.owner_id=? OR EXISTS (SELECT 1 FROM debate_members m WHERE m.session_id=s.id AND m.user_id=?)', (target, target))]
            result['legacyConversations'] = _rows('SELECT d.id,d.title,v.version,v.question_json,v.perspectives_json,v.sources_json,v.contributions_json,v.synthesis_json,v.followups_json,v.reflection FROM debate_discussions d JOIN debate_versions v ON v.discussion_id=d.id WHERE d.owner_id=? ORDER BY d.created_at,v.version', (target,))
            for name, sql in {
                'ledger':'SELECT * FROM account_usage_entries WHERE user_id=?',
                'referrals':'SELECT * FROM account_referrals WHERE inviter_id=?',
                'invitationSlots':'SELECT email,created_at FROM account_invite_slots WHERE inviter_id=?',
                'emailInvitations':'SELECT id,email,state,created_at,updated_at,invitee_id FROM account_email_invites WHERE inviter_id=?',
                'creditRequests':'SELECT * FROM account_credit_requests WHERE user_id=?',
                'folders':'SELECT * FROM debate_folders WHERE owner_id=?',
                'feedback':'SELECT * FROM debate_feedback WHERE user_id=?',
                'modelUsage':'SELECT * FROM model_usage WHERE payer_id=?',
                'attachments':'SELECT id,name,kind,mime,byte_size,extracted_text,text_status,created_at FROM debate_attachments WHERE owner_id=?',
            }.items():
                result[name] = _rows(sql, (target,))
        else:
            abort(404)
        with WRITE_LOCK:
            _audit(get_db(), actor, 'export_' + kind, target)
            get_db().commit()
        response = jsonify(result)
        response.headers['Content-Disposition'] = f'attachment; filename="{kind}-export.json"'
        return response

    @app.get(route + '/attachments/<attachment_id>')
    def admin_attachment(attachment_id):
        actor = _require_admin()
        row = get_db().execute('SELECT name,original FROM debate_attachments WHERE id=?', (attachment_id,)).fetchone()
        if not row:
            abort(404)
        with WRITE_LOCK:
            _audit(get_db(), actor, 'download_attachment', attachment_id)
            get_db().commit()
        return send_file(io.BytesIO(row['original']), mimetype='application/octet-stream', as_attachment=True, download_name=row['name'])
