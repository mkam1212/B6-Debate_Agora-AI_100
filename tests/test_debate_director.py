"""Grounded plans, natural completion and unchanged transactional reply accounting."""
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from server.gizmoapp_server import create_app
from server.gizmoapp_server import debate_director as director
from server.gizmoapp_server.db import get_db
from server.gizmoapp_server.debate_sessions import fetch_session, _dump, _now
from tests.auth_helpers import authenticated_client


def snapshot():
    return {'question':'Should we wait before booking?', 'participants':[
        {'id':pid,'name':name,'avatar':name[0],'identity':'Friend','roleType':'Analyst','prompt':'Be direct and practical.'}
        for pid,name in [('a','Alex'),('b','Ben')]], 'messages':[], 'draft':'', 'pendingUserMessages':[],
        'debateStarted':True,'paused':False}


def speaking(*, speaker='a', target='opening-question:0', move='answer', point='budget', choice='wait', positions=None, mode='answer'):
    # Direct-answer fixtures isolate accounting/grounding tests. Open-ended
    # debate completion is exercised separately in test_debate_depth.
    return {'mode':mode,'positions':positions or [],'issues':[{'key':'booking','messageId':'opening-question:0',
        'quote':'wait before booking','question':'Book now or wait?','status':'open'}], 'action':'speak',
        'plan':{'speakerId':speaker,'targetMessageId':target,'move':move,'issueKey':'booking','pointKey':point,
                'choice':choice,'contribution':'Explain why waiting avoids an unfunded commitment.'},'outcome':'','summary':''}


def conclusion(mode='answer'):
    return {'mode':mode,'positions':[],'issues':[],'action':'conclude','plan':None,'outcome':'converged',
            'summary':'The friends favor waiting. Nobody has agreed to cover a missing share; availability remains unknown.'}


class DirectorValidationTests(unittest.TestCase):
    def setUp(self):
        self.saved = snapshot()
        self.saved['messages'] = [
            {'id':'m1','kind':'participant','roleId':'a','body':'I would wait. Nobody has covered the gap.'},
            {'id':'m2','kind':'participant','roleId':'b','body':'I would book now.'},
            {'id':'m3','kind':'participant','roleId':'b','body':'I would wait too.'}]
        self.positions = [
            {'speakerId':'a','messageId':'saved-message:m1','quote':'I would wait.','choice':'wait','reason':'Unfunded gap.'},
            {'speakerId':'b','messageId':'saved-message:m3','quote':'I would wait too.','choice':'wait','reason':'No fallback.'}]

    def test_same_recommendation_cannot_be_planned_as_opposition(self):
        value = speaking(target='saved-message:m3',move='challenge_choice',positions=self.positions)
        with self.assertRaisesRegex(ValueError,'same choice'):
            director.validate_decision(json.dumps(value),self.saved,{})
        value['plan']['move'] = 'challenge_reason'
        self.assertEqual(director.validate_decision(json.dumps(value),self.saved,{})['plan']['target']['speakerId'],'b')

    def test_old_withdrawn_stance_is_not_a_current_target(self):
        value = speaking(target='saved-message:m2',move='challenge_choice',choice='book',positions=self.positions)
        with self.assertRaisesRegex(ValueError,'superseded'):
            director.validate_decision(json.dumps(value),self.saved,{})

    def test_positions_require_the_speakers_own_verbatim_evidence(self):
        for field,value in [('speakerId','b'),('quote','An invented concession')]:
            with self.subTest(field=field):
                positions = [dict(self.positions[0],**{field:value})]
                with self.assertRaises(ValueError):
                    director.validate_decision(json.dumps(speaking(positions=positions)),self.saved,{})

    def test_quote_formatting_is_canonicalized_without_accepting_paraphrases(self):
        item={**self.positions[0],'quote':'I WOULD\nwait.'}
        result=director.validate_decision(json.dumps(speaking(positions=[item])),self.saved,{})
        self.assertEqual(result['state']['positions']['a']['quote'],'I would wait.')
        item['quote']='I definitely would wait.'
        with self.assertRaisesRegex(ValueError,'ungrounded'):
            director.validate_decision(json.dumps(speaking(positions=[item])),self.saved,{})

    def test_source_only_decisions_attach_real_evidence_and_cannot_rewrite_an_old_choice(self):
        item={k:v for k,v in self.positions[0].items() if k != 'quote'}
        value=speaking(positions=[item]); value['issues'][0].pop('quote')
        result=director.validate_decision(json.dumps(value),self.saved,{})
        self.assertEqual(result['state']['positions']['a']['quote'],self.saved['messages'][0]['body'])
        item['choice']='book'
        with self.assertRaisesRegex(ValueError,'requires a new statement'):
            director.validate_decision(json.dumps(value),self.saved,result['state'])

    def test_unchanged_advice_cannot_be_a_concession(self):
        with self.assertRaisesRegex(ValueError,'changes no choice'):
            director.validate_decision(json.dumps(speaking(move='concede',positions=self.positions)),self.saved,{})

    def test_reworded_semantic_plan_cannot_spend_another_reply(self):
        prior={'humanSource':'opening-question:0','contributions':[{'key':['booking','budget']}], 'positions':{}}
        with self.assertRaisesRegex(ValueError,'repeated contribution'):
            director.validate_decision(json.dumps(speaking()),self.saved,prior)
        self.saved['messages'].append({'id':'new-fact','kind':'user','body':'The missing share has now been paid.'})
        director.validate_decision(json.dumps(speaking()),self.saved,prior)

    def test_numeric_proposals_keep_their_identity_and_repeat_guard(self):
        value = speaking(point='48_hour_unmarked_window', choice='48_hour_window')
        value['issues'][0]['key'] = value['plan']['issueKey'] = '24_hour_booking'
        value['positions'] = [{**self.positions[0], 'choice': '48_hour_window'}]
        result = director.validate_decision(json.dumps(value), self.saved, {})
        self.assertEqual(result['state']['positions']['a']['choice'], '48_hour_window')
        self.assertEqual(result['plan']['pointKey'], '48_hour_unmarked_window')
        prior = {**result['state'], 'contributions': [
            {'key': ['24_hour_booking', '48_hour_unmarked_window']}]}
        with self.assertRaisesRegex(ValueError, 'repeated contribution'):
            director.validate_decision(json.dumps(value), self.saved, prior)

    def test_semantic_keys_still_reject_unsafe_or_unbounded_labels(self):
        for key in ('', '_window', '48 hour window', '../window', 'a' * 65, '<script>'):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'invalid semantic key'):
                director.validate_decision(json.dumps(speaking(point=key)), self.saved, {})

    def test_an_old_reason_can_answer_a_new_direct_challenge_once(self):
        prior={'humanSource':'opening-question:0','contributions':[
            {'key':['booking','budget'],'speakerId':'a','messageId':'m1'},
            {'key':['booking','risk'],'speakerId':'b','messageId':'m3','move':'challenge_reason','targetSpeakerId':'a'}]}
        value=speaking(target='saved-message:m3',move='defend')
        director.validate_decision(json.dumps(value),self.saved,prior)
        prior['contributions'].append({'key':['booking','budget'],'speakerId':'a','targetMessageId':'saved-message:m3'})
        with self.assertRaisesRegex(ValueError,'repeated contribution'):
            director.validate_decision(json.dumps(value),self.saved,prior)

    def test_position_schema_only_allows_new_speech_to_update_a_recorded_stance(self):
        from server.gizmoapp_server.debate_chat import _saved_discussion_turns
        payload={'participants':self.saved['participants'],'conversation':_saved_discussion_turns(self.saved),
                 'previousState':{'positions':{p['speakerId']:p for p in self.positions}},
                 'allowedModes':['debate'],'allowedActions':['speak']}
        schema=director.decision_format(payload)['json_schema']['schema']
        self.assertEqual(schema['properties']['positions']['maxItems'],0)
        self.saved['messages'].append({'id':'m4','kind':'participant','roleId':'a','body':'Now the gap is covered, I would book.'})
        payload['conversation']=_saved_discussion_turns(self.saved)
        schema=director.decision_format(payload)['json_schema']['schema']
        variants=schema['properties']['positions']['items']['anyOf']
        self.assertEqual(len(variants),1)
        self.assertEqual(variants[0]['properties']['speakerId']['enum'],['a'])
        self.assertEqual(variants[0]['properties']['messageId']['enum'],['saved-message:m4'])

    def test_no_consensus_with_open_issues_or_without_any_discussion(self):
        value=conclusion(); value['issues']=speaking()['issues']
        self.assertEqual(director.validate_decision(json.dumps(value),self.saved,{})['outcome'],'stalled')
        with self.assertRaises(ValueError): director.validate_decision(json.dumps(conclusion()),snapshot(),{})

    def test_one_speaker_and_unanswered_new_input_cannot_end_the_exchange(self):
        self.saved['messages'] = self.saved['messages'][:1]
        with self.assertRaisesRegex(ValueError,'actual exchange'):
            director.validate_decision(json.dumps(conclusion('debate')),self.saved,{})
        self.saved['messages'].append({'id':'m4','kind':'participant','roleId':'b','body':'The refund deadline is too early.'})
        self.saved['messages'].append({'id':'m5','kind':'user','body':'All four are confirmed now.'})
        with self.assertRaisesRegex(ValueError,'new user input'):
            director.validate_decision(json.dumps(conclusion()),self.saved,{})

    def test_challenged_person_gets_an_answer_before_an_exhausted_discussion_verdict(self):
        self.saved['messages'].append({'id':'challenge','kind':'participant','roleId':'a','body':'But who pays if one person cannot come?'})
        prior={'humanSource':'opening-question:0','contributions':[{'key':['booking','liability'],
            'speakerId':'a','messageId':'challenge','move':'challenge_reason','targetSpeakerId':'b'}]}
        with self.assertRaisesRegex(ValueError,'chance to answer'):
            director.validate_decision(json.dumps(conclusion()),self.saved,prior)
        self.saved['messages'].append({'id':'answer','kind':'participant','roleId':'b','body':'Nobody agreed to cover it. I would wait.'})
        director.validate_decision(json.dumps(conclusion()),self.saved,prior)


class DirectorHttpTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.app=create_app({'TESTING':True,'AUTO_MIGRATE':True,'DEBATE_DIRECTOR_ENABLED':True,
            'DB_PATH':Path(self.temp.name)/'test.db','SECRET_KEY':'director-tests-only','WEB_SEARCH_ENABLED':False,
            'ACCOUNT_STARTER_REPLIES':2},shell_variant='text')
        self.client=authenticated_client(self.app)
        self.uid=self.client.get('/api/account/session').json['user']['id']
        prior=snapshot()
        prior['messages']=[{'id':'prior-b','kind':'participant','roleId':'b','letter':'B','body':'The refund deadline is too early to help.'}]
        self.saved=self.client.post('/api/debate/sessions',json=prior).json['session']
        self.base='/api/debate/sessions/'+self.saved['id']

    def account(self): return self.client.get('/api/account/session').json['usage']
    def latest(self): return self.client.get(self.base).json['session']
    def answer(self, text='Waiting keeps us within budget.'):
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(speaking())), patch(
            'server.gizmoapp_server.llm.stream_chat',return_value=iter([text])) as stream:
            response=self.client.post(self.base+'/reply',json={},headers={'Accept':'text/event-stream'})
            events=[json.loads(l[6:]) for l in response.text.splitlines() if l.startswith('data: ')]
        self.assertEqual(events[-1]['type'],'done',events)
        self.assertEqual(stream.call_count,1)
        return events,stream.call_args.args[0]

    def settle(self):
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(conclusion())), patch(
            'server.gizmoapp_server.llm.stream_chat') as stream:
            response=self.client.post(self.base+'/reply',json={},headers={'Accept':'text/event-stream'})
        self.assertEqual(stream.call_count,0)
        return response

    def test_directed_reply_is_streamed_and_charged_once_with_attributed_history(self):
        events,messages=self.answer()
        self.assertEqual(self.account()['remaining'],1)
        self.assertEqual(self.account()['used'],1)
        self.assertIn('turnPlan',messages[0]['content'])
        history=json.loads(messages[1]['content'])
        self.assertEqual(history['speakerType'],'user')
        self.assertEqual(self.latest()['messages'][-1]['id'],events[-1]['message']['id'])

    def test_natural_completion_refunds_last_hold_caches_summary_and_survives_reload(self):
        self.assertFalse(self.client.get("/api/account/first-survey").json["eligible"])
        self.answer()
        self.assertFalse(self.client.get("/api/account/first-survey").json["eligible"])
        response=self.settle()
        self.assertTrue(self.client.get("/api/account/first-survey").json["eligible"])
        event=json.loads(response.text.split('data: ')[1])
        self.assertEqual(event['type'],'settled')
        self.assertEqual(event['discussion']['state'],'converged')
        saved=self.latest()
        self.assertFalse(saved['paused'])
        self.assertFalse(saved['summary']['isStale'])
        self.assertEqual(len(saved['messages']),2)
        self.assertEqual(self.account()['remaining'],1)
        with patch('server.gizmoapp_server.llm.chat') as model:
            again=self.client.post(self.base+'/reply',json={})
        self.assertEqual(again.json['type'],'settled'); model.assert_not_called()
        self.assertEqual(self.account()['used'],1)

    def test_new_human_message_reopens_without_resume_and_preserves_memory(self):
        self.answer(); self.settle(); saved=self.latest()
        payload={**saved,'expectedRevision':saved['revision']}
        payload['messages']=[*saved['messages'],{'id':'new-input','kind':'user','body':'Someone has covered the gap.'}]
        result=self.client.put(self.base,json=payload)
        self.assertEqual(result.status_code,200,result.json)
        self.assertEqual(result.json['session']['discussion']['state'],'active')
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(speaking(point='funding',choice='book'))) as model, patch(
            'server.gizmoapp_server.llm.stream_chat',return_value=iter(['Then booking is affordable.'])):
            reply=self.client.post(self.base+'/reply',json={},headers={'Accept':'text/event-stream'})
            self.assertIn('"type": "done"',reply.text)
        context=json.loads(model.call_args.args[0][1]['content'])
        self.assertTrue(context['previousState']['contributions'])
        self.assertEqual(context['conversation'][-1]['speakerType'],'user')

    def test_queued_user_input_clears_quiet_before_the_client_flushes_it(self):
        self.answer(); self.settle(); saved=self.latest()
        payload={**saved,'expectedRevision':saved['revision'],'pendingUserMessages':[
            {'id':'queued-fact','body':'All four have paid.','participantId':None}]}
        result=self.client.put(self.base,json=payload)
        self.assertEqual(result.status_code,200,result.json)
        self.assertEqual(result.json['session']['discussion']['state'],'active')
        with patch('server.gizmoapp_server.llm.chat') as model:
            pending=self.client.post(self.base+'/reply',json={})
        self.assertEqual(pending.status_code,409,pending.json); model.assert_not_called()
        self.assertEqual(self.account()['remaining'],1)

    def test_invalid_plans_never_fall_back_to_an_unchosen_speaker_or_charge(self):
        with patch('server.gizmoapp_server.llm.chat',return_value='not a plan') as model, patch(
            'server.gizmoapp_server.llm.stream_chat') as stream:
            response=self.client.post(self.base+'/reply',json={})
        self.assertEqual(response.status_code,503)
        self.assertEqual(model.call_count,2); stream.assert_not_called()
        self.assertEqual(self.account()['remaining'],2)

    def test_exhausted_plans_close_with_summary_instead_of_a_paid_repeat(self):
        self.answer()
        with patch('server.gizmoapp_server.llm.chat',side_effect=[json.dumps(speaking()),json.dumps(speaking()),json.dumps(conclusion())]) as model, patch(
            'server.gizmoapp_server.llm.stream_chat') as writer:
            response=self.client.post(self.base+'/reply',json={})
        self.assertEqual(response.json['type'],'settled',response.json)
        self.assertEqual(model.call_count,3); writer.assert_not_called()
        self.assertEqual(model.call_args.kwargs['response_format']['json_schema']['schema']['properties']['action']['enum'],['conclude'])
        self.assertEqual(self.account()['remaining'],1)
        self.assertEqual(len(self.latest()['messages']),2)

    def test_a_requested_artifact_is_not_copied_as_the_discussion_recap(self):
        self.answer(text=conclusion()['summary'])
        recap='What changed: Alex favors waiting. The refund deadline is still too early, and no missing share is covered.'
        with patch('server.gizmoapp_server.llm.chat',side_effect=[json.dumps(conclusion()),recap]) as model, patch('server.gizmoapp_server.llm.stream_chat') as writer:
            response=self.client.post(self.base+'/reply',json={})
        self.assertEqual(response.json['summary']['summary'],recap,response.json)
        self.assertEqual(model.call_count,2); writer.assert_not_called()
        self.assertEqual(self.account()['remaining'],1)

    def test_late_decision_cannot_override_new_human_input(self):
        self.answer()
        def newer(*args,**kwargs):
            with self.app.app_context():
                db=get_db(); saved=fetch_session(db,self.saved['id'])
                saved['messages'].append({'kind':'user','id':'newer','body':'Wait, the question changed.'})
                db.execute('UPDATE debate_sessions SET messages_json=?,revision=revision+1 WHERE id=?',(_dump(saved['messages']),saved['id'])); db.commit()
            return json.dumps(conclusion())
        with patch('server.gizmoapp_server.llm.chat',side_effect=newer):
            result=self.client.post(self.base+'/reply',json={})
        self.assertEqual(result.status_code,409)
        self.assertEqual(self.latest()['discussion']['state'],'active')
        self.assertEqual(self.account()['remaining'],1)

    def test_queued_input_during_planning_supersedes_the_old_decision(self):
        self.answer()
        def newer(*args,**kwargs):
            with self.app.app_context():
                db=get_db(); db.execute('UPDATE debate_sessions SET pending_user_messages_json=?,revision=revision+1 WHERE id=?',
                    (_dump([{'id':'queued-during-plan','body':'All four have paid.','participantId':None}]),self.saved['id']));db.commit()
            return json.dumps(conclusion())
        with patch('server.gizmoapp_server.llm.chat',side_effect=newer):
            result=self.client.post(self.base+'/reply',json={})
        self.assertEqual(result.status_code,409,result.json)
        self.assertEqual(self.latest()['discussion']['state'],'active')
        self.assertEqual(self.account()['remaining'],1)

    def test_pause_resume_generation_supersedes_a_late_decision(self):
        self.answer()
        def changed(*args,**kwargs):
            with self.app.app_context():
                db=get_db(); director.invalidate(db,self.saved['id']); director.invalidate(db,self.saved['id']); db.commit()
            return json.dumps(conclusion())
        with patch('server.gizmoapp_server.llm.chat',side_effect=changed):
            result=self.client.post(self.base+'/reply',json={})
        self.assertEqual(result.status_code,409)
        self.assertEqual(self.account()['remaining'],1)

    def test_explicit_continue_clears_quiet_without_spending_a_reply(self):
        self.answer(); self.settle(); saved=self.latest()
        result=self.client.post(self.base+'/run',json={'paused':False,'expectedRevision':saved['revision']})
        self.assertEqual(result.status_code,200,result.json)
        self.assertEqual(result.json['session']['discussion']['state'],'active')
        self.assertEqual(self.account()['remaining'],1)

    def test_member_with_zero_credits_charges_only_host_and_conclusion_refunds_host(self):
        member=authenticated_client(self.app)
        mid=member.get('/api/account/session').json['user']['id']
        with self.app.app_context():
            from server.gizmoapp_server.collaboration import enable_room
            db=get_db(); enable_room(db,fetch_session(db,self.saved['id']))
            db.execute("INSERT INTO debate_members(session_id,user_id,state,joined_at) VALUES (?,?,'active',?)",(self.saved['id'],mid,_now()))
            db.execute('UPDATE debate_rooms SET controller_id=?,lease_until=? WHERE session_id=?',(mid,int(time.time())+180,self.saved['id']))
            db.execute('UPDATE account_wallets SET balance=0 WHERE user_id=?',(mid,)); db.commit()
        rev=member.get(self.base).json['session']['revision']
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(speaking())), patch(
            'server.gizmoapp_server.llm.stream_chat',return_value=iter(['Wait until all shares are covered.'])):
            result=member.post(self.base+'/reply',json={'expectedRevision':rev},headers={'Accept':'text/event-stream'})
            self.assertIn('"type": "done"',result.text)
        rev=member.get(self.base).json['session']['revision']
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(conclusion())):
            result=member.post(self.base+'/reply',json={'expectedRevision':rev})
        self.assertEqual(result.json['type'],'settled')
        self.assertEqual(self.account()['remaining'],1)
        self.assertEqual(member.get('/api/account/session').json['usage']['remaining'],0)


class DirectorSafetyTests(unittest.TestCase):
    setUp = DirectorHttpTests.setUp
    account = DirectorHttpTests.account
    latest = DirectorHttpTests.latest
    answer = DirectorHttpTests.answer
    settle = DirectorHttpTests.settle

    def test_new_human_input_during_a_spoken_question_does_not_quiet_the_changed_room(self):
        with self.app.app_context():
            from server.gizmoapp_server.collaboration import enable_room
            db=get_db(); enable_room(db,fetch_session(db,self.saved['id']))
            db.execute('UPDATE debate_rooms SET controller_id=?,lease_until=? WHERE session_id=?',(self.uid,int(time.time())+180,self.saved['id'])); db.commit()
        value=speaking(); value.update(action='ask',outcome='needs_input')
        def writer(*args,**kwargs):
            yield 'Can all four pay?'
            sent=self.client.post(self.base+'/messages',json={'id':'answered-while-streaming','body':'Yes, all four have paid.'})
            self.assertEqual(sent.status_code,201,sent.json)
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(value)),patch('server.gizmoapp_server.llm.stream_chat',side_effect=writer):
            response=self.client.post(self.base+'/reply',json={'expectedRevision':self.latest()['revision']},headers={'Accept':'text/event-stream'})
            self.assertIn('"type": "done"',response.text)
        self.assertEqual(self.latest()['discussion']['state'],'active')
        self.assertEqual(self.account()['remaining'],1)
    def test_provider_failure_does_not_consume_the_planned_point(self):
        from server.gizmoapp_server.llm import CourseLLMError
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(speaking())), patch(
            'server.gizmoapp_server.llm.stream_chat',side_effect=CourseLLMError('fixture failure')):
            response=self.client.post(self.base+'/reply',json={},headers={'Accept':'text/event-stream'})
            self.assertIn('"type": "error"',response.text)
        self.assertEqual(self.account()['remaining'],2)
        with self.app.app_context():
            state=json.loads(get_db().execute('SELECT state_json FROM debate_director_state WHERE session_id=?',(self.saved['id'],)).fetchone()[0])
            self.assertEqual(state['contributions'],[])
        self.answer()

    def test_question_waits_until_new_user_input_without_becoming_manual_pause(self):
        value=speaking(); value.update(action='ask',outcome='needs_input')
        value['plan']['contribution']='Ask whether all four can pay their shares.'
        with patch('server.gizmoapp_server.llm.chat',return_value=json.dumps(value)), patch(
            'server.gizmoapp_server.llm.stream_chat',return_value=iter(['Can all four pay their shares?'])):
            response=self.client.post(self.base+'/reply',json={},headers={'Accept':'text/event-stream'})
            self.assertIn('"type": "done"',response.text)
        self.assertEqual(self.latest()['discussion']['state'],'needs_input')
        self.assertFalse(self.latest()['paused'])
        self.assertEqual(self.account()['remaining'],1)
        with patch('server.gizmoapp_server.llm.chat') as model:
            self.assertEqual(self.client.post(self.base+'/reply',json={}).json['type'],'settled')
            model.assert_not_called()

    def test_removed_requester_cannot_publish_a_pending_director_decision(self):
        member=authenticated_client(self.app); mid=member.get('/api/account/session').json['user']['id']
        with self.app.app_context():
            from server.gizmoapp_server.collaboration import enable_room
            db=get_db(); enable_room(db,fetch_session(db,self.saved['id']))
            db.execute("INSERT INTO debate_members(session_id,user_id,state,joined_at) VALUES (?,?,'active',?)",(self.saved['id'],mid,_now()))
            db.execute('UPDATE debate_rooms SET controller_id=?,lease_until=? WHERE session_id=?',(mid,int(time.time())+180,self.saved['id'])); db.commit()
        def removed(*args,**kwargs):
            self.assertEqual(self.client.delete(self.base+'/members/'+mid,json={}).status_code,200)
            return json.dumps(speaking())
        with patch('server.gizmoapp_server.llm.chat',side_effect=removed) as model, patch('server.gizmoapp_server.llm.stream_chat') as writer:
            result=member.post(self.base+'/reply',json={'expectedRevision':member.get(self.base).json['session']['revision']})
        self.assertEqual(result.status_code,409); writer.assert_not_called()
        model.assert_called_once()
        self.assertEqual(self.account()['remaining'],2)
        self.assertEqual(len(self.latest()['messages']),1)

    def test_readonly_view_exposes_summary_but_never_director_ledger(self):
        self.answer(); self.settle()
        share=self.client.post(self.base+'/sharing',json={})
        self.assertEqual(share.status_code,200,share.json)
        from urllib.parse import urlsplit,parse_qs
        token=share.json['token']
        reader=self.app.test_client(); result=reader.get(self.base+'?share='+token)
        self.assertEqual(result.status_code,200,result.json)
        self.assertEqual(result.json['session']['discussion']['state'],'converged')
        self.assertIn('summary',result.json['session'])
        self.assertNotIn('state_json',json.dumps(result.json))
        self.assertEqual(reader.post(self.base+'/reply',json={}).status_code,401)

class DirectorDefaultTests(unittest.TestCase):
    def test_production_enables_director_and_migrates_state_schema(self):
        with tempfile.TemporaryDirectory() as t:
            app=create_app({'AUTO_MIGRATE':True,'DB_PATH':Path(t)/'prod-fixture.db','RESEND_API_KEY':''})
            self.assertFalse(app.testing)
            with app.app_context():
                self.assertTrue(director.enabled())
                self.assertTrue(app.config['DEBATE_SEMANTIC_REVIEW_ENABLED'])
                columns=[r[1] for r in get_db().execute('PRAGMA table_info(account_reply_reservations)')]
                self.assertIn('director_generation',columns)

if __name__ == '__main__': unittest.main()
