"""Recipient-bound, revocable invitations, separate from referral rewards."""
import hmac
import json
import secrets
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from flask import current_app, jsonify, redirect, request
from itsdangerous import BadSignature, URLSafeSerializer

from .account_api import AccountError, _email, _rate_limit, _require_user, current_user
from .account_email_design import _brand
from .account_invites import _deliver
from .collaboration import enable_room, room_for, touch
from .config import scoped_path
from .db import WRITE_LOCK, get_db
from .debate_sessions import _now
from .session_access import _body, require_session


def serializer():
    return URLSafeSerializer(current_app.secret_key, salt='debate-conversation-invite-v1')


def invite_token(row):
    return serializer().dumps({'id': row['id'], 'nonce': row['token_hash']})


def find_invite(token):
    try:
        value = serializer().loads(token) if isinstance(token, str) and len(token) <= 512 else None
    except BadSignature:
        value = None
    row = get_db().execute('SELECT * FROM debate_conversation_invites WHERE id=?', (value.get('id'),)).fetchone() if isinstance(value, dict) else None
    if not row or not isinstance(value.get('nonce'), str) or not hmac.compare_digest(value['nonce'], row['token_hash']) or row['state'] == 'cancelled' or row['expires_at'] <= time.time():
        raise AccountError('This invitation is no longer available. Ask the host for a new one.', 404)
    return row


def invitation_url(row):
    origin = (current_app.config.get('PUBLIC_APP_URL') or '').strip().rstrip('/')
    parsed = urlsplit(origin)
    if parsed.scheme not in ('https', 'http') or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('', '/'):
        raise AccountError('Invitation links are temporarily unavailable.', 503)
    return origin + scoped_path(current_app.config['URL_PREFIX'], 'join/' + invite_token(row))


def email_content(host, topic, url):
    from flask import render_template
    brand, attachments = _brand()
    subject = 'You’re invited to a conversation'
    return {'subject': subject, 'text': f'{host} invited you to a conversation on Debate Agora.\n\n{topic}\n\nJoin conversation: {url}\n\nIf you weren’t expecting this invitation, you can ignore it.',
            'html': render_template('emails/conversation_invitation.html', **brand, subject=subject,
                                    preheader=f'{host} invited you to a conversation.', inviter_name=host, topic=topic, invite_url=url),
            'attachments': attachments}


def register_conversation_invite_routes(app):
    prefix = app.config['URL_PREFIX']

    @app.get(scoped_path(prefix, 'join/<token>'))
    def invitation_page(token):
        # Keep the token through the existing sign-in and email verification forms.
        response = redirect(scoped_path(prefix, 'app') + '?join=' + token)
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.route(scoped_path(prefix, 'api/debate/invitations/<token>'), methods=['GET', 'POST'])
    def accept_conversation_invitation(token):
        connection = get_db()
        if request.method == 'GET':
            row = find_invite(token)
            saved, _ = _invited_topic(row)
            user = current_user()
            host = connection.execute('SELECT name FROM account_users WHERE id=?', (saved['ownerId'],)).fetchone()
            return jsonify(topic=saved['title'], host=host['name'], signedIn=bool(user), accountMatches=bool(user and user['email'].lower() == row['email'].lower()))
        user = _require_user()
        _body()
        _rate_limit(f'conversation-join:{user["id"]}', 40, 3600)
        with WRITE_LOCK:
            connection.execute('BEGIN IMMEDIATE')
            row = find_invite(token)
            saved, _ = _invited_topic(row)
            if user['email'].lower() != row['email'].lower():
                raise AccountError('Use the account that received this invitation.', 403)
            membership = connection.execute('SELECT state FROM debate_members WHERE session_id=? AND user_id=?', (row['session_id'], user['id'])).fetchone()
            if row['state'] == 'accepted':
                if not membership or membership['state'] != 'active':
                    raise AccountError('Ask the host for a new invitation.', 404)
            else:
                folder = connection.execute('SELECT folder_id FROM debate_invited_folders WHERE user_id=?', (user['id'],)).fetchone()
                folder_id = folder['folder_id'] if folder else None
                if not folder_id:
                    existing = connection.execute("SELECT id FROM debate_folders WHERE owner_id=? AND lower(name)='invited' ORDER BY created_at,id LIMIT 1", (user['id'],)).fetchone()
                    folder_id = existing['id'] if existing else uuid.uuid4().hex
                    if not existing:
                        connection.execute('INSERT INTO debate_folders(id,owner_id,name,created_at) VALUES (?,?,?,?)', (folder_id, user['id'], 'Invited', _now()))
                    connection.execute('INSERT INTO debate_invited_folders VALUES (?,?) ON CONFLICT(user_id) DO UPDATE SET folder_id=excluded.folder_id', (user['id'], folder_id))
                connection.execute("INSERT INTO debate_members(session_id,user_id,state,joined_at,folder_id) VALUES (?,?,'active',?,?) "
                                   "ON CONFLICT(session_id,user_id) DO UPDATE SET state='active',joined_at=excluded.joined_at,folder_id=excluded.folder_id,archived=0", (row['session_id'], user['id'], _now(), folder_id))
                connection.execute("UPDATE debate_conversation_invites SET state='accepted' WHERE id=?", (row['id'],))
                touch(connection, row['session_id'])
            connection.commit()
        return jsonify(url=scoped_path(prefix, 'app/debate') + '?session=' + row['session_id'])

    @app.post(scoped_path(prefix, 'api/debate/sessions/<session_id>/invitations'))
    def invite_to_conversation(session_id):
        user = _require_user()
        data = _body()
        raw = data.get('emails')
        if isinstance(raw, str) and len(raw) <= 1500:
            raw = raw.split(',')
        if not isinstance(raw, list) or not 1 <= len(raw) <= 5:
            raise AccountError('Enter up to 5 email addresses, separated by commas.')
        emails = list(dict.fromkeys(_email({'email': email}) for email in raw))
        _rate_limit(f'conversation-invite:{user["id"]}', 30, 3600)
        connection = get_db()
        jobs, already = [], []
        with WRITE_LOCK:
            connection.execute('BEGIN IMMEDIATE')
            saved, _ = require_session(session_id, edit=True)
            if not saved['debateStarted']:
                raise AccountError('Start this conversation before inviting someone.', 409)
            if not room_for(connection, session_id):
                enable_room(connection, saved)
            count = connection.execute("SELECT count(*) FROM debate_members WHERE session_id=? AND state='active'", (session_id,)).fetchone()[0]
            pending = connection.execute("SELECT count(*) FROM debate_conversation_invites WHERE session_id=? AND state='pending' AND expires_at>?", (session_id, int(time.time()))).fetchone()[0]
            if count + pending + len(emails) > 30:
                raise AccountError('This conversation has room for 30 invited people.', 409)
            for email in emails:
                member = connection.execute("SELECT 1 FROM debate_members m JOIN account_users u ON u.id=m.user_id WHERE m.session_id=? AND m.state='active' AND u.email=?", (session_id, email)).fetchone()
                if email == user['email'].lower() or member:
                    already.append(email)
                    continue
                row = connection.execute('SELECT * FROM debate_conversation_invites WHERE session_id=? AND email=?', (session_id, email)).fetchone()
                if row and row['state'] == 'pending' and row['expires_at'] > time.time():
                    if row['delivery'] == 'failed' and row['payload_json']:
                        jobs.append({'id': row['id'], 'email': email, 'nonce': row['token_hash'], 'payload_json': row['payload_json']})
                        continue
                    already.append(email)
                    continue
                invite_id = row['id'] if row else uuid.uuid4().hex
                connection.execute("INSERT INTO debate_conversation_invites(id,session_id,email,token_hash,state,expires_at,created_at) VALUES (?,?,?,?,'pending',?,?) "
                                   "ON CONFLICT(session_id,email) DO UPDATE SET token_hash=excluded.token_hash,state='pending',expires_at=excluded.expires_at,created_at=excluded.created_at,delivery='pending'",
                                   (invite_id, session_id, email, secrets.token_hex(32), int(time.time()) + 7 * 86400, _now()))
                row = connection.execute('SELECT * FROM debate_conversation_invites WHERE id=?', (invite_id,)).fetchone()
                url = invitation_url(row)
                payload = json.dumps({'from': current_app.config.get('RESEND_FROM_EMAIL'), 'to': [email], **email_content(user['name'], saved['title'], url)})
                connection.execute('UPDATE debate_conversation_invites SET payload_json=? WHERE id=?', (payload, row['id']))
                jobs.append({'id': row['id'], 'email': email, 'nonce': row['token_hash'], 'payload_json': payload})
            touch(connection, session_id)
            connection.commit()
        failed = []
        api_key = current_app.config.get('RESEND_API_KEY')
        configured = api_key and current_app.config.get('RESEND_FROM_EMAIL')
        with ThreadPoolExecutor(max_workers=5) as pool:
            outcomes = list(pool.map(lambda job: bool(configured and _deliver({**job, 'id': 'conversation-' + job['nonce']}, api_key)), jobs))
        for job, success in zip(jobs, outcomes):
            if not success:
                failed.append(job['id'])
            with WRITE_LOCK:
                connection.execute('UPDATE debate_conversation_invites SET delivery=? WHERE id=? AND token_hash=?', ('sent' if success else 'failed', job['id'], job['nonce']))
                connection.commit()
        return jsonify(invited=len(jobs), alreadyInvited=len(already), emailFailed=failed)

    @app.route(scoped_path(prefix, 'api/debate/sessions/<session_id>/invitations/<invite_id>'), methods=['GET', 'DELETE'])
    def manage_conversation_invite(session_id, invite_id):
        _require_user()
        connection = get_db()
        with WRITE_LOCK:
            if request.method == 'DELETE':
                _body()
                connection.execute('BEGIN IMMEDIATE')
            require_session(session_id, edit=True)
            row = connection.execute("SELECT * FROM debate_conversation_invites WHERE id=? AND session_id=? AND state='pending' AND expires_at>?", (invite_id, session_id, int(time.time()))).fetchone()
            if not row:
                raise AccountError('This invitation is no longer pending.', 404)
            if request.method == 'GET':
                return jsonify(url=invitation_url(row))
            connection.execute("UPDATE debate_conversation_invites SET state='cancelled' WHERE id=?", (invite_id,))
            touch(connection, session_id)
            connection.commit()
        return jsonify(ok=True)

    @app.delete(scoped_path(prefix, 'api/debate/sessions/<session_id>/members/<user_id>'))
    def remove_conversation_member(session_id, user_id):
        _require_user()
        _body()
        connection = get_db()
        with WRITE_LOCK:
            connection.execute('BEGIN IMMEDIATE')
            saved, _ = require_session(session_id, edit=True)
            if user_id == saved['ownerId']:
                raise AccountError('The host cannot be removed.', 409)
            member = connection.execute("SELECT u.email FROM debate_members m JOIN account_users u ON u.id=m.user_id WHERE m.session_id=? AND m.user_id=? AND m.state='active'", (session_id, user_id)).fetchone()
            if not member:
                raise AccountError('This person is no longer in the conversation.', 404)
            connection.execute("UPDATE debate_members SET state='removed',folder_id=NULL WHERE session_id=? AND user_id=?", (session_id, user_id))
            from .turn_decisions import supersede_decisions
            supersede_decisions(connection, session_id)
            connection.execute("UPDATE debate_conversation_invites SET state='cancelled' WHERE session_id=? AND email=?", (session_id, member['email']))
            connection.execute('DELETE FROM debate_personal_drafts WHERE session_id=? AND user_id=?', (session_id, user_id))
            from .account_usage import finish_reply
            for hold in connection.execute("SELECT id FROM account_reply_reservations WHERE session_id=? AND COALESCE(requested_by,user_id)=? AND state='pending'", (session_id, user_id)).fetchall():
                finish_reply(hold['id'], False, commit=False)
            connection.execute('UPDATE debate_sessions SET paused=1 WHERE id=? AND EXISTS (SELECT 1 FROM debate_rooms WHERE session_id=? AND controller_id=?)', (session_id, session_id, user_id))
            touch(connection, session_id)
            connection.commit()
        return jsonify(ok=True)

    @app.after_request
    def private_invitations(response):
        if request.path.startswith(scoped_path(prefix, 'api/debate/invitations/')) or request.args.get('join'):
            response.headers['Cache-Control'] = 'private, no-store'
            response.headers['Referrer-Policy'] = 'no-referrer'
            response.vary.add('Cookie')
        return response


def _invited_topic(row):
    from .debate_sessions import fetch_session
    saved = fetch_session(get_db(), row['session_id'])
    if not saved:
        raise AccountError('This conversation is no longer available.', 404)
    return saved, row
