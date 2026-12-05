import unittest
from concurrent.futures import ThreadPoolExecutor
from server.gizmoapp_server.db import get_db
from server.gizmoapp_server.first_survey import mark_completed
from server.gizmoapp_server.debate_sessions import fetch_session
from tests import test_admin_console as fixtures

class FirstSurveyTests(unittest.TestCase):
    setUp=fixtures.AdminConsoleTests.setUp
    add_user=fixtures.AdminConsoleTests.add_user
    login=fixtures.AdminConsoleTests.login
    sql=fixtures.AdminConsoleTests.sql

    def eligible(self):
        with self.app.app_context():
            db=get_db(); mark_completed(db,fetch_session(db,self.sid)); db.commit()

    def post(self,client=None,**data):
        return (client or self.login(self.member)).post('/agora/api/account/first-survey',json={'action':'submit','answers':[1,2,3,4],'comment':'<script>Not for me.</script>',**data},headers={'X-CSRF-Token':'test-csrf'})

    def test_requires_completion_auth_and_csrf(self):
        self.assertEqual(self.app.test_client().get('/agora/api/account/first-survey').status_code,401)
        self.assertEqual(self.post().status_code,409)
        self.eligible()
        self.assertEqual(self.post(self.login(self.other)).status_code,409)
        self.assertEqual(self.login(self.member).post('/agora/api/account/first-survey',json={}).status_code,403)

    def test_one_prompt_and_one_reward_even_for_low_ratings(self):
        self.eligible();self.eligible();c=self.login(self.member)
        self.assertTrue(c.get('/agora/api/account/first-survey').json['autoShow'])
        self.assertTrue(self.post(c,action='show').json['show'])
        self.assertFalse(self.post(c,action='show').json['show'])
        self.assertTrue(c.get('/agora/api/account/first-survey').json['eligible'])
        before=self.sql('SELECT balance FROM account_wallets WHERE user_id=?',(self.member,))[0][0]
        self.assertEqual(self.post(c,answers=[1,1,1,1]).json['awarded'],50)
        self.assertEqual(self.post(c).json['awarded'],0)
        self.assertFalse(c.get('/agora/api/account/first-survey').json['eligible'])
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id=?',(self.member,))[0][0],before+50)
        self.assertEqual(self.sql("SELECT COUNT(*) FROM account_usage_entries WHERE kind='first_survey'")[0][0],1)
        self.assertEqual(self.sql('SELECT appeal FROM first_conversation_surveys')[0][0],1)

    def test_validation_and_admin_only_escaped_answers(self):
        self.eligible()
        for answers in ([1], [0,1,2,3], [True,1,2,3], ['1',2,3,4]):
            self.assertEqual(self.post(answers=answers).status_code,400)
        self.assertEqual(self.post(comment='x'*2001).status_code,400)
        self.assertEqual(self.post().status_code,200)
        r=self.client.get('/agora/admin/operator?view=surveys')
        self.assertEqual(r.status_code,200)
        self.assertIn('&lt;script&gt;Not for me.&lt;/script&gt;',r.text)
        self.assertEqual(self.login(self.other).get('/agora/admin/operator?view=surveys').status_code,404)

    def test_concurrent_submissions_cannot_double_reward(self):
        self.eligible();clients=[self.login(self.member),self.login(self.member)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            rewards=list(pool.map(lambda c:self.post(c).json['awarded'],clients))
        self.assertEqual(sorted(rewards),[0,50])
