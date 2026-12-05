import json
import secrets
import sqlite3
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from werkzeug.security import generate_password_hash
from server.gizmoapp_server import create_app
from server.gizmoapp_server.account_api import _digest
from server.gizmoapp_server.account_usage import ensure_wallet, award_invitation, reserve_reply
from server.gizmoapp_server.db import get_db, WRITE_LOCK
from server.gizmoapp_server.debate_sessions import create_session
from server.gizmoapp_server.model_usage import record_model_usage


class AdminConsoleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'db.sqlite'
        self.app = create_app({'TESTING': True, 'DB_PATH': self.path, 'SECRET_KEY':'admin-test', 'URL_PREFIX':'/agora','ADMIN_SLUG':'operator', 'AUTO_MIGRATE':True, 'RESEND_API_KEY':'test', 'RESEND_FROM_EMAIL':'test@example.com', 'PUBLIC_APP_URL':'https://agora.example.com'}, shell_variant='text')
        self.app.config['ADMIN_EMAIL'] = 'operator@example.com'
        self.password_hash = generate_password_hash('test-password-123')
        self.admin = self.add_user('admin', 'operator@example.com', admin=True)
        self.member = self.add_user('member', 'member@example.com')
        self.other = self.add_user('other', 'other@example.com')
        self.client = self.login(self.admin)
        with self.app.app_context():
            self.sid = create_session(get_db(), {'question':'<script>private question</script>', 'participants':[{'id':'voice', 'name':'Alex'}], 'messages':[{'kind':'user','body':'My private message'}, {'kind':'participant','roleId':'voice','body':'A private reply'}], 'pendingUserMessages':[], 'draft':'private draft', 'debateStarted':True,'paused':False}, self.member)['id']

    def add_user(self, uid, email, admin=False):
        with self.app.app_context():
            db = get_db()
            db.execute('INSERT INTO account_users(id,name,email,password_hash,created_at) VALUES (?,?,?,?,?)', (uid, uid.title(), email, self.password_hash, int(time.time())))
            ensure_wallet(db, uid)
            if admin:
                db.execute('INSERT INTO account_admins VALUES (?)', (uid,))
            db.commit()
        return uid

    def login(self, uid):
        client = self.app.test_client()
        token = secrets.token_hex(24)
        with self.app.app_context():
            get_db().execute('INSERT INTO account_sessions VALUES (?,?,?)', (_digest(token), uid, int(time.time())+1000))
            get_db().commit()
        with client.session_transaction() as s:
            s.update(account_token=token, csrf='test-csrf')
        return client

    def action(self, action, target, client=None, **extra):
        return (client or self.client).post('/agora/admin/operator/actions', data={'action':action,'target':target,'csrf':'test-csrf','operation':secrets.token_hex(16),'reason':'Test operation',**extra})

    def sql(self, sql, args=()):
        with sqlite3.connect(self.path) as db:
            return db.execute(sql,args).fetchall()

    def test_admin_requires_both_exact_account_and_privilege_everywhere(self):
        anonymous = self.app.test_client()
        for p in ['/agora/admin','/agora/admin/','/agora/admin/elsewhere']:
            self.assertEqual(self.client.get(p).status_code,404)
        self.assertEqual(anonymous.get('/agora/admin/operator').status_code,401)
        member = self.login(self.member)
        for p in ['/agora/admin/operator','/agora/admin/operator/export/user/member','/agora/admin/operator/export/conversation/'+self.sid,'/agora/admin/operator/attachments/none']:
            self.assertEqual(member.get(p).status_code,404)
        self.assertEqual(self.action('suspend','other',client=member).status_code,404)
        self.sql('INSERT INTO account_admins VALUES (?)', (self.member,))
        self.assertEqual(member.get('/agora/admin/operator').status_code,404)
        self.sql('DELETE FROM account_admins WHERE user_id=?', (self.admin,))
        self.assertEqual(self.client.get('/agora/admin/operator').status_code,404)

    def test_pages_escape_content_and_exports_never_include_auth_secrets(self):
        for suffix in ['', '?view=conversations','?view=requests','?view=usage','?view=audit','?user=member','?conversation='+self.sid]:
            response = self.client.get('/agora/admin/operator'+suffix)
            self.assertEqual(response.status_code,200,response.text[:200])
            self.assertIn('no-store',response.headers['Cache-Control'])
            self.assertEqual(response.headers['X-Frame-Options'],'DENY')
            self.assertNotIn('<script>private question</script>',response.text)

        result = self.client.get('/agora/admin/operator/export/user/member')
        self.assertEqual(result.status_code,200)
        for text in ['password_hash','token_hash','invite_code','payload_json', self.password_hash]:
            self.assertNotIn(text,result.text)
        self.assertEqual(result.json['conversations'][0]['messages'][0]['body'],'My private message')
        self.assertIn('attachment',result.headers['Content-Disposition'])

    def test_live_traffic_counts_require_exact_administrator(self):
        endpoint='/agora/admin/operator/traffic'
        anonymous=self.app.test_client()
        self.assertEqual(anonymous.get(endpoint).status_code,404)
        self.assertEqual(anonymous.get(endpoint,headers={'Authorization':'Bearer school-fixture'}).status_code,404)
        self.assertEqual(self.login(self.member).get(endpoint).status_code,404)
        self.sql('INSERT INTO account_admins VALUES (?)',(self.member,))
        self.assertEqual(self.login(self.member).get(endpoint).status_code,404)
        anonymous.get('/agora/?source=qr',headers={'User-Agent':'Mozilla/5.0 FictionalBrowser'})
        response=self.client.get(endpoint)
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json['registered']['total'],3)
        self.assertEqual(response.json['devices']['total'],1)
        self.assertEqual(response.json['qr']['total'],1)
        self.assertIn('no-store',response.headers['Cache-Control'])
        self.assertEqual(response.headers['X-Frame-Options'],'DENY')
        self.assertNotIn('email',response.text)
        page=self.client.get('/agora/admin/operator')
        self.assertIn('https://agora.example.com/agora/?source=qr',page.text)

    def test_csrf_self_lockout_and_invalid_actions_are_rejected(self):
        self.assertEqual(self.action('credits','member',csrf='',amount='100').status_code,403)
        for action in ['suspend','logout','disable_invites']:
            self.assertEqual(self.action(action,'admin').status_code,409)
        for amount in ['-1','1.2','1000001']:
            self.assertEqual(self.action('credits','member',amount=amount).status_code,400)
        self.assertEqual(self.action('credits','member',amount='100',reason='').status_code,400)
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id="member"')[0][0],50)

    def test_credit_edit_refunds_inflight_and_is_idempotent(self):
        with self.app.app_context():
            hold = reserve_reply(self.member,self.sid)
        operation = secrets.token_hex(16)
        for _ in range(2):
            self.assertEqual(self.action('credits','member',amount='77',operation=operation).status_code,200)
        self.assertEqual(self.sql('SELECT balance,spent FROM account_wallets WHERE user_id="member"'),[(77,0)])
        self.assertEqual(self.sql('SELECT state FROM account_reply_reservations WHERE id=?',(hold,)),[('refunded',)])
        self.assertEqual(self.sql('SELECT delta FROM account_usage_entries WHERE kind="admin_adjustment"'),[(27,)])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM admin_audit WHERE operation_id=?',(operation,)),[(1,)])
        self.assertEqual(self.action('credits','other',amount='77',operation=operation).status_code,409)

    def test_suspend_revokes_existing_sessions_login_and_host_spending(self):
        client=self.login('member')
        self.assertEqual(self.action('suspend','member').status_code,200)
        self.assertIsNone(client.get('/agora/api/account/session').json['user'])
        state=client.get('/agora/api/account/session').json
        response=client.post('/agora/api/account/sign-in',json={'email':'member@example.com','password':'test-password-123'},headers={'X-CSRF-Token':state['csrfToken']})
        self.assertEqual(response.status_code,403)
        with self.app.app_context():
            from server.gizmoapp_server.account_api import AccountError
            with self.assertRaises(AccountError):
                reserve_reply('member',self.sid)
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id="member"'),[(50,)])
        self.assertEqual(self.action('restore','member').status_code,200)
        self.assertEqual(self.login('member').get('/agora/api/account/usage').status_code,200)

    def test_block_stops_shared_links_members_and_refunds(self):
        import hashlib
        share='a'*32
        self.sql('UPDATE debate_sessions SET share_hash=? WHERE id=?',(hashlib.sha256(share.encode()).hexdigest(),self.sid))
        with self.app.app_context():
            hold=reserve_reply('member',self.sid)
        self.assertEqual(self.action('block',self.sid).status_code,200)
        self.assertEqual(self.login('member').get('/agora/api/debate/sessions/'+self.sid).status_code,404)
        self.assertEqual(self.app.test_client().get('/agora/api/debate/sessions/'+self.sid+'?share='+share).status_code,404)
        self.assertEqual(self.sql('SELECT state FROM account_reply_reservations WHERE id=?',(hold,)),[('refunded',)])
        self.assertEqual(self.action('unblock',self.sid).status_code,200)
        self.assertEqual(self.sql('SELECT paused,share_hash FROM debate_sessions WHERE id=?',(self.sid,)),[(1,None)])

    def test_credit_request_approval_once(self):
        self.sql('INSERT INTO account_credit_requests(id,user_id,created_at) VALUES (?,?,?)',('request','member',int(time.time())))
        self.assertEqual(self.action('approve_credit','request',amount='125').status_code,200)
        self.assertEqual(self.action('approve_credit','request',amount='125').status_code,409)
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id="member"'),[(175,)])

    def test_provider_usage_keeps_unknown_counts_separate(self):
        with self.app.test_request_context('/api/debate/sessions/'+self.sid+'/reply'):
            from flask import request
            request.view_args={'session_id':self.sid}
            record_model_usage(SimpleNamespace(prompt_tokens=123,completion_tokens=45),'model-a')
            record_model_usage(None,'model-b')
        self.assertEqual(self.sql('SELECT payer_id,input_tokens,output_tokens FROM model_usage'),[('member',123,45),('member',None,None)])

    def test_search_and_pagination(self):
        response=self.client.get('/agora/admin/operator?q=member')
        self.assertIn('member@example.com',response.text)
        self.assertNotIn('other@example.com',response.text)
        for path in ['?offset=-1','?offset=nope','?view=unknown']:
            self.assertIn(self.client.get('/agora/admin/operator'+path).status_code,(400,404))

    def send_invites(self, client, emails):
        return client.post('/agora/api/account/invites',json={'emails':emails},headers={'X-CSRF-Token':'test-csrf'})

    def test_invitation_cap_is_lifetime_atomic_and_retries_do_not_use_slots(self):
        client=self.login('member')
        with patch('server.gizmoapp_server.account_invites._deliver',return_value=True) as mail:
            for i in range(4):
                self.assertEqual(self.send_invites(client,[f'friend{i}@example.com']).status_code,200)
            # Whole batch is rejected, not partially emailed without notifying the client.
            self.assertEqual(self.send_invites(client,['last@example.com','sixth@example.com']).status_code,409)
            self.assertEqual(mail.call_count,4)
            self.assertEqual(self.send_invites(client,['last@example.com']).status_code,200)
            self.assertEqual(self.send_invites(client,['last@example.com']).json['alreadyInvited'],['last@example.com'])
            self.assertEqual(self.send_invites(client,['sixth@example.com']).status_code,409)
            self.assertEqual(mail.call_count,5)
        self.assertEqual(self.sql('SELECT COUNT(*) FROM account_invite_slots WHERE inviter_id="member"'),[(5,)])

    def test_failed_delivery_can_retry_at_limit_but_cannot_rotate_addresses(self):
        client=self.login('member')
        emails=[f'friend{i}@example.com' for i in range(5)]
        with patch('server.gizmoapp_server.account_invites._deliver',return_value=False):
            self.assertEqual(self.send_invites(client,emails).json['failed'],emails)
        with patch('server.gizmoapp_server.account_invites._deliver',return_value=True) as mail:
            self.assertEqual(self.send_invites(client,['sixth@example.com']).status_code,409)
            self.assertEqual(self.send_invites(client,[emails[0]]).status_code,200)
            self.assertEqual(mail.call_count,1)

    def test_referral_links_cannot_bypass_five_reward_limit(self):
        for i in range(7):
            uid=self.add_user(f'new{i}',f'new{i}@example.com')
            with self.app.app_context():
                db=get_db()
                db.execute('BEGIN IMMEDIATE')
                award_invitation(db,uid,'member')
                award_invitation(db,uid,'member')
                db.commit()
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id="member"'),[(550,)])
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id="new5"'),[(50,)])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM account_referrals WHERE inviter_id="member"'),[(5,)])

    def test_email_and_link_share_slots_and_email_claim_stays_redeemable(self):
        client=self.login('member')
        with patch('server.gizmoapp_server.account_invites._deliver',return_value=True):
            self.send_invites(client,[f'new{i}@example.com' for i in range(5)])
        for uid,email in [('outsider','outsider@example.com'),('new0','new0@example.com')]:
            self.add_user(uid,email)
            with self.app.app_context():
                db=get_db(); db.execute('BEGIN IMMEDIATE'); award_invitation(db,uid,'member'); db.commit()
        self.assertEqual(self.sql('SELECT invitee_id FROM account_referrals'),[('new0',)])
        self.assertEqual(self.sql('SELECT state FROM account_email_invites WHERE email="new0@example.com"'),[('accepted',)])

    def test_concurrent_email_requests_cannot_overbook_last_slot(self):
        client=self.login('member')
        with patch('server.gizmoapp_server.account_invites._deliver',return_value=True):
            self.send_invites(client,[f'friend{i}@example.com' for i in range(4)])
            clients=[self.login('member'),self.login('member')]
            with ThreadPoolExecutor(max_workers=2) as pool:
                results=list(pool.map(lambda item:self.send_invites(item[1],[f'race{item[0]}@example.com']).status_code,enumerate(clients)))
        self.assertEqual(sorted(results),[200,409])
        self.assertEqual(self.sql('SELECT COUNT(*) FROM account_invite_slots WHERE inviter_id="member"'),[(5,)])

    def test_invite_controls_do_not_change_legacy_api_shapes(self):
        client=self.login('member')
        state=client.get('/agora/api/account/session').json
        self.assertTrue({'user','csrfToken','usage','invitation','starterAllowance'} <= state.keys())
        self.assertTrue({'remaining','used','earned','invites','rewardPerInvite','starterAllowance','inviteCode','creditRequest','entries'} <= state['usage'].keys())
        self.assertEqual(self.action('disable_invites','member').status_code,200)
        with patch('server.gizmoapp_server.account_invites._deliver') as mail:
            self.assertEqual(self.send_invites(client,['friend@example.com']).status_code,403)
            mail.assert_not_called()
        self.add_user('new','new@example.com')
        with self.app.app_context():
            db=get_db(); db.execute('BEGIN IMMEDIATE'); award_invitation(db,'new','member'); db.commit()
        self.assertEqual(self.sql('SELECT COUNT(*) FROM account_referrals'),[(0,)])

    def test_migration_backfills_legacy_slots_without_clawing_back_rewards(self):
        from server.gizmoapp_server.db import SCHEMA_MIGRATIONS, initialize_database
        legacy=Path(self.temp.name)/'legacy.sqlite'
        with sqlite3.connect(legacy) as db:
            db.execute('CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY,applied_at TEXT DEFAULT CURRENT_TIMESTAMP)')
            for version,sql in SCHEMA_MIGRATIONS.items():
                if version<21:
                    db.executescript(sql)
                    db.execute('INSERT INTO schema_migrations(version) VALUES (?)',(version,))
            for i in range(7):
                uid=f'legacy{i}'
                db.execute('INSERT INTO account_users(id,name,email,password_hash,created_at) VALUES (?,?,?,?,0)',(uid,uid,uid+'@example.com','unused'))
                db.execute('INSERT INTO account_wallets(user_id,invite_code,balance) VALUES (?,?,?)',(uid,uid,650 if i==0 else 150))
                if i:
                    db.execute('INSERT INTO account_referrals VALUES (?,?,100,0)',(uid,'legacy0'))
            before=db.execute('SELECT * FROM account_wallets ORDER BY user_id').fetchall()
        config={**self.app.config,'DB_PATH':legacy}
        initialize_database(config)
        initialize_database(config)
        with sqlite3.connect(legacy) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM account_invite_slots WHERE inviter_id="legacy0"').fetchone()[0],6)
            self.assertEqual(db.execute('SELECT * FROM account_wallets ORDER BY user_id').fetchall(),before)

    def test_model_stream_records_terminal_usage_once_without_changing_text(self):
        from server.gizmoapp_server import llm
        chunks=[SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content='Hello'),finish_reason='stop')],usage=None),SimpleNamespace(choices=[],usage=SimpleNamespace(prompt_tokens=40,completion_tokens=7))]
        with self.app.test_request_context('/test'), patch.object(llm,'_get_client'), patch.object(llm,'_create_completion',return_value=(iter(chunks),{})):
            self.assertEqual(list(llm.stream_chat([{'role':'user','content':'hello'}],model='test-model')),['Hello'])
        self.assertEqual(self.sql('SELECT input_tokens,output_tokens FROM model_usage'),[(40,7)])
