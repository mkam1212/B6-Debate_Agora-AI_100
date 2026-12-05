import sqlite3
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

from server.gizmoapp_server import create_app
from server.gizmoapp_server.db import get_db
from server.gizmoapp_server.site_traffic import COOKIE, traffic_summary


class SiteTrafficTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'traffic.sqlite'
        self.app=create_app({'TESTING':True,'DB_PATH':self.path,'SECRET_KEY':'traffic-fixture','URL_PREFIX':'/agora','AUTO_MIGRATE':True},shell_variant='text')
        self.client=self.app.test_client()
        self.headers={'User-Agent':'Mozilla/5.0 FictionalBrowser','Sec-Fetch-Dest':'document'}

    def visit(self,path='/agora/',client=None,now=None,**headers):
        clock=SimpleNamespace(time=lambda:now if now is not None else time.time())
        with patch('server.gizmoapp_server.site_traffic.time',clock):
            return (client or self.client).get(path,headers={**self.headers,**headers})

    def totals(self,now=None):
        with self.app.app_context():return traffic_summary(get_db(),now)

    def test_browser_dedup_and_qr_source_survives_internal_navigation(self):
        self.visit('/agora/?source=qr')
        self.visit('/agora/app')
        self.visit('/agora/membership')
        info=self.totals()
        self.assertEqual(info['devices']['total'],1)
        self.assertEqual(info['qr']['total'],1)
        self.assertEqual(info['other']['total'],0)
        self.assertEqual(info['views']['total'],3)
        self.visit(client=self.app.test_client())
        self.assertEqual(self.totals()['devices']['total'],2)

    def test_returning_direct_visit_and_qr_are_not_double_counted_as_devices(self):
        now=int(time.time())
        self.visit('/agora/?source=qr',now=now)
        self.visit(now=now+1801)
        info=self.totals(now+1801)
        self.assertEqual(info['devices']['total'],1)
        self.assertEqual(info['qr']['total'],1)
        self.assertEqual(info['other']['total'],1)

    def test_cookie_is_signed_anonymous_and_scoped_and_tampering_is_safe(self):
        res=self.visit('/agora/?source=qr&session=private-session&email=private@example.com')
        # Existing root shared-link redirect does not count; the destination does.
        self.assertEqual(res.status_code,302)
        res=self.visit('/agora/app?source=qr&session=private-session&email=private@example.com')
        cookie=self.client.get_cookie(COOKIE,path='/agora')
        self.assertTrue(cookie.http_only);self.assertEqual(cookie.same_site,'Lax')
        self.assertIn('private, no-store',res.headers['Cache-Control'])
        with sqlite3.connect(self.path) as db:
            stored=db.execute('SELECT id FROM site_visitors').fetchone()[0]
            self.assertEqual(len(stored),64);self.assertNotEqual(stored,cookie.value)
            self.assertNotIn('private',str(db.execute('SELECT * FROM site_visitors').fetchall()))
        self.client.set_cookie(COOKIE,cookie.value+'tampered',path='/agora')
        self.assertEqual(self.visit().status_code,200)
        self.assertEqual(self.totals()['devices']['total'],2)
        self.app.config['SESSION_COOKIE_SECURE']=True
        secure=self.visit(client=self.app.test_client())
        self.assertIn('Secure',secure.headers['Set-Cookie'])

    def test_bots_prefetch_privacy_signals_and_non_pages_are_excluded(self):
        for headers in ({'User-Agent':'Googlebot'},{'User-Agent':'curl/8'},{'Purpose':'prefetch'},{'Sec-Purpose':'prefetch;prerender'},{'Sec-Fetch-Dest':'iframe'},{'DNT':'1'},{'Sec-GPC':'1'}):
            response=self.visit(**headers)
            self.assertNotIn(COOKIE,str(response.headers.getlist('Set-Cookie')))
        for path in ('/agora/healthz','/agora/readyz','/agora/app/text/commerce.js','/agora/admin/operator','/agora/api/account/session','/agora/unknown-page'):
            response=self.visit(path);response.close()
        self.client.head('/agora/',headers=self.headers)
        self.assertEqual(self.totals()['views']['total'],0)

    def test_school_api_shapes_and_errors_do_not_gain_visitor_cookie(self):
        before=self.client.get('/agora/api/account/session').json
        self.visit()
        after=self.client.get('/agora/api/account/session',headers=self.headers)
        self.assertEqual(set(before),set(after.json))
        self.assertNotIn(COOKIE,str(after.headers.getlist('Set-Cookie')))
        school=self.app.test_client()
        for path in ('/agora/api/account/session','/agora/api/account/usage','/agora/api/debate/sessions'):
            res=school.get(path,headers=self.headers)
            self.assertNotIn(COOKIE,str(res.headers.getlist('Set-Cookie')))
        self.assertEqual(self.totals()['views']['total'],1)

    def test_vancouver_day_rollover_and_current_registration_count(self):
        before_midnight=int(datetime(2026,12,5,tzinfo=ZoneInfo('America/Vancouver')).timestamp())-1
        self.visit(now=before_midnight)
        self.visit(now=before_midnight+2)
        with sqlite3.connect(self.path) as db:
            for uid,created in [('yesterday',before_midnight),('today',before_midnight+2)]:
                db.execute('INSERT INTO account_users(id,name,email,password_hash,created_at) VALUES (?,?,?,?,?)',(uid,uid,uid+'@example.com','unused',created))
        info=self.totals(before_midnight+2)
        self.assertEqual(info['views'],{'total':2,'today':1})
        self.assertEqual(info['devices'],{'total':1,'today':1})
        self.assertEqual(info['registered'],{'total':2,'today':1})

    def test_stats_failure_does_not_break_the_website(self):
        # Finish the pre-existing periodic attachment cleanup before isolating a
        # counter-write lock; the HEAD request itself must not add a visit.
        self.client.head('/agora/')
        with sqlite3.connect(self.path) as lock:
            lock.execute('BEGIN IMMEDIATE')
            with self.assertLogs(self.app.logger,level='WARNING'):
                response=self.visit()
            self.assertEqual(response.status_code,200)
            self.assertNotIn(COOKIE,str(response.headers.getlist('Set-Cookie')))
        self.assertEqual(self.totals()['views']['total'],0)

    def test_trusted_mount_is_used_for_cookie_path(self):
        app=create_app({'TESTING':True,'DB_PATH':self.path,'SECRET_KEY':'traffic-fixture','URL_PREFIX':'','AUTO_MIGRATE':True,'TRUST_PROXY':True},shell_variant='text')
        res=app.test_client().get('/',headers={**self.headers,'X-Forwarded-Prefix':'/member/demo','X-Forwarded-Proto':'https'})
        self.assertIn('Path=/member/demo',res.headers['Set-Cookie'])
        self.assertIn('Secure',res.headers['Set-Cookie'])
