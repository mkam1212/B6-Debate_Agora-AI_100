"""First completed conversation survey; reward and submission commit together."""
import hmac
import secrets
import time
from flask import jsonify, request, session
from .account_api import AccountError, current_user
from .account_usage import ensure_wallet, usage_summary
from .config import scoped_path
from .db import WRITE_LOCK, get_db

QUESTIONS = [
    'How appealing is Debate Agora to you?',
    'Could you use it in your studies or everyday life?',
    'Did this conversation help you see a new perspective?',
    'How likely are you to use it again?',
]


def mark_completed(db, saved):
    if saved.get('ownerId') and any(m.get('kind') == 'participant' for m in saved['messages']):
        db.execute('INSERT OR IGNORE INTO first_conversation_surveys(user_id,session_id,eligible_at) VALUES (?,?,?)',
                   (saved['ownerId'], saved['id'], int(time.time())))


def register_survey_routes(app):
    path = scoped_path(app.config['URL_PREFIX'], 'api/account/first-survey')

    @app.route(path, methods=['GET', 'POST'])
    def survey():
        user = current_user()
        if not user:
            raise AccountError('Please sign in.', 401)
        db = get_db()
        if request.method == 'GET':
            row = db.execute('SELECT prompted_at,submitted_at FROM first_conversation_surveys WHERE user_id=?', (user['id'],)).fetchone()
            return jsonify(eligible=bool(row and row['submitted_at'] is None), autoShow=bool(row and row['prompted_at'] is None and row['submitted_at'] is None), questions=QUESTIONS, reward=50)
        csrf = session.get('csrf', '')
        supplied = request.headers.get('X-CSRF-Token', '')
        if not csrf or not hmac.compare_digest(csrf.encode(), supplied.encode()):
            raise AccountError('Your session changed. Reopen this form.', 403)
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or data.get('action') not in {'show', 'submit'}:
            raise AccountError('Invalid survey request.')
        if data['action'] == 'submit':
            answers, comment = data.get('answers'), data.get('comment', '')
            if not isinstance(answers, list) or len(answers) != 4 or any(type(n) is not int or not 1 <= n <= 5 for n in answers):
                raise AccountError('Please answer all four questions.')
            if not isinstance(comment, str) or len(comment) > 2000:
                raise AccountError('Please keep your comment under 2,000 characters.')
        with WRITE_LOCK:
            db.execute('BEGIN IMMEDIATE')
            try:
                row = db.execute('SELECT * FROM first_conversation_surveys WHERE user_id=?', (user['id'],)).fetchone()
                if not row:
                    raise AccountError('Complete a conversation first.', 409)
                if data['action'] == 'show':
                    claimed = db.execute('UPDATE first_conversation_surveys SET prompted_at=? WHERE user_id=? AND prompted_at IS NULL AND submitted_at IS NULL', (int(time.time()), user['id'])).rowcount
                    db.commit()
                    return jsonify(show=bool(claimed))
                awarded = row['submitted_at'] is None
                if awarded:
                    ensure_wallet(db, user['id'])
                    db.execute('UPDATE first_conversation_surveys SET appeal=?,practical=?,perspective=?,return_intent=?,comment=?,submitted_at=?,reward=50 WHERE user_id=?', (*answers, comment.strip(), int(time.time()), user['id']))
                    db.execute('UPDATE account_wallets SET balance=balance+50 WHERE user_id=?', (user['id'],))
                    db.execute('INSERT INTO account_usage_entries VALUES (?,?,?,?,?,?)', (secrets.token_hex(16), user['id'], 'first_survey', 50, user['id'], int(time.time())))
                db.commit()
            except Exception:
                db.rollback()
                raise
        return jsonify(submitted=True, awarded=50 if awarded else 0, usage=usage_summary(user['id']))
