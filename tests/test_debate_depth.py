"""Multi-turn reasoning checkpoints and the unchanged school-facing reply API."""
import json
from unittest.mock import patch
import unittest

from server.gizmoapp_server import debate_depth, debate_director as director
from server.gizmoapp_server.db import get_db
from tests.test_debate_director import snapshot, speaking, conclusion
from tests import test_debate_director as fixtures


def examined_exchange():
    saved = snapshot()
    saved['participants'].append({**saved['participants'][0], 'id': 'c', 'name': 'Casey'})
    sequence = [
        ('a', 'answer', 'user', 'opening-question:0', 'budget', 'I would wait. We cannot cover the missing share.'),
        ('b', 'challenge_reason', 'a', 'saved-message:m1', 'rising_price', 'What if waiting makes the price jump?'),
        ('a', 'defend', 'b', 'saved-message:m2', 'budget', 'A price jump is possible. A bill we cannot pay is certain.'),
        ('b', 'build', 'a', 'saved-message:m3', 'rising_price', 'So waiting is cheaper only if we set a limit on the delay.'),
        ('c', 'challenge_reason', 'a', 'saved-message:m3', 'availability', 'Could we hold a refundable booking instead of losing the room?'),
        ('a', 'answer', 'c', 'saved-message:m5', 'refund_timing', 'Only if the refund deadline gives everyone time to pay. We have not checked it.'),
        ('c', 'build', 'a', 'saved-message:m6', 'availability', 'Then a refundable label alone does not solve it. The deadline is the deciding bit.'),
        ('b', 'build', 'c', 'saved-message:m7', 'comparison', 'Waiting is safer on what we know. A usable refund window would change that.'),
    ]
    ledger = []
    for number, (speaker, move, target_speaker, target, point, words) in enumerate(sequence, 1):
        mid = 'm' + str(number)
        saved['messages'].append({'id': mid, 'kind': 'participant', 'roleId': speaker, 'body': words})
        ledger.append({'key': ['booking', point], 'messageId': mid, 'speakerId': speaker,
                       'move': move, 'targetSpeakerId': target_speaker, 'targetMessageId': target})
    return saved, {'mode': 'debate', 'humanSource': 'opening-question:0', 'contributions': ledger}


class DepthValidationTests(unittest.TestCase):
    def test_three_or_four_opinions_cannot_end_an_open_question(self):
        saved, state = examined_exchange()
        for count in (3, 4):
            with self.subTest(count=count):
                partial = {**saved, 'messages': saved['messages'][:count]}
                with self.assertRaisesRegex(ValueError, 'actual exchange'):
                    director.validate_decision(json.dumps(conclusion('debate')), partial, state)

    def test_only_saved_challenge_answer_assessment_cycles_count(self):
        saved, state = examined_exchange()
        partial = {**saved, 'messages': saved['messages'][:6]}
        depth = debate_depth.readiness(partial, state['contributions'], 'debate')
        self.assertFalse(depth['ready'])
        self.assertEqual(depth['testedReasons'], 1)
        self.assertEqual(depth['pendingAssessments'], [{'speakerId': 'c', 'answerMessageId': 'm6'}])
        depth = debate_depth.readiness(saved, state['contributions'], 'debate')
        self.assertTrue(depth['ready'])
        self.assertEqual(depth['testedReasons'], 2)
        self.assertEqual(director.validate_decision(json.dumps(conclusion('debate')), saved, state)['action'], 'conclude')

    def test_twelve_parallel_opinions_do_not_satisfy_examination(self):
        saved, state = examined_exchange()
        saved['messages'] += [{**saved['messages'][0], 'id': 'extra' + str(i)} for i in range(4)]
        state['contributions'] = [{**c, 'move': 'answer'} for c in state['contributions']]
        self.assertFalse(debate_depth.readiness(saved, state['contributions'], 'debate')['ready'])
        with self.assertRaisesRegex(ValueError, 'actual exchange'):
            director.validate_decision(json.dumps(conclusion('debate')), saved, state)

    def test_reply_on_another_subject_does_not_answer_a_challenge(self):
        saved, state = examined_exchange()
        state['contributions'][2]['targetMessageId'] = 'saved-message:m1'
        self.assertIn({'speakerId': 'a', 'challengeMessageId': 'm2'},
                      director.unanswered_challenges(saved, state['contributions']))
        with self.assertRaisesRegex(ValueError, 'chance to answer'):
            director.validate_decision(json.dumps(conclusion('debate')), saved, state)

    def test_evaluating_a_new_answer_can_reuse_ones_reason_once(self):
        saved, state = examined_exchange()
        saved['messages'] = saved['messages'][:3]
        state['contributions'] = state['contributions'][:3]
        plan = speaking(mode='debate', speaker='b', target='saved-message:m3', move='build', point='rising_price')
        director.validate_decision(json.dumps(plan), saved, state)
        state['contributions'].append({'key': ['booking', 'rising_price'], 'speakerId': 'b',
            'messageId': 'm4', 'move': 'build', 'targetMessageId': 'saved-message:m3'})
        saved['messages'].append({'id': 'm4', 'kind': 'participant', 'roleId': 'b', 'body': 'A short deadline matters.'})
        with self.assertRaisesRegex(ValueError, 'repeated contribution'):
            director.validate_decision(json.dumps(plan), saved, state)

    def test_cannot_bypass_depth_by_switching_to_direct_answer_mid_debate(self):
        saved, state = examined_exchange()
        saved['messages'] = saved['messages'][:3]
        with self.assertRaisesRegex(ValueError, 'mode cannot change'):
            director.validate_decision(json.dumps(conclusion('answer')), saved, state)

    def test_new_user_task_resets_mode_and_does_not_require_another_long_debate(self):
        saved, state = examined_exchange()
        saved['messages'] += [{'id': 'stop', 'kind': 'user', 'body': 'We will wait. Give me the summary now.'}]
        with self.assertRaisesRegex(ValueError, 'new user input'):
            director.validate_decision(json.dumps(conclusion('answer')), saved, state)
        result = director.validate_decision(json.dumps(speaking(target='saved-message:stop')), saved, state)
        self.assertEqual(result['state']['contributions'], [])
        saved['messages'].append({'id': 'summary', 'kind': 'participant', 'roleId': 'a', 'body': 'Wait until the gap is funded.'})
        director.validate_decision(json.dumps(conclusion('answer')), saved, result['state'])

    def test_new_debate_cannot_reuse_old_examination_as_its_own(self):
        saved, state = examined_exchange()
        saved['messages'] += [{'id': 'change', 'kind': 'user', 'body': 'What if the missing share is paid?'}]
        saved['messages'].append({'id': 'fresh', 'kind': 'participant', 'roleId': 'a', 'body': 'Then I would book.'})
        with self.assertRaisesRegex(ValueError, 'actual exchange'):
            director.validate_decision(json.dumps(conclusion('debate')), saved, state)

    def test_followup_needs_its_own_exchange_but_not_a_full_opening_again(self):
        saved, state = examined_exchange()
        saved['messages'] = [
            {'id': 'old', 'kind': 'participant', 'roleId': 'a', 'body': 'An earlier discussion.'},
            {'id': 'new', 'kind': 'user', 'body': 'Could the price go up while we wait?'},
            *saved['messages'][:4]]
        state['humanSource'] = 'saved-message:new'
        depth = debate_depth.readiness(saved, state['contributions'], 'debate')
        self.assertEqual(depth['requiredTestedReasons'], 1)
        self.assertTrue(depth['ready'])
        director.validate_decision(json.dumps(conclusion('debate')), saved, state)

    def test_blocking_missing_information_can_be_asked_before_depth_checkpoints(self):
        value = speaking(mode='debate')
        value.update(action='ask', outcome='needs_input')
        self.assertEqual(director.validate_decision(json.dumps(value), snapshot(), {})['action'], 'ask')

    def test_different_priorities_still_allow_an_honest_unresolved_outcome(self):
        saved, state = examined_exchange()
        value = conclusion('debate')
        value['issues'] = speaking()['issues']
        result = director.validate_decision(json.dumps(value), saved, state)
        self.assertEqual(result['outcome'], 'stalled')


class DepthHttpTests(unittest.TestCase):
    setUp = fixtures.DirectorHttpTests.setUp
    latest = fixtures.DirectorHttpTests.latest
    account = fixtures.DirectorHttpTests.account

    def test_premature_conclusion_is_replanned_before_any_speech_or_charge(self):
        with patch('server.gizmoapp_server.llm.chat', side_effect=[json.dumps(conclusion('debate')),
                json.dumps(speaking(mode='debate'))]) as planner, patch(
                'server.gizmoapp_server.llm.stream_chat', return_value=iter(['Who covers the missing share?'])) as writer:
            response = self.client.post(self.base + '/reply', json={}, headers={'Accept': 'text/event-stream'})
            response.get_data()
        self.assertIn('"type": "done"', response.text)
        self.assertNotIn('"type": "settled"', response.text)
        self.assertEqual(self.account()['used'], 1)
        self.assertEqual(planner.call_count, 2)
        writer.assert_called_once()
        schema = planner.call_args.kwargs['response_format']['json_schema']['schema']
        self.assertNotIn('conclude', schema['properties']['action']['enum'])
        self.assertEqual(self.latest()['discussion']['state'], 'active')

    def test_repeated_early_plans_recover_to_a_new_test_not_a_forced_summary(self):
        first = speaking(mode='debate')
        with patch('server.gizmoapp_server.llm.chat', return_value=json.dumps(first)), patch(
                'server.gizmoapp_server.llm.stream_chat', return_value=iter(['We still cannot cover the gap.'])):
            first_reply = self.client.post(self.base + '/reply', json={}, headers={'Accept': 'text/event-stream'})
            self.assertIn('"type": "done"', first_reply.text)
        mid = self.latest()['messages'][-1]['id']
        next_plan = speaking(mode='debate', speaker='b', target='saved-message:' + mid,
                             move='challenge_reason', point='rising_price')
        with patch('server.gizmoapp_server.llm.chat', side_effect=[json.dumps(first), json.dumps(first),
                json.dumps(next_plan)]) as planner, patch('server.gizmoapp_server.llm.stream_chat',
                return_value=iter(['But what if waiting makes the room more expensive?'])):
            response = self.client.post(self.base + '/reply', json={}, headers={'Accept': 'text/event-stream'})
            self.assertIn('"type": "done"', response.text)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.latest()['discussion']['state'], 'active')
        self.assertEqual(planner.call_count, 3)
        self.assertNotIn('conclude', planner.call_args.kwargs['response_format']['json_schema']['schema']['properties']['action']['enum'])
        self.assertEqual(self.account()['used'], 2)

    def test_school_contract_streams_eight_replies_then_settles_without_extra_credit(self):
        saved, state = examined_exchange()
        fresh = {**saved, 'messages': []}
        session = self.client.post('/api/debate/sessions', json=fresh).json['session']
        base = '/api/debate/sessions/' + session['id']
        with self.app.app_context():
            db = get_db()
            db.execute('UPDATE account_wallets SET balance=20 WHERE user_id=?', (self.uid,))
            db.commit()
        source_ids = {'opening-question:0': 'opening-question:0'}
        for message, contribution in zip(saved['messages'], state['contributions']):
            plan = speaking(mode='debate', speaker=contribution['speakerId'], move=contribution['move'],
                            point=contribution['key'][1], target=source_ids[contribution['targetMessageId']])
            with patch('server.gizmoapp_server.llm.chat', return_value=json.dumps(plan)), patch(
                    'server.gizmoapp_server.llm.stream_chat', return_value=iter([message['body']])):
                response = self.client.post(base + '/reply', json={}, headers={'Accept': 'text/event-stream'})
                response.get_data()
            events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
            self.assertEqual(events[-1]['type'], 'done', events)
            source_ids['saved-message:' + message['id']] = 'saved-message:' + events[-1]['message']['id']
        with patch('server.gizmoapp_server.llm.chat', return_value=json.dumps(conclusion('debate'))), patch(
                'server.gizmoapp_server.llm.stream_chat') as writer:
            response = self.client.post(base + '/reply', json={}, headers={'Accept': 'text/event-stream'})
        event = json.loads(response.text.split('data: ')[1])
        self.assertEqual(event['type'], 'settled')
        self.assertEqual(event['discussion']['state'], 'converged')
        writer.assert_not_called()
        self.assertEqual(self.account()['used'], 8)
        reloaded = self.client.get(base).json['session']
        self.assertEqual(len(reloaded['messages']), 8)
        self.assertFalse(reloaded['summary']['isStale'])
        self.assertNotIn('contributions', reloaded)

    def test_failed_early_repeat_recovery_refunds_without_creating_a_false_ending(self):
        plan = speaking(mode='debate')
        with patch('server.gizmoapp_server.llm.chat', return_value=json.dumps(plan)), patch(
                'server.gizmoapp_server.llm.stream_chat', return_value=iter(['Waiting avoids a bill we cannot pay.'])):
            response = self.client.post(self.base + '/reply', json={}, headers={'Accept': 'text/event-stream'})
            self.assertIn('"type": "done"', response.text)
        with patch('server.gizmoapp_server.llm.chat', side_effect=[json.dumps(plan), json.dumps(plan),
                json.dumps(conclusion('debate'))]), patch('server.gizmoapp_server.llm.stream_chat') as writer:
            response = self.client.post(self.base + '/reply', json={})
        self.assertEqual(response.status_code, 503)
        writer.assert_not_called()
        self.assertEqual(self.account()['remaining'], 1)
        self.assertEqual(self.latest()['discussion']['state'], 'active')


if __name__ == '__main__':
    unittest.main()
