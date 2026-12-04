import unittest
from werkzeug.security import generate_password_hash
from tests import test_admin_console as fixtures


class AdminAuthTests(unittest.TestCase):
    setUp = fixtures.AdminConsoleTests.setUp
    add_user = fixtures.AdminConsoleTests.add_user
    login = fixtures.AdminConsoleTests.login
    sql = fixtures.AdminConsoleTests.sql

    def configure(self):
        self.app.config.update(ADMIN_USERNAME='guolinn', ADMIN_PASSWORD_HASH=generate_password_hash('fictional-admin-password'))

    def sign_in(self, client, **changes):
        client.get('/agora/admin/guolinn')
        with client.session_transaction(path='/agora/') as s:
            csrf = s['admin_login_csrf']
        return client.post('/agora/admin/guolinn/login', data={'csrf':csrf,'username':'guolinn','password':'fictional-admin-password',**changes})

    def test_independent_login_preserves_user_session_and_guards_all_admin_pages(self):
        self.configure()
        client = self.login(self.member)
        self.assertEqual(client.get('/agora/admin/guolinn').status_code,401)
        self.assertEqual(self.client.get('/agora/admin/guolinn').status_code,401)
        self.assertEqual(self.client.get('/agora/admin/guolinn/commerce').status_code,404)
        self.assertEqual(self.sign_in(client).status_code,200)
        for suffix in ('','?view=surveys','/traffic','/commerce'):
            self.assertEqual(client.get('/agora/admin/guolinn'+suffix).status_code,200,suffix)
        self.assertEqual(client.get('/agora/api/account/session').json['user']['id'],self.member)
        with client.session_transaction(path='/agora/') as s:
            csrf=s['admin_login_csrf']
        self.assertEqual(client.post('/agora/admin/guolinn/logout',data={'csrf':csrf}).status_code,302)
        self.assertEqual(client.get('/agora/admin/guolinn').status_code,401)
        self.assertEqual(client.get('/agora/api/account/session').json['user']['id'],self.member)
        for path in ('/agora/admin','/agora/admin/login'):
            self.assertEqual(client.get(path).status_code,404)

    def test_credentials_csrf_expiry_and_revocation(self):
        self.configure();c=self.app.test_client()
        self.assertEqual(c.post('/agora/admin/guolinn/login',data={}).status_code,403)
        self.assertEqual(self.sign_in(c,password='wrong').status_code,401)
        self.assertEqual(self.sign_in(c,username='other').status_code,401)
        self.assertEqual(self.sign_in(c).status_code,200)
        self.assertIsNone(c.get('/agora/api/account/session').json['user'])
        self.app.config['ADMIN_PASSWORD_HASH']=generate_password_hash('replacement-test-password')
        self.assertEqual(c.get('/agora/admin/guolinn').status_code,401)
        self.configure();self.assertEqual(self.sign_in(c).status_code,200)
        self.sql('UPDATE account_sessions SET expires_at=0')
        self.assertEqual(c.get('/agora/admin/guolinn').status_code,401)
        self.assertEqual(self.sign_in(c).status_code,200)
        self.sql('DELETE FROM account_admins WHERE user_id=?',(self.admin,))
        self.assertEqual(c.get('/agora/admin/guolinn').status_code,401)
        self.assertEqual(self.sign_in(c).status_code,401)

    def test_rate_limit_and_post_logout_csrf(self):
        self.configure();c=self.app.test_client()
        for _ in range(10):
            self.assertEqual(self.sign_in(c,password='wrong').status_code,401)
        self.assertEqual(self.sign_in(c).status_code,429)
        self.assertEqual(c.post('/agora/admin/guolinn/logout',data={}).status_code,403)
