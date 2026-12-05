import unittest
from werkzeug.security import generate_password_hash
from tests import test_admin_console as fixtures


class AdminAuthTests(unittest.TestCase):
    setUp = fixtures.AdminConsoleTests.setUp
    add_user = fixtures.AdminConsoleTests.add_user
    login = fixtures.AdminConsoleTests.login
    sql = fixtures.AdminConsoleTests.sql

    def configure(self):
        self.app.config.update(ADMIN_USERNAME='operator', ADMIN_PASSWORD_HASH=generate_password_hash('fictional-admin-password'))

    def sign_in(self, client, **changes):
        client.get('/agora/admin/operator')
        with client.session_transaction(path='/agora/') as s:
            csrf = s['admin_login_csrf']
        return client.post('/agora/admin/operator/login', data={'csrf':csrf,'username':'operator','password':'fictional-admin-password',**changes})

    def test_independent_login_preserves_user_session_and_guards_all_admin_pages(self):
        self.configure()
        client = self.login(self.member)
        self.assertEqual(client.get('/agora/admin/operator').status_code,401)
        self.assertEqual(self.client.get('/agora/admin/operator').status_code,401)
        self.assertEqual(self.client.get('/agora/admin/operator/commerce').status_code,404)
        self.assertEqual(self.sign_in(client).status_code,200)
        for suffix in ('','?view=surveys','/traffic','/commerce'):
            self.assertEqual(client.get('/agora/admin/operator'+suffix).status_code,200,suffix)
        self.assertEqual(client.get('/agora/api/account/session').json['user']['id'],self.member)
        with client.session_transaction(path='/agora/') as s:
            csrf=s['admin_login_csrf']
        self.assertEqual(client.post('/agora/admin/operator/logout',data={'csrf':csrf}).status_code,302)
        self.assertEqual(client.get('/agora/admin/operator').status_code,401)
        self.assertEqual(client.get('/agora/api/account/session').json['user']['id'],self.member)
        for path in ('/agora/admin','/agora/admin/login'):
            self.assertEqual(client.get(path).status_code,404)

    def test_credentials_csrf_expiry_and_revocation(self):
        self.configure();c=self.app.test_client()
        self.assertEqual(c.post('/agora/admin/operator/login',data={}).status_code,403)
        self.assertEqual(self.sign_in(c,password='wrong').status_code,401)
        self.assertEqual(self.sign_in(c,username='other').status_code,401)
        self.assertEqual(self.sign_in(c).status_code,200)
        self.assertIsNone(c.get('/agora/api/account/session').json['user'])
        self.app.config['ADMIN_PASSWORD_HASH']=generate_password_hash('replacement-test-password')
        self.assertEqual(c.get('/agora/admin/operator').status_code,401)
        self.configure();self.assertEqual(self.sign_in(c).status_code,200)
        self.sql('UPDATE account_sessions SET expires_at=0')
        self.assertEqual(c.get('/agora/admin/operator').status_code,401)
        self.assertEqual(self.sign_in(c).status_code,200)
        self.sql('DELETE FROM account_admins WHERE user_id=?',(self.admin,))
        self.assertEqual(c.get('/agora/admin/operator').status_code,401)
        self.assertEqual(self.sign_in(c).status_code,401)

    def test_rate_limit_and_post_logout_csrf(self):
        self.configure();c=self.app.test_client()
        for _ in range(10):
            self.assertEqual(self.sign_in(c,password='wrong').status_code,401)
        self.assertEqual(self.sign_in(c).status_code,429)
        self.assertEqual(c.post('/agora/admin/operator/logout',data={}).status_code,403)

    def test_missing_operator_identity_never_grants_admin_access(self):
        self.configure()
        self.app.config['ADMIN_EMAIL']=''
        c=self.app.test_client()
        self.assertEqual(self.sign_in(c).status_code,401)
        self.app.config['ADMIN_PASSWORD_HASH']=''
        self.assertFalse(self.client.get('/agora/api/account/session').json['user']['isAdmin'])
        self.assertEqual(self.client.get('/agora/admin/operator').status_code,404)
        self.configure();self.app.config['ADMIN_EMAIL']='operator@example.com'
        self.app.config['ADMIN_USERNAME']=''
        self.assertEqual(self.sign_in(c,username='').status_code,401)

    def test_custom_admin_path_and_email_change(self):
        from server.gizmoapp_server import create_app
        self.configure()
        self.app=create_app({**dict(self.app.config),'ADMIN_SLUG':'team-control'},shell_variant='text')
        c=self.app.test_client()
        self.assertEqual(c.get('/agora/admin/operator').status_code,404)
        self.assertEqual(c.get('/agora/admin').status_code,404)
        self.assertEqual(c.get('/agora/admin/team-control').status_code,401)
        with c.session_transaction(path='/agora/') as s: csrf=s['admin_login_csrf']
        self.assertEqual(c.post('/agora/admin/team-control/login',data={'csrf':csrf,'username':'operator','password':'fictional-admin-password'}).status_code,200)
        commerce=c.get('/agora/admin/team-control/commerce')
        self.assertEqual(commerce.status_code,200)
        self.assertIn('href="/agora/admin/team-control"',commerce.text)
        self.app.config['ADMIN_EMAIL']='different@example.com'
        self.assertEqual(c.get('/agora/admin/team-control').status_code,401)
        self.assertEqual(c.get('/agora/admin/team-control/commerce').status_code,404)
        with self.assertRaises(ValueError):
            create_app({**dict(self.app.config),'ADMIN_SLUG':'../api'},shell_variant='text')

    def test_default_admin_login_path_and_logout(self):
        from server.gizmoapp_server import create_app
        self.configure()
        config=dict(self.app.config); config.pop('ADMIN_SLUG')
        # Explicit blank is the documented fresh-install default.
        self.app=create_app({**config,'ADMIN_SLUG':''},shell_variant='text')
        c=self.app.test_client()
        for path in ('/agora/admin','/agora/admin/'):
            response=c.get(path)
            self.assertEqual(response.status_code,401)
            self.assertIn('data-login-url="/agora/admin/login"',response.text)
        self.assertEqual(c.get('/agora/admin/operator').status_code,404)
        with c.session_transaction(path='/agora/') as s: csrf=s['admin_login_csrf']
        self.assertEqual(c.post('/agora/admin/login',data={'csrf':csrf,'username':'operator','password':'fictional-admin-password'}).status_code,200)
        self.assertEqual(c.get('/agora/admin').status_code,200)
        self.assertIn('href="/agora/admin"',c.get('/agora/admin/commerce').text)
        with c.session_transaction(path='/agora/') as s: csrf=s['admin_login_csrf']
        response=c.post('/agora/admin/logout',data={'csrf':csrf})
        self.assertEqual(response.headers['Location'],'/agora/admin')
        self.assertEqual(c.get('/agora/admin').status_code,401)
