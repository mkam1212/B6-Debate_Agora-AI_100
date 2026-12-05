"""Website-only administrator login; ordinary account sessions are not admin grants."""
import hashlib
import hmac
import re
import secrets
import time

from flask import abort, current_app, jsonify, redirect, request, session
from werkzeug.security import check_password_hash

from .account_api import AccountError, designated_admin_email, _digest, _rate_limit, current_user, is_credit_reviewer
from .config import scoped_path
from .db import WRITE_LOCK, get_db
from .views import _public_prefix


def admin_path(config=None):
    slug = (config if config is not None else current_app.config).get('ADMIN_SLUG', '')
    if not isinstance(slug, str) or (slug and not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,47}', slug)):
        raise ValueError('GIZMO_ADMIN_SLUG must be empty or a single lowercase name (letters, digits or hyphens).')
    return 'admin' + ('/' + slug if slug else '')


def enabled():
    return bool(current_app.config.get('ADMIN_PASSWORD_HASH'))


def credential_version():
    return hashlib.sha256((designated_admin_email() + ':' + current_app.config.get('ADMIN_USERNAME', '') + ':' + current_app.config.get('ADMIN_PASSWORD_HASH', '')).encode()).hexdigest()


def admin_user():
    if not enabled():
        return current_user()
    token = session.get('admin_token')
    if not isinstance(token, str) or session.get('admin_credential_version') != credential_version():
        return None
    user = get_db().execute('SELECT u.* FROM account_users u JOIN account_sessions s ON s.user_id=u.id WHERE s.token_hash=? AND s.expires_at>? AND u.suspended=0', (_digest(token), int(time.time()))).fetchone()
    return user if is_credit_reviewer(user) else None


def _csrf():
    expected = session.get('admin_login_csrf', '')
    supplied = request.form.get('csrf', '')
    if not expected or not hmac.compare_digest(expected.encode(), supplied.encode()):
        abort(403)


def register_admin_auth(app):
    route = scoped_path(app.config['URL_PREFIX'], admin_path(app.config))

    @app.post(route + '/login')
    def admin_login():
        if not enabled():
            abort(404)
        _csrf()
        _rate_limit(f'admin-login-ip:{request.remote_addr}', 10, 900)
        _rate_limit('admin-login-global', 50, 900)
        username = request.form.get('username', '')
        password = request.form.get('password', '')
        if len(username) > 100 or len(password) > 1024:
            raise AccountError('Incorrect username or password.', 401)
        password_ok = check_password_hash(app.config['ADMIN_PASSWORD_HASH'], password)
        username_ok = hmac.compare_digest(username.encode(), app.config['ADMIN_USERNAME'].encode())
        db = get_db()
        user = db.execute('SELECT * FROM account_users WHERE lower(email)=? AND suspended=0', (designated_admin_email(),)).fetchone()
        if not app.config['ADMIN_USERNAME'] or not password_ok or not username_ok or not is_credit_reviewer(user):
            raise AccountError('Incorrect username or password.', 401)
        token = secrets.token_urlsafe(32)
        with WRITE_LOCK:
            old = session.get('admin_token')
            if isinstance(old, str):
                db.execute('DELETE FROM account_sessions WHERE token_hash=?', (_digest(old),))
            db.execute('INSERT INTO account_sessions VALUES (?,?,?)', (_digest(token), user['id'], int(time.time()) + 8 * 3600))
            from .admin_console import _audit
            _audit(db, user, 'admin_login')
            db.commit()
        session['admin_token'] = token
        session['admin_credential_version'] = credential_version()
        session.setdefault('csrf', secrets.token_urlsafe(32))
        session['admin_login_csrf'] = secrets.token_urlsafe(32)
        return jsonify(ok=True)

    @app.post(route + '/logout')
    def admin_logout():
        if not enabled():
            abort(404)
        _csrf()
        token = session.pop('admin_token', None)
        session.pop('admin_credential_version', None)
        if isinstance(token, str):
            with WRITE_LOCK:
                db = get_db()
                db.execute('DELETE FROM account_sessions WHERE token_hash=?', (_digest(token),))
                db.commit()
        session.pop('admin_login_csrf', None)
        return redirect(scoped_path(_public_prefix(), admin_path()))
