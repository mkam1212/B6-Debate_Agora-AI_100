"""First-party, anonymous website reach. Never changes the shared client API."""
import hashlib
import re
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import request
from itsdangerous import BadData, URLSafeTimedSerializer

from .db import WRITE_LOCK
from .views import _public_prefix

COOKIE = 'agora_visitor'
MAX_AGE = 180 * 86400
TIMEZONE = ZoneInfo('America/Vancouver')
BOT = re.compile(r'bot|spider|crawler|headless|preview|curl|wget|python|httpx|monitor|healthcheck', re.I)
PAGES = {'application', 'commerce_membership', 'commerce_donate', 'commerce_spin'}




def local_day(now):
    return datetime.fromtimestamp(now, TIMEZONE).date().isoformat()


def traffic_summary(db, now=None):
    now = int(time.time()) if now is None else now
    day = local_day(now)
    midnight = int(datetime.fromtimestamp(now, TIMEZONE).replace(hour=0,minute=0,second=0,microsecond=0).timestamp())
    people = db.execute('SELECT COUNT(*) AS total,COALESCE(SUM(seen_qr),0) AS qr,COALESCE(SUM(seen_other),0) AS other FROM site_visitors').fetchone()
    today = db.execute('SELECT COUNT(DISTINCT visitor_id) AS total,COUNT(DISTINCT CASE WHEN source=\'qr\' THEN visitor_id END) AS qr,COUNT(DISTINCT CASE WHEN source=\'other\' THEN visitor_id END) AS other,COALESCE(SUM(views),0) AS views FROM site_visit_days WHERE day=?',(day,)).fetchone()
    registrations = db.execute('SELECT COUNT(*) AS total,COALESCE(SUM(created_at>=? AND created_at<=?),0) AS today FROM account_users',(midnight,now)).fetchone()
    return {
        'devices': {'total':people['total'],'today':today['total']},
        'qr': {'total':people['qr'],'today':today['qr']},
        'other': {'total':people['other'],'today':today['other']},
        'views': {'total':db.execute('SELECT COALESCE(SUM(views),0) FROM site_visit_days').fetchone()[0],'today':today['views']},
        'registered': dict(registrations),
        'since': local_day(db.execute('SELECT started_at FROM site_traffic_meta WHERE id=1').fetchone()[0]),
        'updatedAt': now,
    }


def register_traffic(app):
    serializer = URLSafeTimedSerializer(app.config['SECRET_KEY'],salt='anonymous-site-visitor-v1')

    @app.after_request
    def count_website_open(response):
        homepage = request.endpoint == 'index' and request.view_args.get('path') == ''
        if request.method != 'GET' or response.status_code != 200 or response.mimetype != 'text/html' or not (homepage or request.endpoint in PAGES):
            return response
        agent = request.headers.get('User-Agent','')
        purpose = (request.headers.get('Purpose','')+' '+request.headers.get('Sec-Purpose','')).lower()
        if not agent or BOT.search(agent) or 'prefetch' in purpose or 'prerender' in purpose or request.headers.get('DNT') == '1' or request.headers.get('Sec-GPC') == '1':
            return response
        if request.headers.get('Sec-Fetch-Dest') not in (None,'document'):
            return response
        raw = request.cookies.get(COOKIE,'')
        try:
            visitor = serializer.loads(raw,max_age=MAX_AGE)
            if not isinstance(visitor,str) or not re.fullmatch(r'[a-f0-9]{32}',visitor):
                raise BadData('Invalid visitor')
            new_cookie = False
        except BadData:
            visitor = secrets.token_hex(16)
            new_cookie = True
        identifier = hashlib.sha256(visitor.encode()).hexdigest()
        now = int(time.time())
        # Optional analytics must not delay discussion writes or commit their transactions.
        if not WRITE_LOCK.acquire(timeout=.1):
            return response
        try:
            with closing(sqlite3.connect(app.config['DB_PATH'],timeout=.25)) as db, db:
                db.execute('PRAGMA foreign_keys=ON')
                db.execute('BEGIN IMMEDIATE')
                previous = db.execute('SELECT last_seen,last_source FROM site_visitors WHERE id=?',(identifier,)).fetchone()
                source = 'qr' if request.args.get('source','').lower() == 'qr' else previous[1] if previous and 0 <= now-previous[0] < 1800 else 'other'
                db.execute('INSERT INTO site_visitors(id,first_seen,last_seen,last_source,seen_other,seen_qr) VALUES (?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET last_seen=excluded.last_seen,last_source=excluded.last_source,seen_other=MAX(site_visitors.seen_other,excluded.seen_other),seen_qr=MAX(site_visitors.seen_qr,excluded.seen_qr)',(identifier,now,now,source,int(source=='other'),int(source=='qr')))
                db.execute('INSERT INTO site_visit_days(day,visitor_id,source) VALUES (?,?,?) ON CONFLICT(day,visitor_id,source) DO UPDATE SET views=site_visit_days.views+1',(local_day(now),identifier,source))
        except sqlite3.Error:
            app.logger.warning('Website visit statistics unavailable; page served normally.')
            return response
        finally:
            WRITE_LOCK.release()
        # Do not expose a visitor identifier through shared HTML caches.
        response.headers['Cache-Control'] = 'private, no-store'
        if new_cookie:
            response.set_cookie(COOKIE,serializer.dumps(visitor),max_age=MAX_AGE,httponly=True,secure=app.config['SESSION_COOKIE_SECURE'] or request.is_secure,samesite='Lax',path=_public_prefix() or '/')
        return response
