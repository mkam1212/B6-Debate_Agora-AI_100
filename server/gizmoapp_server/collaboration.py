"""Server-authoritative shared turns, private drafts and per-person filing."""
import json
import time
import uuid

from flask import jsonify, request

from .account_api import AccountError, _require_user
from .attachments import normalize_attachments
from .config import scoped_path
from .db import WRITE_LOCK, get_db
from .debate_sessions import _dump, _now, fetch_session


def room_for(connection, session_id):
    return connection.execute('SELECT * FROM debate_rooms WHERE session_id=?', (session_id,)).fetchone()


def can_participate(connection, session_id, user_id):
    return bool(connection.execute(
        "SELECT 1 FROM debate_sessions s WHERE s.id=? AND (s.owner_id=? OR EXISTS "
        "(SELECT 1 FROM debate_members m WHERE m.session_id=s.id AND m.user_id=? AND m.state='active'))",
        (session_id, user_id, user_id)).fetchone())


def enable_room(connection, saved):
    connection.execute('INSERT OR IGNORE INTO debate_rooms(session_id,controller_id,lease_until) VALUES (?,?,?)',
                       (saved['id'], saved['ownerId'] if not saved['paused'] else None, int(time.time()) + 180 if not saved['paused'] else 0))
    # Flush any in-flight local queue before switching to shared append-only commands.
    host = connection.execute('SELECT name,avatar_color FROM account_users WHERE id=?', (saved['ownerId'],)).fetchone()
    # Keep existing turns byte-for-byte compatible with a reply already in flight.
    messages = list(saved['messages'])
    for pending in saved['pendingUserMessages']:
        messages.append({**pending, 'kind': 'user', 'authorId': saved['ownerId'], 'authorName': host['name'], 'authorColor': host['avatar_color']})
    connection.execute('UPDATE debate_sessions SET messages_json=?,pending_user_messages_json=\'[]\',revision=revision+1 WHERE id=?',
                       (_dump(messages), saved['id']))


def room_metadata(saved, user_id, access):
    from .turn_decisions import pending_decision
    connection = get_db()
    room = room_for(connection, saved['id'])
    if not room:
        return None
    people = connection.execute(
        "SELECT u.id,u.name,u.avatar_color,s.created_at AS joined_at,'owner' AS role FROM debate_sessions s "
        "JOIN account_users u ON u.id=s.owner_id WHERE s.id=? UNION ALL "
        "SELECT u.id,u.name,u.avatar_color,m.joined_at,'member' FROM debate_members m JOIN account_users u ON u.id=m.user_id "
        "WHERE m.session_id=? AND m.state='active' ORDER BY joined_at,id", (saved['id'], saved['id'])).fetchall()
    members = [{'id': p['id'], 'key': p['id'], 'name': p['name'], 'avatarColor': p['avatar_color'],
                'joinedAt': p['joined_at'], 'role': p['role']} for p in people]
    if access == 'owner':
        members.extend({'id': p['id'], 'key': p['id'], 'name': p['name'] or p['email'].split('@')[0],
                        'role': 'invited', 'delivery': p['delivery']} for p in connection.execute(
            "SELECT i.*,u.name FROM debate_conversation_invites i LEFT JOIN account_users u ON u.email=i.email "
            "WHERE i.session_id=? AND i.state='pending' AND i.expires_at>? ORDER BY i.created_at,i.id",
            (saved['id'], int(time.time()))))
    hold = connection.execute("SELECT speaker_id,partial_text,reply_mode FROM account_reply_reservations WHERE session_id=? AND state='pending'", (saved['id'],)).fetchone()
    # Viewer links never expose members, controller IDs, drafts or invitation metadata.
    if access not in ('owner', 'member'):
        return {'enabled': True}
    return {'enabled': True, 'members': members, 'payerId': saved['ownerId'], 'controllerId': room['controller_id'],
            'leaseUntil': room['lease_until'], 'epoch': room['epoch'], 'requestedRole': room['requested_role'],
            'turnDecision': pending_decision(connection, saved, room),
            'busy': bool(hold), 'speakerId': hold['speaker_id'] if hold else None, 'partialText': hold['partial_text'] if hold else '', 'replyMode': hold['reply_mode'] if hold else ''}


def personal_session(result, saved, user_id, access):
    metadata = room_metadata(saved, user_id, access)
    if not metadata:
        return
    result['collaboration'] = metadata
    if access not in ('owner', 'member'):
        return
    connection = get_db()
    draft = connection.execute('SELECT * FROM debate_personal_drafts WHERE session_id=? AND user_id=?', (saved['id'], user_id)).fetchone()
    # Existing owner drafts remain private when collaboration is first enabled.
    result['draft'] = draft['body'] if draft else saved['draft'] if access == 'owner' else ''
    result['draftAttachments'] = json.loads(draft['attachments_json']) if draft else saved['draftAttachments'] if access == 'owner' else []
    result['pendingUserMessages'] = []
    if access == 'member':
        filing = connection.execute('SELECT folder_id,archived FROM debate_members WHERE session_id=? AND user_id=?', (saved['id'], user_id)).fetchone()
        result.update(folderId=filing['folder_id'], archived=bool(filing['archived']))
    owner = connection.execute('SELECT name,avatar_color FROM account_users WHERE id=?', (saved['ownerId'],)).fetchone()
    authors = {saved['ownerId']: {'name': owner['name'], 'avatarColor': owner['avatar_color']}}
    for message in result['messages']:
        if message.get('kind') != 'user':
            continue
        author_id = message.get('authorId') or saved['ownerId']
        if author_id not in authors:
            author = connection.execute('SELECT name,avatar_color FROM account_users WHERE id=?', (author_id,)).fetchone()
            authors[author_id] = {'name': author['name'] if author else 'Former member', 'avatarColor': author['avatar_color'] if author else '#4667a5'}
        message['authorId'] = author_id
    result['authors'] = authors


def touch(connection, session_id):
    connection.execute('UPDATE debate_sessions SET revision=revision+1,updated_at=? WHERE id=?', (_now(), session_id))


def save_shared_draft(session_id, data, user):
    body = data.get('draft', '')
    if not isinstance(body, str) or len(body) > 2000:
        raise AccountError('Your message is too long.')
    try:
        attachments = normalize_attachments(data.get('draftAttachments', []))
    except ValueError as exc:
        raise AccountError(str(exc)) from None
    connection = get_db()
    connection.execute('INSERT INTO debate_personal_drafts VALUES (?,?,?,?) ON CONFLICT(session_id,user_id) '
                       'DO UPDATE SET body=excluded.body,attachments_json=excluded.attachments_json',
                       (session_id, user['id'], body, _dump(attachments)))


def publish_partial(session_id, reservation_id, text, reply_mode):
    """Expose only an actual AI stream to accepted members, never a person's draft."""
    connection = get_db()
    if not room_for(connection, session_id):
        return
    with WRITE_LOCK:
        connection.execute('BEGIN IMMEDIATE')
        hold = connection.execute("SELECT user_id,requested_by FROM account_reply_reservations WHERE id=? AND state='pending'", (reservation_id,)).fetchone()
        if not hold or not can_participate(connection, session_id, hold['requested_by'] or hold['user_id']):
            connection.rollback()
            raise AccountError('This conversation is unavailable.', 404)
        connection.execute('UPDATE account_reply_reservations SET partial_text=?,reply_mode=? WHERE id=?', (text[:8000], reply_mode, reservation_id))
        connection.commit()


def update_shared_snapshot(session_id, data, user):
    """A legacy stale owner tab cannot overwrite a shared transcript or charge a member."""
    from .debate_api import _normalize_session_snapshot
    from .session_access import require_session, session_response
    connection = get_db()
    with WRITE_LOCK:
        connection.execute('BEGIN IMMEDIATE')
        saved, access = require_session(session_id, interact=True)
        save_shared_draft(session_id, data, user)
        if access == 'owner':
            # Configuration has optimistic concurrency; messages are always server-owned.
            raw = data.get('participants', saved['participants'])
            if raw != saved['participants']:
                if data.get('expectedRevision') != saved['revision']:
                    raise AccountError('This conversation changed. Reopen the agent editor.', 409)
                if connection.execute("SELECT 1 FROM account_reply_reservations WHERE session_id=? AND state='pending'", (session_id,)).fetchone():
                    raise AccountError('Wait for the current reply to finish.', 409)
                try:
                    normalized = _normalize_session_snapshot({**saved, 'participants': raw, 'messages': [], 'draftAttachments': [], 'pendingUserMessages': []})
                except ValueError as exc:
                    raise AccountError(str(exc)) from None
                connection.execute('UPDATE debate_sessions SET participants_json=? WHERE id=?', (_dump(normalized['participants']), session_id))
                from .turn_decisions import supersede_decisions
                supersede_decisions(connection, session_id)
                touch(connection, session_id)
        elif data.get('participants', saved['participants']) != saved['participants']:
            raise AccountError('Only the host can change agents.', 403)
        connection.commit()
    return session_response(fetch_session(connection, session_id), access)


def register_collaboration_routes(app):
    from .session_access import ID, _body, require_session, session_response
    from .turn_decisions import register_turn_decision_routes, supersede_decisions
    prefix = app.config['URL_PREFIX']
    register_turn_decision_routes(app)

    @app.post(scoped_path(prefix, 'api/debate/sessions/<session_id>/messages'))
    def append_message(session_id):
        user = _require_user()
        data = _body()
        client_id, body = data.get('id'), data.get('body', '')
        if not isinstance(client_id, str) or not 1 <= len(client_id) <= 80 or not all(c.isalnum() or c in '-_' for c in client_id):
            raise AccountError('Please retry sending your message.')
        if not isinstance(body, str) or len(body) > 2000:
            raise AccountError('Your message is too long.')
        if not isinstance(data.get('attachments', []), list):
            raise AccountError('Please choose your attachments again.')
        connection = get_db()
        with WRITE_LOCK:
            connection.execute('BEGIN IMMEDIATE')
            saved, access = require_session(session_id, interact=True)
            if not room_for(connection, session_id):
                raise AccountError('This conversation is not shared.', 409)
            old = connection.execute('SELECT message_json FROM debate_human_messages WHERE session_id=? AND user_id=? AND client_id=?', (session_id, user['id'], client_id)).fetchone()
            if old:
                prior = json.loads(old[0])
                if prior['body'] != body.strip() or prior.get('participantId') != data.get('participantId') or prior.get('recipientId') != data.get('recipientId') or [a['id'] for a in prior.get('attachments', [])] != [a.get('id') if isinstance(a, dict) else a for a in data.get('attachments', [])]:
                    raise AccountError('Please retry with a new message.', 409)
                connection.commit()
                return jsonify(session=session_response(saved, access))
            try:
                attachments = normalize_attachments(data.get('attachments', []))
            except ValueError as exc:
                raise AccountError(str(exc)) from None
            if not body.strip() and not attachments:
                raise AccountError('Write a message first.')
            role = data.get('participantId')
            if role is not None and not any(p['id'] == role for p in saved['participants']):
                raise AccountError('Choose an available agent.')
            recipient = data.get('recipientId')
            if recipient is not None and (not isinstance(recipient, str) or recipient == user['id'] or role is not None or not can_participate(connection, session_id, recipient)):
                raise AccountError('Choose someone who is in this conversation.')
            if len(saved['messages']) >= 100:
                raise AccountError('This conversation is full. Start a new debate to keep going.', 409)
            message = {'id': 'human-' + uuid.uuid4().hex, 'kind': 'user', 'authorId': user['id'], 'authorName': user['name'], 'authorColor': user['avatar_color'], 'body': body.strip()}
            if attachments:
                message['attachments'] = attachments
            if role:
                message['participantId'] = role
            if recipient:
                message['recipientId'] = recipient
            saved['messages'].append(message)
            if len(_dump(saved).encode()) > 900000:
                raise AccountError('This conversation is full. Start a new debate to keep going.', 409)
            supersede_decisions(connection, session_id)
            connection.execute('UPDATE debate_rooms SET controller_id=?,lease_until=?,requested_role=? WHERE session_id=?', (user['id'], int(time.time()) + 180, role, session_id))
            if recipient:
                # Give the humans the floor while a separate model call decides on AI.
                from .account_usage import finish_reply
                for hold in connection.execute("SELECT id FROM account_reply_reservations WHERE session_id=? AND state='pending'", (session_id,)).fetchall():
                    finish_reply(hold['id'], False, commit=False)
                connection.execute('UPDATE debate_rooms SET epoch=epoch+1 WHERE session_id=?', (session_id,))
            from .account_usage import ensure_wallet
            balance = ensure_wallet(connection, saved['ownerId'])['balance']
            connection.execute('UPDATE debate_sessions SET messages_json=?,debate_started=1,paused=? WHERE id=?', (_dump(saved['messages']), int(bool(recipient) or balance <= 0), session_id))
            if recipient and balance > 0:
                connection.execute('INSERT INTO debate_turn_decisions(message_id,session_id,requester_id,room_epoch,state) VALUES (?,?,?,?,\'pending\')',
                                   (message['id'], session_id, user['id'], room_for(connection, session_id)['epoch']))
            connection.execute('INSERT INTO debate_human_messages VALUES (?,?,?,?)', (session_id, user['id'], client_id, _dump(message)))
            connection.execute('DELETE FROM debate_personal_drafts WHERE session_id=? AND user_id=?', (session_id, user['id']))
            for item in attachments:
                connection.execute('INSERT OR IGNORE INTO debate_attachment_links VALUES (?,?)', (item['id'], session_id))
            touch(connection, session_id)
            connection.commit()
        return jsonify(session=session_response(fetch_session(connection, session_id), access)), 201

    @app.post(scoped_path(prefix, 'api/debate/sessions/<session_id>/run'))
    def run_room(session_id):
        user = _require_user()
        data = _body()
        if type(data.get('paused')) is not bool:
            raise AccountError('Choose pause or resume.')
        connection = get_db()
        with WRITE_LOCK:
            connection.execute('BEGIN IMMEDIATE')
            saved, access = require_session(session_id, interact=True)
            room = room_for(connection, session_id)
            if not data['paused'] and 'expectedRevision' in data and (type(data['expectedRevision']) is not int or data['expectedRevision'] != saved['revision']):
                raise AccountError('The conversation changed. Continue from the latest messages.', 409)
            if not data['paused']:
                from .debate_director import public_status, QUIET
                quiet = (public_status(saved) or {}).get('state') in QUIET
                if not quiet and not saved['paused'] and (not room or room['lease_until'] > time.time()):
                    raise AccountError('This conversation is already running.', 409)
                from .account_usage import ensure_wallet
                if ensure_wallet(connection, saved['ownerId'])['balance'] <= 0:
                    raise AccountError('AI is paused because the host is out of replies.' if room else 'You’re out of AI replies. Open Usage to request more.', 402)
                if connection.execute("SELECT 1 FROM account_reply_reservations WHERE session_id=? AND state='pending'", (session_id,)).fetchone():
                    raise AccountError('Wait for the current reply to finish.', 409)
            connection.execute('UPDATE debate_sessions SET paused=?,debate_started=1 WHERE id=?', (int(data['paused']), session_id))
            from .debate_director import invalidate
            invalidate(connection, session_id)
            supersede_decisions(connection, session_id)
            # Pause lets the current reply finish; it prevents every subsequent request.
            if room:
                connection.execute('UPDATE debate_rooms SET controller_id=?,lease_until=?,requested_role=NULL WHERE session_id=?', (user['id'], int(time.time()) + 180, session_id))
            touch(connection, session_id)
            connection.commit()
        return jsonify(session=session_response(fetch_session(connection, session_id), access))

    @app.post(scoped_path(prefix, 'api/debate/sessions/<session_id>/leave'))
    def leave_room(session_id):
        user = _require_user()
        _body()
        connection = get_db()
        with WRITE_LOCK:
            connection.execute('BEGIN IMMEDIATE')
            _, access = require_session(session_id, interact=True)
            if access == 'owner':
                raise AccountError('The host can delete this conversation instead.', 409)
            connection.execute("UPDATE debate_members SET state='left',folder_id=NULL WHERE session_id=? AND user_id=?", (session_id, user['id']))
            supersede_decisions(connection, session_id)
            connection.execute("UPDATE debate_conversation_invites SET state='cancelled' WHERE session_id=? AND email=?", (session_id, user['email']))
            connection.execute('DELETE FROM debate_personal_drafts WHERE session_id=? AND user_id=?', (session_id, user['id']))
            from .account_usage import finish_reply
            for hold in connection.execute("SELECT id FROM account_reply_reservations WHERE session_id=? AND COALESCE(requested_by,user_id)=? AND state='pending'", (session_id, user['id'])).fetchall():
                finish_reply(hold['id'], False, commit=False)
            connection.execute('UPDATE debate_sessions SET paused=1 WHERE id=? AND EXISTS (SELECT 1 FROM debate_rooms WHERE session_id=? AND controller_id=?)', (session_id, session_id, user['id']))
            touch(connection, session_id)
            connection.commit()
        return jsonify(ok=True)
