"""Provider-reported token accounting. Never estimate unavailable token counts."""
import time
from flask import current_app, has_request_context, request
from .db import get_db, WRITE_LOCK


def _value(obj, key):
    return obj.get(key) if isinstance(obj, dict) else getattr(obj, key, None)


def record_model_usage(usage, model):
    if not has_request_context():
        return
    try:
        from .account_api import current_user
        user = current_user()
        user_id = user['id'] if user else None
        session_id = (request.view_args or {}).get('session_id')
        incoming = _value(usage, 'input_tokens')
        outgoing = _value(usage, 'output_tokens')
        if incoming is None:
            incoming = _value(usage, 'prompt_tokens')
        if outgoing is None:
            outgoing = _value(usage, 'completion_tokens')
        incoming = incoming if type(incoming) is int and incoming >= 0 else None
        outgoing = outgoing if type(outgoing) is int and outgoing >= 0 else None
        db = get_db()
        payer_id = user_id
        if session_id:
            owner = db.execute('SELECT owner_id FROM debate_sessions WHERE id=?', (session_id,)).fetchone()
            payer_id = owner['owner_id'] if owner else user_id
        with WRITE_LOCK:
            in_transaction = db.in_transaction
            db.execute('INSERT INTO model_usage(user_id,payer_id,session_id,endpoint,model,input_tokens,output_tokens,created_at) VALUES (?,?,?,?,?,?,?,?)',
                       (user_id, payer_id, session_id, request.endpoint or '', str(model)[:128], incoming, outgoing, int(time.time())))
            if not in_transaction:
                db.commit()
    except Exception:
        # Accounting must not discard a paid reply; do not log provider payloads.
        current_app.logger.warning('Model usage accounting unavailable')
