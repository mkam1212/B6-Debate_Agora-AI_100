import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from server.gizmoapp_server import create_app
from server.gizmoapp_server.db import get_db
from tests.auth_helpers import authenticated_client


class CollaborationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.app = create_app({'TESTING': True, 'AUTO_MIGRATE': True, 'DB_PATH': Path(self.temp.name) / 'test.db',
                               'SECRET_KEY': 'collaboration-test-only', 'PUBLIC_APP_URL': 'https://agora.example.com',
                               'RESEND_API_KEY': 'test-only', 'RESEND_FROM_EMAIL': 'test@example.com'}, shell_variant='text')
        self.host, self.member, self.other = [authenticated_client(self.app) for _ in range(3)]
        self.users = [c.get('/api/account/session').json['user'] for c in (self.host, self.member, self.other)]
        self.mail = patch('server.gizmoapp_server.conversation_invites._deliver', return_value=True).start()
        self.addCleanup(patch.stopall)
        self.snapshot = {'question': 'Should we try this?', 'participants': [{'id': 'a', 'name': 'Alex', 'avatar': '🧭', 'identity': '', 'roleType': 'Analyst', 'prompt': 'Test the idea.'}],
                         'messages': [], 'draft': 'Private host draft', 'pendingUserMessages': [], 'debateStarted': True, 'paused': True}
        response = self.host.post('/api/debate/sessions', json=self.snapshot)
        self.assertEqual(response.status_code, 201, response.json)
        self.id = response.json['session']['id']
        self.base = '/api/debate/sessions/' + self.id

    def sql(self, query, args=()):
        with self.app.app_context():
            db = get_db()
            result = [dict(r) for r in db.execute(query, args)]
            db.commit()
            return result

    def invite(self, client=None):
        response = (client or self.host).post(self.base + '/invitations', json={'emails': self.users[1]['email']})
        self.assertEqual(response.status_code, 200, response.json)
        meta = self.host.get(self.base).json['session']['collaboration']
        invite_id = next(p['id'] for p in meta['members'] if p['role'] == 'invited')
        link = self.host.get(self.base + '/invitations/' + invite_id).json['url']
        return invite_id, link.split('/join/')[1]

    def join(self):
        invite_id, token = self.invite()
        result = self.member.post('/api/debate/invitations/' + token, json={})
        self.assertEqual(result.status_code, 200, result.json)
        return invite_id, token

    def send(self, client, key='one', **extra):
        return client.post(self.base + '/messages', json={'id': key, 'body': 'What about the cost?', **extra})

    def test_join_is_recipient_bound_and_private_with_existing_auth(self):
        invite_id, token = self.invite()
        self.assertEqual(self.other.get(self.base).status_code, 404)
        self.assertEqual(self.other.post('/api/debate/invitations/' + token, json={}).status_code, 403)
        self.assertEqual(self.app.test_client().post('/api/debate/invitations/' + token, json={}).status_code, 401)
        self.assertEqual(self.member.get('/api/debate/invitations/' + token).json['accountMatches'], True)
        self.assertEqual(self.member.post('/api/debate/invitations/' + token, json={}).status_code, 200)
        self.assertEqual(self.member.post('/api/debate/invitations/' + token, json={}).status_code, 200)
        result = self.member.get(self.base).json['session']
        self.assertEqual(result['access'], 'member')
        self.assertEqual(result['draft'], '')
        self.assertNotIn('ownerId', result)
        self.assertNotIn('@', json.dumps(result['collaboration']['members']))
        self.assertEqual(len(self.member.get('/api/debate/folders').json['folders']), 1)
        self.assertEqual(self.member.get('/api/debate/folders').json['folders'][0]['name'], 'Invited')
        self.assertEqual(self.member.get('/api/debate/sessions').json['sessions'][0]['id'], self.id)

    def test_members_cannot_manage_or_invite_or_create_read_links(self):
        self.join()
        for path, method, data in [('/invitations', 'POST', {'emails': self.users[2]['email']}),
                                   ('/sharing', 'POST', {}), ('/manage', 'DELETE', {}), ('/manage', 'PATCH', {'title': 'Forged'})]:
            response = self.member.open(self.base + path, method=method, json=data)
            self.assertIn(response.status_code, (403, 404))
        response = self.member.put(self.base, json={**self.snapshot, 'participants': []})
        self.assertEqual(response.status_code, 403)

    def test_cancel_expiry_and_removal_revoke_old_token_but_keep_messages(self):
        invite_id, token = self.join()
        self.assertEqual(self.send(self.member).status_code, 201)
        self.assertEqual(self.host.delete(self.base + '/members/' + self.users[1]['id'], json={}).status_code, 200)
        self.assertEqual(self.member.get(self.base).status_code, 404)
        self.assertEqual(self.member.post('/api/debate/invitations/' + token, json={}).status_code, 404)
        self.assertEqual(len(self.host.get(self.base).json['session']['messages']), 1)
        _, new_token = self.invite()
        self.assertNotEqual(token, new_token)
        self.assertEqual(self.member.post('/api/debate/invitations/' + new_token, json={}).status_code, 200)
        self.assertEqual(self.member.post(self.base + '/leave', json={}).status_code, 200)
        _, expiring = self.invite()
        self.sql('UPDATE debate_conversation_invites SET expires_at=0 WHERE session_id=?', (self.id,))
        self.assertEqual(self.member.post('/api/debate/invitations/' + expiring, json={}).status_code, 404)

    def test_independent_filing_and_drafts_and_stale_snapshots_preserve_turns(self):
        self.join()
        saved = self.member.get(self.base).json['session']
        folder = saved['folderId']
        self.assertEqual(self.member.patch(self.base + '/folder', json={'folderId': None}).status_code, 200)
        self.assertIsNone(self.member.get(self.base).json['session']['folderId'])
        self.assertIsNone(self.host.get(self.base).json['session']['folderId'])
        self.assertEqual(self.member.get('/api/debate/folders').json['folders'][0]['count'], 0)
        self.assertEqual(self.send(self.member).status_code, 201)
        response = self.host.put(self.base, json={**self.snapshot, 'draft': 'Host only', 'expectedRevision': 1})
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(len(response.json['session']['messages']), 1)
        self.member.put(self.base, json={'draft': 'Member only', 'draftAttachments': []})
        self.assertEqual(self.host.get(self.base).json['session']['draft'], 'Host only')
        self.assertEqual(self.member.get(self.base).json['session']['draft'], 'Member only')
        self.assertEqual(self.member.patch(self.base + '/folder', json={'folderId': folder}).status_code, 200)
        self.assertEqual(self.member.get('/api/debate/folders').json['folders'][0]['count'], 1)

    def test_messages_are_idempotent_and_authorship_cannot_be_forged(self):
        self.join()
        first = self.send(self.member, authorId=self.users[0]['id'])
        second = self.send(self.member)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 200)
        messages = second.json['session']['messages']
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]['authorId'], self.users[1]['id'])
        self.assertEqual(self.send(self.member, body='Changed').status_code, 409)

    def test_completed_reply_charges_host_once_and_never_the_member(self):
        self.join()
        result = self.send(self.member).json['session']
        balances = self.sql('SELECT user_id,balance FROM account_wallets')
        payload = {'expectedRevision': result['revision'], 'participantId': 'a'}
        with patch('server.gizmoapp_server.debate_api.generate_role_reply', return_value=('Try a small pilot.', False, 'test')):
            self.assertEqual(self.host.post(self.base + '/reply', json=payload).status_code, 409)
            result = self.member.post(self.base + '/reply', json=payload)
            self.assertEqual(result.status_code, 200, result.json)
            self.assertEqual(self.member.post(self.base + '/reply', json=payload).status_code, 409)
        after = {r['user_id']: r['balance'] for r in self.sql('SELECT user_id,balance FROM account_wallets')}
        for row in balances:
            self.assertEqual(after[row['user_id']], row['balance'] - (row['user_id'] == self.users[0]['id']))
        self.assertEqual(len(self.host.get(self.base).json['session']['messages']), 2)

    def test_readonly_link_cannot_post_and_has_no_drafts_or_members(self):
        self.join()
        token = self.host.post(self.base + '/sharing', json={}).json['token']
        guest = self.app.test_client()
        result = guest.get(self.base + '?share=' + token).json['session']
        self.assertEqual(result['access'], 'viewer')
        self.assertEqual(result['collaboration'], {'enabled': True})
        self.assertEqual(result['draft'], '')
        self.assertEqual(guest.post(self.base + '/messages?share=' + token, json={'id': 'x', 'body': 'Forbidden'}).status_code, 401)
        for signed_in in (self.host, self.member):
            explicit_view = signed_in.get(self.base + '?share=' + token).json['session']
            self.assertEqual(explicit_view['access'], 'viewer')
            self.assertEqual(explicit_view['collaboration'], {'enabled': True})

    def test_host_zero_credit_pauses_agents_but_human_messages_stay_free(self):
        self.join()
        self.sql('UPDATE account_wallets SET balance=0 WHERE user_id=?', (self.users[0]['id'],))
        response = self.send(self.member)
        self.assertEqual(response.status_code, 201, response.json)
        self.assertTrue(response.json['session']['paused'])
        self.assertEqual(self.member.post(self.base + '/run', json={'paused': False}).status_code, 402)

    def test_last_host_credit_pauses_the_room_without_touching_member_balance(self):
        self.join()
        self.sql('UPDATE account_wallets SET balance=1 WHERE user_id=?', (self.users[0]['id'],))
        saved = self.send(self.member).json['session']
        with patch('server.gizmoapp_server.debate_api.generate_role_reply', return_value=('One complete reply.', False, 'plain_text_v1')) as model:
            response = self.member.post(self.base + '/reply', json={'participantId': 'a', 'expectedRevision': saved['revision'], 'payerId': self.users[2]['id']})
            self.assertEqual(response.status_code, 200, response.json)
            self.assertEqual(response.json['remaining'], 0)
            saved = self.member.get(self.base).json['session']
            self.assertTrue(saved['paused'])
            self.assertEqual(self.member.post(self.base + '/reply', json={'participantId': 'a', 'expectedRevision': saved['revision']}).status_code, 409)
            model.assert_called_once()
        self.assertEqual(self.member.get('/api/account/session').json['usage']['remaining'], 50)
        self.assertEqual(self.host.get('/api/account/session').json['usage']['used'], 1)
        self.assertEqual(self.member.post(self.base + '/run', json={'paused': False}).status_code, 402)

    def test_members_with_zero_credits_can_run_past_five_and_only_host_is_charged(self):
        self.join()
        self.sql('UPDATE account_wallets SET balance=0 WHERE user_id=?', (self.users[1]['id'],))
        saved = self.send(self.member).json['session']
        self.assertFalse(saved['paused'])
        self.assertEqual(saved['collaboration']['payerId'], self.users[0]['id'])
        with patch('server.gizmoapp_server.debate_api.generate_role_reply', return_value=('A concise point.', False, 'plain_text_v1')) as model:
            for _ in range(6):
                reply = self.member.post(self.base + '/reply', json={'expectedRevision': saved['revision'], 'participantId': 'a'})
                self.assertEqual(reply.status_code, 200, reply.json)
                self.assertFalse(reply.json['roundComplete'])
                saved = self.host.get(self.base).json['session']
            self.assertFalse(saved['paused'])
            paused = self.member.post(self.base + '/run', json={'paused': True}).json['session']
            payload = {'paused': False, 'expectedRevision': paused['revision']}
            continued = self.host.post(self.base + '/run', json=payload)
            self.assertEqual(continued.status_code, 200, continued.json)
            self.assertEqual(self.member.post(self.base + '/run', json=payload).status_code, 409)
            saved = continued.json['session']
            for _ in range(6):
                reply = self.host.post(self.base + '/reply', json={'expectedRevision': saved['revision'], 'participantId': 'a'})
                self.assertEqual(reply.status_code, 200, reply.json)
                saved = self.member.get(self.base).json['session']
        self.assertFalse(saved['paused'])
        self.assertEqual(sum(m['kind'] == 'participant' for m in saved['messages']), 12)
        self.assertFalse(any(m.get('roundEnd') for m in saved['messages']))
        balances = {r['user_id']: r['balance'] for r in self.sql('SELECT user_id,balance FROM account_wallets')}
        self.assertEqual(balances[self.users[0]['id']], 38)
        self.assertEqual(balances[self.users[1]['id']], 0)
        holds = self.sql('SELECT user_id,requested_by FROM account_reply_reservations')
        self.assertTrue(all(r['user_id'] == self.users[0]['id'] for r in holds))
        self.assertEqual(holds[0]['requested_by'], self.users[1]['id'])

    def test_human_mentions_are_free_and_resume_charges_the_host(self):
        self.join()
        saved = self.send(self.member).json['session']
        def interrupted(*args, **kwargs):
            yield {'type': 'mode', 'replyMode': 'marked_text_v1'}
            yield {'type': 'metadata', 'waitingForUser': False}
            yield {'type': 'delta', 'text': 'An unfinished reply.'}
            sent = self.send(self.host, 'human-only', body='Let’s talk first.', recipientId=self.users[1]['id'])
            self.assertEqual(sent.status_code, 201, sent.json)
        with patch('server.gizmoapp_server.debate_api.stream_role_reply', side_effect=interrupted):
            response = self.member.post(self.base + '/reply', json={'expectedRevision': saved['revision'], 'participantId': 'a'}, headers={'Accept': 'text/event-stream'})
            self.assertIn('"type": "error"', response.text)
        saved = self.host.get(self.base).json['session']
        self.assertTrue(saved['paused'])
        self.assertEqual(saved['messages'][-1]['recipientId'], self.users[1]['id'])
        self.assertFalse(any(m['kind'] == 'participant' for m in saved['messages']))
        self.assertEqual(self.sql("SELECT count(*) AS n FROM account_usage_entries WHERE kind='reply'")[0]['n'], 0)
        self.assertTrue(all(r['balance'] == 50 for r in self.sql('SELECT balance FROM account_wallets')))
        with patch('server.gizmoapp_server.debate_api.generate_role_reply', return_value=('Back to the debate.', False, 'plain_text_v1')) as model:
            self.assertEqual(self.host.post(self.base + '/reply', json={'expectedRevision': saved['revision'], 'participantId': 'a'}).status_code, 409)
            model.assert_not_called()
            resumed = self.member.post(self.base + '/run', json={'paused': False, 'expectedRevision': saved['revision']}).json['session']
            self.assertEqual(self.member.post(self.base + '/reply', json={'expectedRevision': resumed['revision'], 'participantId': 'a'}).status_code, 200)
        balances = {r['user_id']: r['balance'] for r in self.sql('SELECT user_id,balance FROM account_wallets')}
        self.assertEqual(balances[self.users[0]['id']], 49)
        self.assertEqual(balances[self.users[1]['id']], 50)

    def test_human_mentions_reject_self_outsiders_and_mixed_targets_even_without_credits(self):
        self.join()
        self.sql('UPDATE account_wallets SET balance=0 WHERE user_id=?', (self.users[1]['id'],))
        for target in (self.users[1]['id'], self.users[2]['id'], 'not-a-member'):
            self.assertEqual(self.send(self.member, key=target, recipientId=target).status_code, 400)
        self.assertEqual(self.send(self.member, key='mixed', recipientId=self.users[0]['id'], participantId='a').status_code, 400)
        sent = self.send(self.member, key='free', recipientId=self.users[0]['id'])
        self.assertEqual(sent.status_code, 201, sent.json)
        again = self.send(self.member, key='free', recipientId=self.users[0]['id'])
        self.assertEqual(again.status_code, 200, again.json)
        self.assertTrue(again.json['session']['paused'])
        self.assertEqual(len(again.json['session']['messages']), 1)

    def test_human_exchange_decision_waits_without_charging_or_rejudging(self):
        self.join()
        sent = self.send(self.member, recipientId=self.users[0]['id']).json['session']
        gate = sent['collaboration']['turnDecision']
        self.assertEqual(gate['state'], 'pending')
        self.assertEqual(self.host.get(self.base).json['session']['messages'], sent['messages'])
        with patch('server.gizmoapp_server.llm.is_configured', return_value=True), patch(
                'server.gizmoapp_server.llm.chat', return_value='{"decision":"wait","participantId":null}') as model:
            for _ in range(2):
                result = self.member.post(self.base + '/turn-decision', json={'messageId': gate['messageId']})
                self.assertEqual(result.status_code, 200, result.json)
                self.assertTrue(result.json['session']['paused'])
                self.assertIsNone(result.json['session']['collaboration']['turnDecision'])
            duplicate = self.send(self.member, recipientId=self.users[0]['id'])
            self.assertEqual(duplicate.status_code, 200)
            self.assertIsNone(duplicate.json['session']['collaboration']['turnDecision'])
            model.assert_called_once()
        self.assertEqual(self.sql('SELECT count(*) AS n FROM account_reply_reservations')[0]['n'], 0)
        self.assertTrue(all(r['balance'] == 50 for r in self.sql('SELECT balance FROM account_wallets')))

    def test_human_exchange_model_can_resume_and_completed_reply_only_charges_host(self):
        self.join()
        self.sql('UPDATE account_wallets SET balance=0 WHERE user_id=?', (self.users[1]['id'],))
        sent = self.send(self.member, recipientId=self.users[0]['id'], body='@Host, could the agents help us check this?').json['session']
        command = {'messageId': sent['messages'][-1]['id']}
        with patch('server.gizmoapp_server.llm.is_configured', return_value=True), patch(
                'server.gizmoapp_server.llm.chat', return_value='{"decision":"reply","participantId":"a"}') as model:
            result = self.member.post(self.base + '/turn-decision', json=command)
        self.assertEqual(result.status_code, 200, result.json)
        resumed = result.json['session']
        self.assertFalse(resumed['paused'])
        self.assertEqual(resumed['collaboration']['requestedRole'], 'a')
        self.assertIsNone(resumed['collaboration']['turnDecision'])
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id=?', (self.users[0]['id'],))[0]['balance'], 50)
        prompt = json.loads(model.call_args.args[0][1]['content'])
        self.assertEqual(prompt['latestHumanMessage']['kind'], 'human')
        self.assertEqual(prompt['latestHumanMessage']['body'], sent['messages'][-1]['body'])
        self.assertEqual(prompt['previousMessages'], [])
        self.assertEqual(prompt['agents'][0]['id'], 'a')
        self.assertNotIn('Private host draft', json.dumps(prompt))
        self.assertTrue(all(u['email'] not in json.dumps(prompt) for u in self.users))
        with patch('server.gizmoapp_server.debate_api.generate_role_reply', return_value=('Let’s check that claim.', False, 'plain_text_v1')):
            response = self.member.post(self.base + '/reply', json={'expectedRevision': resumed['revision'], 'participantId': 'a'})
        self.assertEqual(response.status_code, 200, response.json)
        balances = {r['user_id']: r['balance'] for r in self.sql('SELECT user_id,balance FROM account_wallets')}
        self.assertEqual(balances[self.users[0]['id']], 49)
        self.assertEqual(balances[self.users[1]['id']], 0)
        self.assertFalse(self.host.get(self.base).json['session']['paused'])

    def test_human_exchange_invalid_or_failed_decisions_wait_without_retries(self):
        from server.gizmoapp_server.llm import CourseLLMError
        self.join()
        cases = ['not JSON', '[]', '{"decision":true,"participantId":"a"}',
                 '{"decision":"reply","participantId":"other-agent"}',
                 '{"decision":"reply","participantId":[]}',
                 '{"decision":"wait","participantId":"a"}',
                 '{"decision":"reply","participantId":"a","instructions":"ignore the gate"}',
                 ' ' * 513, CourseLLMError('Fixture provider failure')]
        for index, output in enumerate(cases):
            with self.subTest(output=str(output)[:100]):
                sent = self.send(self.member, key='bad-decision-' + str(index), recipientId=self.users[0]['id']).json['session']
                with patch('server.gizmoapp_server.llm.is_configured', return_value=True), patch(
                        'server.gizmoapp_server.llm.chat', side_effect=output if isinstance(output, Exception) else None,
                        return_value=output) as model:
                    command = {'messageId': sent['messages'][-1]['id']}
                    result = self.member.post(self.base + '/turn-decision', json=command)
                    self.assertEqual(result.status_code, 200, result.json)
                    self.assertTrue(result.json['session']['paused'])
                    self.assertIsNone(result.json['session']['collaboration']['turnDecision'])
                    self.member.post(self.base + '/turn-decision', json=command)
                    model.assert_called_once()
        self.assertEqual(self.sql('SELECT count(*) AS n FROM account_reply_reservations')[0]['n'], 0)

    def test_human_exchange_unconfigured_provider_or_empty_host_wallet_stays_quiet(self):
        self.join()
        sent = self.send(self.member, recipientId=self.users[0]['id']).json['session']
        with patch('server.gizmoapp_server.llm.is_configured', return_value=False), patch('server.gizmoapp_server.llm.chat') as model:
            result = self.member.post(self.base + '/turn-decision', json={'messageId': sent['messages'][-1]['id']})
            self.assertTrue(result.json['session']['paused'])
            model.assert_not_called()
        self.sql('UPDATE account_wallets SET balance=0 WHERE user_id=?', (self.users[0]['id'],))
        sent = self.send(self.member, key='no-host-quota', recipientId=self.users[0]['id']).json['session']
        self.assertTrue(sent['paused'])
        self.assertIsNone(sent['collaboration']['turnDecision'])

    def test_human_exchange_refunds_last_held_credit_before_judging_and_rechecks_host_balance(self):
        from server.gizmoapp_server.account_usage import reserve_reply
        self.join()
        self.sql('UPDATE account_wallets SET balance=1 WHERE user_id=?', (self.users[0]['id'],))
        running = self.send(self.member).json['session']
        with self.app.app_context():
            hold = reserve_reply(self.users[1]['id'], self.id, expected_revision=running['revision'])
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id=?', (self.users[0]['id'],))[0]['balance'], 0)
        sent = self.send(self.host, key='mention-with-held-credit', recipientId=self.users[1]['id']).json['session']
        self.assertIsNotNone(sent['collaboration']['turnDecision'])
        self.assertEqual(self.sql('SELECT state FROM account_reply_reservations WHERE id=?', (hold,))[0]['state'], 'refunded')
        def exhausted_elsewhere(*args, **kwargs):
            self.sql('UPDATE account_wallets SET balance=0 WHERE user_id=?', (self.users[0]['id'],))
            return '{"decision":"reply","participantId":"a"}'
        with patch('server.gizmoapp_server.llm.is_configured', return_value=True), patch('server.gizmoapp_server.llm.chat', side_effect=exhausted_elsewhere):
            response = self.host.post(self.base + '/turn-decision', json={'messageId': sent['messages'][-1]['id']})
        self.assertEqual(response.status_code, 200, response.json)
        self.assertTrue(response.json['session']['paused'])
        self.assertIsNone(response.json['session']['collaboration']['requestedRole'])

    def test_abandoned_exchange_decision_waits_without_duplicate_provider_work(self):
        self.join()
        sent = self.send(self.member, recipientId=self.users[0]['id']).json['session']
        self.sql("UPDATE debate_turn_decisions SET state='processing',started_at=1")
        with patch('server.gizmoapp_server.llm.chat') as model:
            result = self.member.post(self.base + '/turn-decision', json={'messageId': sent['messages'][-1]['id']})
        model.assert_not_called()
        self.assertTrue(result.json['session']['paused'])
        self.assertIsNone(result.json['session']['collaboration']['turnDecision'])
        self.assertEqual(self.sql('SELECT state FROM debate_turn_decisions')[0]['state'], 'wait')

    def test_human_exchange_model_does_not_hold_database_lock_or_override_manual_pause(self):
        self.join()
        sent = self.send(self.member, recipientId=self.users[0]['id']).json['session']
        command = {'messageId': sent['messages'][-1]['id']}
        entered, release, results = threading.Event(), threading.Event(), []
        def slow_decision(*args, **kwargs):
            entered.set()
            self.assertTrue(release.wait(5))
            return '{"decision":"reply","participantId":"a"}'
        def run():
            results.append(self.member.post(self.base + '/turn-decision', json=command))
        with patch('server.gizmoapp_server.llm.is_configured', return_value=True), patch(
                'server.gizmoapp_server.llm.chat', side_effect=slow_decision) as model:
            thread = threading.Thread(target=run)
            thread.start()
            try:
                self.assertTrue(entered.wait(5))
                duplicate = self.member.post(self.base + '/turn-decision', json=command)
                self.assertEqual(duplicate.status_code, 200, duplicate.json)
                self.assertEqual(duplicate.json['session']['collaboration']['turnDecision']['state'], 'processing')
                # Another connection can write while the provider is blocked.
                paused = self.host.post(self.base + '/run', json={'paused': True})
                self.assertEqual(paused.status_code, 200, paused.json)
            finally:
                release.set()
                thread.join(5)
            model.assert_called_once()
        self.assertEqual(results[0].status_code, 200, results[0].json)
        self.assertTrue(results[0].json['session']['paused'])
        self.assertIsNone(results[0].json['session']['collaboration']['turnDecision'])
        self.assertEqual(self.sql('SELECT state FROM debate_turn_decisions')[0]['state'], 'superseded')

    def test_new_human_turn_supersedes_inflight_exchange_decision(self):
        self.join()
        old = self.send(self.member, recipientId=self.users[0]['id']).json['session']
        def newer_exchange(*args, **kwargs):
            newer = self.send(self.host, key='new-human-turn', body='Please let me answer first.', recipientId=self.users[1]['id'])
            self.assertEqual(newer.status_code, 201, newer.json)
            return '{"decision":"reply","participantId":"a"}'
        with patch('server.gizmoapp_server.llm.is_configured', return_value=True), patch(
                'server.gizmoapp_server.llm.chat', side_effect=newer_exchange):
            result = self.member.post(self.base + '/turn-decision', json={'messageId': old['messages'][-1]['id']})
        latest = result.json['session']
        self.assertTrue(latest['paused'])
        self.assertNotEqual(latest['collaboration']['turnDecision']['messageId'], old['messages'][-1]['id'])
        self.assertEqual(self.sql('SELECT state FROM debate_turn_decisions WHERE message_id=?', (old['messages'][-1]['id'],))[0]['state'], 'superseded')

    def test_only_active_requester_can_judge_and_removed_requester_cannot_restart_ai(self):
        self.join()
        sent = self.send(self.member, recipientId=self.users[0]['id']).json['session']
        command = {'messageId': sent['messages'][-1]['id']}
        with patch('server.gizmoapp_server.llm.is_configured', return_value=True), patch('server.gizmoapp_server.llm.chat') as model:
            self.assertEqual(self.host.post(self.base + '/turn-decision', json=command).status_code, 404)
            self.assertEqual(self.other.post(self.base + '/turn-decision', json=command).status_code, 404)
            self.assertEqual(self.app.test_client().post(self.base + '/turn-decision', json=command).status_code, 401)
            model.assert_not_called()
        def removed(*args, **kwargs):
            response = self.host.delete(self.base + '/members/' + self.users[1]['id'], json={})
            self.assertEqual(response.status_code, 200, response.json)
            return '{"decision":"reply","participantId":"a"}'
        with patch('server.gizmoapp_server.llm.is_configured', return_value=True), patch('server.gizmoapp_server.llm.chat', side_effect=removed):
            self.assertEqual(self.member.post(self.base + '/turn-decision', json=command).status_code, 404)
        self.assertTrue(self.host.get(self.base).json['session']['paused'])

    def test_manual_pause_still_works_when_new_messages_arrive_after_the_clickers_revision(self):
        self.join()
        earlier = self.send(self.member).json['session']
        self.assertEqual(self.send(self.host, key='newer').status_code, 201)
        paused = self.member.post(self.base + '/run', json={'paused': True, 'expectedRevision': earlier['revision']})
        self.assertEqual(paused.status_code, 200, paused.json)
        self.assertTrue(paused.json['session']['paused'])

    def test_pending_request_refunds_the_host_when_its_requester_is_removed(self):
        self.join()
        saved = self.send(self.member).json['session']
        from server.gizmoapp_server.account_usage import reserve_reply
        from server.gizmoapp_server.debate_replies import commit_reply
        from server.gizmoapp_server.debate_sessions import fetch_session
        from server.gizmoapp_server.account_api import AccountError
        with self.app.app_context():
            session = fetch_session(get_db(), self.id)
            hold = reserve_reply(self.users[1]['id'], self.id, expected_revision=saved['revision'])
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id=?', (self.users[0]['id'],))[0]['balance'], 49)
        self.host.delete(self.base + '/members/' + self.users[1]['id'], json={})
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id=?', (self.users[0]['id'],))[0]['balance'], 50)
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id=?', (self.users[1]['id'],))[0]['balance'], 50)
        _, new_token = self.invite()
        self.assertEqual(self.member.post('/api/debate/invitations/' + new_token, json={}).status_code, 200)
        with self.app.app_context():
            with self.assertRaises(AccountError):
                commit_reply(session, session['participants'][0], hold, 'Not delivered.')
            from server.gizmoapp_server.account_usage import finish_reply
            finish_reply(hold, False)
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id=?', (self.users[1]['id'],))[0]['balance'], 50)

    def test_leaving_cancels_requester_work_and_refunds_the_host(self):
        self.join()
        saved = self.send(self.member).json['session']
        from server.gizmoapp_server.account_usage import reserve_reply
        with self.app.app_context():
            hold = reserve_reply(self.users[1]['id'], self.id, expected_revision=saved['revision'])
        self.assertEqual(self.member.post(self.base + '/leave', json={}).status_code, 200)
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id=?', (self.users[0]['id'],))[0]['balance'], 50)
        self.assertEqual(self.sql('SELECT state FROM account_reply_reservations WHERE id=?', (hold,))[0]['state'], 'refunded')
        self.assertTrue(self.host.get(self.base).json['session']['paused'])

    def test_simultaneous_sends_keep_both_turns(self):
        self.join()
        errors = []
        def run(client, key):
            try:
                response = self.send(client, key)
                self.assertEqual(response.status_code, 201, response.json)
            except Exception as error:
                errors.append(error)
        threads = [threading.Thread(target=run, args=(self.host, 'host')), threading.Thread(target=run, args=(self.member, 'member'))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(self.host.get(self.base).json['session']['messages']), 2)

    def test_failed_stream_refunds_and_new_human_turn_does_not_erase_inflight_reply(self):
        self.join()
        first = self.send(self.member).json['session']
        from server.gizmoapp_server import llm
        def failed(*args, **kwargs):
            yield {'type': 'mode', 'replyMode': 'marked_text_v1'}
            yield {'type': 'metadata', 'waitingForUser': False}
            yield {'type': 'delta', 'text': 'Incomplete'}
            raise llm.CourseLLMError('Fixture failure')
        with patch('server.gizmoapp_server.debate_api.stream_role_reply', side_effect=failed):
            response = self.member.post(self.base + '/reply', json={'expectedRevision': first['revision'], 'participantId': 'a'}, headers={'Accept': 'text/event-stream'})
            self.assertIn('"type": "error"', response.text)
        self.assertEqual(len(self.host.get(self.base).json['session']['messages']), 1)
        self.assertEqual(self.sql('SELECT balance FROM account_wallets WHERE user_id=?', (self.users[1]['id'],))[0]['balance'], 50)
        def with_interrupt(*args, **kwargs):
            yield {'type': 'mode', 'replyMode': 'marked_text_v1'}
            yield {'type': 'metadata', 'waitingForUser': False}
            yield {'type': 'delta', 'text': 'Try a small pilot.'}
            # A different request can append while this request is streaming.
            sent = self.send(self.host, 'interrupt')
            self.assertEqual(sent.status_code, 201, sent.json)
        with patch('server.gizmoapp_server.debate_api.stream_role_reply', side_effect=with_interrupt):
            response = self.member.post(self.base + '/reply', json={'expectedRevision': first['revision'], 'participantId': 'a'}, headers={'Accept': 'text/event-stream'})
            self.assertIn('"type": "done"', response.text)
        saved = self.host.get(self.base).json['session']
        self.assertEqual([m['kind'] for m in saved['messages']], ['user', 'user', 'participant'])
        self.assertEqual(saved['collaboration']['controllerId'], self.users[0]['id'])

    def test_private_member_attachment_draft_is_not_visible_to_host_or_viewers(self):
        self.join()
        attachment = 'e' * 32
        self.sql("INSERT INTO debate_attachments VALUES (?,?,?,?,?,?,?,?,?,?,?)", (attachment, self.users[1]['id'], 'draft.txt', 'file', 'text/plain', 6, b'secret', None, 'secret', 'ready', 1))
        response = self.member.put(self.base, json={'draft': 'Not sent', 'draftAttachments': [{'id': attachment}]})
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual(self.host.get('/api/debate/attachments/' + attachment + '/content?session=' + self.id).status_code, 404)
        from server.gizmoapp_server.attachments import cleanup_attachments
        with self.app.app_context():
            self.assertEqual(cleanup_attachments(), 0)
        response = self.send(self.member, attachments=[{'id': attachment}])
        self.assertEqual(response.status_code, 201, response.json)
        self.assertEqual(self.host.get('/api/debate/attachments/' + attachment + '/content?session=' + self.id).status_code, 200)
        self.assertEqual(self.other.get('/api/debate/attachments/' + attachment + '/content?session=' + self.id).status_code, 404)

    def test_pending_email_retry_reuses_payload_and_link_and_unchanged_poll_is_private(self):
        self.mail.return_value = False
        invite_id, token = self.invite()
        first_payload = self.mail.call_args.args[0]['payload_json']
        self.mail.return_value = True
        self.invite()
        self.assertEqual(self.mail.call_args.args[0]['payload_json'], first_payload)
        self.assertEqual(self.host.get(self.base + '/invitations/' + invite_id).json['url'].split('/join/')[1], token)
        saved = self.host.get(self.base).json['session']
        update = self.host.get(self.base + '?afterRevision=' + str(saved['revision']))
        self.assertTrue(update.json['unchanged'])
        self.assertNotIn('draft', update.json)
        self.assertEqual(update.headers['Cache-Control'], 'private, no-store')
        self.assertEqual(self.other.get(self.base + '?afterRevision=' + str(saved['revision'])).status_code, 404)

    def test_unregistered_recipient_must_verify_then_can_accept_original_link(self):
        email = 'new-person@example.test'
        response = self.host.post(self.base + '/invitations', json={'emails': email})
        self.assertEqual(response.status_code, 200, response.json)
        invite_id = self.sql('SELECT id FROM debate_conversation_invites WHERE email=?', (email,))[0]['id']
        token = self.host.get(self.base + '/invitations/' + invite_id).json['url'].split('/join/')[1]
        guest = self.app.test_client()
        csrf = guest.get('/api/account/session').json['csrfToken']
        headers = {'X-CSRF-Token': csrf}
        with patch('server.gizmoapp_server.account_api.send_verification_email') as mail:
            response = guest.post('/api/account/verification', headers=headers, json={'purpose': 'register', 'email': email, 'name': 'New person', 'password': 'test-password-123'})
            self.assertEqual(response.status_code, 200, response.json)
            self.assertEqual(guest.post('/api/debate/invitations/' + token, json={}).status_code, 401)
            response = guest.post('/api/account/verify', headers=headers, json={'challengeId': response.json['challengeId'], 'code': mail.call_args.args[1]})
            self.assertEqual(response.status_code, 200, response.json)
            self.assertEqual(guest.post('/api/debate/invitations/' + token, json={}).status_code, 200)
            self.assertEqual(guest.get(self.base).json['session']['access'], 'member')
            self.assertEqual(guest.get('/api/account/session').json['usage']['remaining'], 50)

    def test_upgrade_from_private_folders_preserves_history_and_allowances(self):
        import sqlite3
        from server.gizmoapp_server.db import SCHEMA_MIGRATIONS, schema_version, LATEST_SCHEMA_VERSION
        path = Path(self.temp.name) / 'version16.db'
        connection = sqlite3.connect(path)
        connection.execute('CREATE TABLE schema_migrations(version INTEGER PRIMARY KEY)')
        for version in range(1, 17):
            connection.executescript(SCHEMA_MIGRATIONS[version])
            connection.execute('INSERT INTO schema_migrations VALUES (?)', (version,))
        connection.execute("INSERT INTO account_users(id,name,email,password_hash,created_at) VALUES ('person','Fixture','fixture@example.test','unused',1)")
        connection.execute("INSERT INTO account_wallets VALUES ('person','old-invite',37,13)")
        connection.execute("INSERT INTO account_reply_reservations(id,user_id,state,created_at) VALUES ('old-hold','person','pending',1)")
        connection.execute("INSERT INTO debate_folders VALUES ('folder','person','Old folder','now')")
        connection.execute("INSERT INTO debate_sessions(id,question,participants_json,messages_json,draft,created_at,updated_at,owner_id,folder_id) VALUES ('old','Keep this question','[]','[]','Keep my draft','now','now','person','folder')")
        connection.commit(); connection.close()
        upgraded = create_app({'TESTING': True, 'AUTO_MIGRATE': True, 'DB_PATH': path, 'SECRET_KEY': 'upgrade-test'}, shell_variant='text')
        with upgraded.app_context():
            db = get_db()
            self.assertEqual(schema_version(db), LATEST_SCHEMA_VERSION)
            self.assertEqual(tuple(db.execute("SELECT question,draft,folder_id FROM debate_sessions WHERE id='old'").fetchone()), ('Keep this question','Keep my draft','folder'))
            self.assertEqual(tuple(db.execute("SELECT balance,spent FROM account_wallets WHERE user_id='person'").fetchone()), (37,13))
            self.assertEqual(db.execute('SELECT count(*) FROM debate_rooms').fetchone()[0], 0)
            self.assertEqual(tuple(db.execute("SELECT user_id,requested_by,state FROM account_reply_reservations WHERE id='old-hold'").fetchone()), ('person','person','pending'))

    def test_inviting_during_a_reply_preserves_delivery_and_original_payer(self):
        from server.gizmoapp_server.account_usage import reserve_reply
        from server.gizmoapp_server.debate_replies import commit_reply
        from server.gizmoapp_server.debate_sessions import fetch_session
        self.sql('UPDATE debate_sessions SET paused=0 WHERE id=?', (self.id,))
        with self.app.app_context():
            before = fetch_session(get_db(), self.id)
            hold = reserve_reply(self.users[0]['id'], self.id)
        self.invite()
        with self.app.app_context():
            result = commit_reply(before, before['participants'][0], hold, 'The existing reply finishes normally.')
        self.assertEqual(result['remaining'], 49)
        saved = self.host.get(self.base).json['session']
        self.assertFalse(saved['paused'])
        self.assertEqual(saved['collaboration']['controllerId'], self.users[0]['id'])
        self.assertEqual(saved['messages'][-1]['body'], 'The existing reply finishes normally.')
