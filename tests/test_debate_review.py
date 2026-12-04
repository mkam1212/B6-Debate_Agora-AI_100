"""Semantic completion, evidence boundaries and unchanged transactional receipts."""
import json
import unittest
from unittest.mock import patch

from server.gizmoapp_server import debate_review, debate_director as director, debate_speech, agent_tools
from server.gizmoapp_server.debate_chat import _saved_discussion_turns
from server.gizmoapp_server.debate_sessions import fetch_session, _dump
from server.gizmoapp_server.db import get_db
from tests import test_debate_director as fixtures


def checked_objections():
    return [{'sourceId':'saved-message:m2','status':'withdrawn','reason':'Its author corrected the prize requirement.',
             'evidence':[{'sourceId':'saved-message:m4','quote':'One overall prize would work.'}]},
            {'sourceId':'saved-message:m3','status':'answered','reason':'The suggested overall prize was accepted.',
             'evidence':[{'sourceId':'saved-message:m4','quote':'One overall prize would work.'}]}]


def review_conclusion(source='saved-message:m4', quote='One overall prize would work.', text='They can keep one overall prize.'):
    return {'action':'conclude','reason':'The specific objection was corrected; another answer would repeat it.',
            'examination':{'test':{'sourceId':'saved-message:m2','quote':'Separate categories need separate prizes.'},
                           'response':{'sourceId':'saved-message:m3','quote':'Why not keep one overall prize across categories?'}},
            'checks':checked_objections(),'focus':None,'outcome':'converged','findings':[
                {'text':text,'kind':'record','evidence':[{'sourceId':source,'quote':quote}]}]}


def review_continue(target='saved-message:m4'):
    return {'action':'continue','reason':'The rules changed after entry; whether that is fair remains unexamined.',
            'examination':None,
            'checks':checked_objections(),
            'focus':{'speakerId':'a','targetMessageId':target,
                     'contribution':'Test whether changing the comparison after entry is fair to either entrant.'},
            'outcome':'','findings':[]}


def corrected_history():
    saved = fixtures.snapshot()
    saved['messages'] = [
        {'id':'m1','kind':'participant','roleId':'a','body':'The rules allowed any digital tools.'},
        {'id':'m2','kind':'participant','roleId':'b','body':'Separate categories need separate prizes.'},
        {'id':'m3','kind':'participant','roleId':'a','body':'Why not keep one overall prize across categories?'},
        {'id':'m4','kind':'participant','roleId':'b','body':'One overall prize would work.'}]
    for message in saved['messages']:
        message['letter'] = message['roleId'].upper()
    return saved


class ReviewValidationTests(unittest.TestCase):
    def setUp(self):
        self.saved = corrected_history()
        self.conversation = _saved_discussion_turns(self.saved)

    def check(self, data):
        return debate_review.validate(json.dumps(data), self.conversation, self.saved['participants'],
                                      objections=self.conversation[2:4])

    def test_public_summary_is_built_only_from_validated_findings(self):
        result = self.check(review_conclusion())
        self.assertEqual(result['summary'], 'They can keep one overall prize.')
        self.assertNotIn('saved-message:', result['summary'])

    def test_invented_and_misattributed_quotes_cannot_support_a_summary(self):
        for source, quote in [('saved-message:missing','One overall prize would work.'),
                              ('saved-message:m1','One overall prize would work.'),
                              ('saved-message:m4','Multiple prizes are required.')]:
            with self.subTest(source=source,quote=quote), self.assertRaisesRegex(ValueError,'actual quotation'):
                self.check(review_conclusion(source,quote))

    def test_internal_message_ids_are_rejected_in_public_finding_text(self):
        with self.assertRaisesRegex(ValueError,'internal identifiers'):
            self.check(review_conclusion(text='The claim was withdrawn (saved-message:m4).'))

    def test_comparative_verdict_needs_evidence_for_both_sides(self):
        value=review_conclusion(); value['findings'][0]['kind']='judgment'
        with self.assertRaisesRegex(ValueError,'both sides'):
            self.check(value)
        value['findings'][0]['evidence'].append({'sourceId':'saved-message:m3',
                                                'quote':'Why not keep one overall prize across categories?'})
        self.check(value)

    def test_review_focus_must_reference_an_actual_speaker_and_message(self):
        for field in ('speakerId','targetMessageId'):
            value=review_continue(); value['focus'][field]='invented'
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.check(value)

    def test_an_open_material_question_cannot_be_hidden_in_a_final_summary(self):
        value=review_conclusion(); value['checks'][1]['status']='open'
        with self.assertRaisesRegex(ValueError,'still needs a response'):
            self.check(value)
        result=debate_review.validate(json.dumps(value),self.conversation,self.saved['participants'],
                                      objections=self.conversation[2:4],summary_only=True)
        self.assertIn('summary',result)

    def test_question_cannot_be_its_own_answer_and_other_speaker_cannot_withdraw_it(self):
        value=review_conclusion()
        value['checks'][0]['evidence']=[{'sourceId':'saved-message:m2','quote':'Separate categories need separate prizes.'}]
        with self.assertRaisesRegex(ValueError,'later evidence'):
            self.check(value)
        value['checks'][0]['evidence']=[{'sourceId':'saved-message:m3','quote':'Why not keep one overall prize across categories?'}]
        with self.assertRaisesRegex(ValueError,'withdrawal needs its author'):
            self.check(value)

    def test_browsing_and_plain_delivery_share_the_same_length_guidance(self):
        adapted=agent_tools._response_messages([{'role':'system','content':debate_speech.SYSTEM}],[])
        self.assertIn(debate_speech.LENGTH_GUIDE, adapted[0]['content'])
        self.assertIn(debate_speech.LENGTH_GUIDE, adapted[1]['content'])
        self.assertNotIn('10-25', adapted[1]['content'])

    def test_initial_conclusion_needs_an_attributed_test_and_later_peer_response(self):
        value=review_conclusion();value['examination']=None
        with self.assertRaisesRegex(ValueError,'actual test and response'):
            debate_review.validate(json.dumps(value),self.conversation,self.saved['participants'],
                                   objections=self.conversation[2:4],requires_examination=True)
        value=review_conclusion()
        value['examination']['response']=value['examination']['test']
        with self.assertRaisesRegex(ValueError,'later response'):
            self.check(value)


class ReviewedHttpTests(unittest.TestCase):
    def setUp(self):
        fixtures.DirectorHttpTests.setUp(self)
        self.app.config['DEBATE_SEMANTIC_REVIEW_ENABLED']=True
        created=self.client.post('/api/debate/sessions',json=corrected_history())
        self.saved=created.json['session']; self.base='/api/debate/sessions/'+self.saved['id']
        # The old routing ledger incorrectly calls m2 an unanswered challenge.
        with self.app.app_context():
            db=get_db(); saved=fetch_session(db,self.saved['id'])
            state={'mode':'debate','humanSource':'opening-question:0','positions':{},'issues':[],
                'contributions':[{'key':['prizes','separate_prizes'],'speakerId':'b','messageId':'m2',
                                  'move':'challenge_reason','targetSpeakerId':'a','targetMessageId':'saved-message:m1'}]}
            db.execute('INSERT OR REPLACE INTO debate_director_state '
                       '(session_id,basis_hash,context_hash,message_count,generation,status,state_json) VALUES (?,?,?,?,?,?,?)',
                       (saved['id'],director.basis(saved),director.fingerprint(saved),4,0,'active',_dump(state)))
            db.commit()

    account=fixtures.DirectorHttpTests.account
    latest=fixtures.DirectorHttpTests.latest

    def test_withdrawn_objection_closes_without_a_required_exact_reply_or_extra_charge(self):
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(review_conclusion())) as model, patch(
                'server.gizmoapp_server.llm.stream_chat') as writer:
            response=self.client.post(self.base+'/reply',json={},headers={'Accept':'text/event-stream'})
            events=[json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]
        self.assertEqual(events[-1]['type'],'settled',events)
        self.assertEqual(events[-1]['discussion']['state'],'converged')
        self.assertEqual(events[-1]['summary']['summary'],'They can keep one overall prize.')
        model.assert_called_once(); writer.assert_not_called()
        self.assertEqual(self.account()['remaining'],2)
        self.assertEqual(len(self.latest()['messages']),4)

    def test_answered_followup_can_finish_without_another_speaker_or_paid_repeat(self):
        with self.app.app_context():
            db=get_db(); saved=fetch_session(db,self.saved['id'])
            saved['messages'] += [
                {'id':'update','kind':'user','body':'Would scoring effort help if neither entrant has reliable hour records?'},
                {'id':'reply','kind':'participant','roleId':'a','letter':'A',
                 'body':'No. Without reliable records, that would reward a guess about effort.'}]
            db.execute('UPDATE debate_sessions SET messages_json=? WHERE id=?',(_dump(saved['messages']),saved['id']))
            state={'mode':'debate','humanSource':'saved-message:update','positions':{},'issues':[],
                   'contributions':[{'key':['effort','unverified'],'speakerId':'a','messageId':'reply',
                       'move':'answer','targetSpeakerId':'user','targetMessageId':'saved-message:update'}]}
            db.execute('UPDATE debate_director_state SET context_hash=?,message_count=?,state_json=? WHERE session_id=?',
                       (director.fingerprint(saved),6,_dump(state),saved['id']));db.commit()
        review=review_conclusion('saved-message:reply','Without reliable records, that would reward a guess about effort.',
                                'Scoring undocumented hours would reward guesswork, not establish fairness.')
        review['checks']=[]
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(review)) as model, patch(
                'server.gizmoapp_server.llm.stream_chat') as writer:
            response=self.client.post(self.base+'/reply',json={},headers={'Accept':'text/event-stream'})
            self.assertIn('"type": "settled"',response.text)
        model.assert_called_once();writer.assert_not_called()
        self.assertEqual(self.account()['remaining'],2)
        self.assertEqual(len(self.latest()['messages']),6)
        payload=json.loads(model.call_args.args[0][1]['content'])
        self.assertEqual(payload['participants'][0]['priorities'],'Be direct and practical.')

    def test_unexamined_reason_is_followed_instead_of_treating_agreement_as_completion(self):
        plan=fixtures.speaking(mode='debate',target='saved-message:m4',move='challenge_reason',point='rules')
        with patch('server.gizmoapp_server.llm.chat',side_effect=[json.dumps(review_continue()),json.dumps(plan)]), patch(
                'server.gizmoapp_server.llm.stream_chat',return_value=iter(['Would changing the comparison now be fair to either entrant?'])) as writer:
            response=self.client.post(self.base+'/reply',json={},headers={'Accept':'text/event-stream'})
            self.assertIn('"type": "done"',response.text)
        self.assertEqual(self.account()['used'],1)
        self.assertIn(review_continue()['focus']['contribution'],writer.call_args.args[0][0]['content'])
        self.assertEqual(self.latest()['discussion']['state'],'active')

    def test_bad_evidence_repair_is_bounded_and_refunds_the_pending_hold(self):
        invalid=review_conclusion(quote='An invented agreement')
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(invalid)) as model, patch(
                'server.gizmoapp_server.llm.stream_chat') as writer:
            response=self.client.post(self.base+'/reply',json={})
        self.assertEqual(response.status_code,503)
        self.assertEqual(model.call_count,2); writer.assert_not_called()
        self.assertEqual(self.account()['remaining'],2)
        self.assertEqual(self.latest()['discussion']['state'],'active')

    def test_length_repair_cannot_change_a_continue_decision_into_an_early_conclusion(self):
        long_review=review_continue();long_review['focus']['contribution']='x'*361
        plan=fixtures.speaking(mode='debate',target='saved-message:m4',move='challenge_reason',point='rules')
        with patch('server.gizmoapp_server.llm.chat',side_effect=[json.dumps(long_review),
                json.dumps(review_continue()),json.dumps(plan)]) as model, patch(
                'server.gizmoapp_server.llm.stream_chat',return_value=iter(['Would changing the rules now be fair?'])):
            response=self.client.post(self.base+'/reply',json={},headers={'Accept':'text/event-stream'})
            self.assertIn('"type": "done"',response.text)
        repaired_schema=model.call_args_list[1].kwargs['response_format']['json_schema']['schema']
        self.assertEqual(repaired_schema['properties']['action']['enum'],['continue'])
        self.assertEqual(self.account()['used'],1)

    def test_review_cannot_publish_over_a_new_human_message(self):
        def updated(*args,**kwargs):
            with self.app.app_context():
                db=get_db(); saved=fetch_session(db,self.saved['id'])
                saved['messages'].append({'id':'newer','kind':'user','body':'There are now two prizes.'})
                db.execute('UPDATE debate_sessions SET messages_json=?,revision=revision+1 WHERE id=?',
                           (_dump(saved['messages']),saved['id']));db.commit()
            return json.dumps(review_conclusion())
        with patch('server.gizmoapp_server.llm.chat',side_effect=updated):
            response=self.client.post(self.base+'/reply',json={})
        self.assertEqual(response.status_code,409,response.json)
        self.assertEqual(self.account()['remaining'],2)
        self.assertEqual(self.latest()['discussion']['state'],'active')

    def test_manual_summary_uses_the_same_evidence_bound_path_without_ending_the_chat(self):
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(review_conclusion())) as model:
            response=self.client.post(self.base+'/summary',json={})
        self.assertEqual(response.status_code,200,response.json)
        self.assertEqual(response.json['summary'],'They can keep one overall prize.')
        schema=model.call_args.kwargs['response_format']['json_schema']['schema']
        self.assertEqual(schema['properties']['action']['enum'],['conclude'])
        self.assertEqual(self.latest()['discussion']['state'],'active')
        self.assertEqual(self.account()['remaining'],2)

    def test_an_explicitly_requested_speaker_is_not_replaced_with_a_summary(self):
        plan=fixtures.speaking(mode='debate',target='saved-message:m4')
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(plan)) as model, patch(
                'server.gizmoapp_server.llm.stream_chat',return_value=iter(['The prize can stay the same.'])):
            response=self.client.post(self.base+'/reply',json={'participantId':'a'},headers={'Accept':'text/event-stream'})
            self.assertIn('"type": "done"',response.text)
        model.assert_called_once()
        self.assertEqual(self.account()['used'],1)


if __name__ == '__main__': unittest.main()
