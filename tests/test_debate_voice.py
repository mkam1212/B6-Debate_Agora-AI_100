"""Speaking profiles survive generation, editing, persistence and the selected actor."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from server.gizmoapp_server import create_app, debate_roles, llm
from server.gizmoapp_server.debate_voice import normalize_voice
from tests.auth_helpers import authenticated_client
from tests.test_debate_director import speaking
from server.gizmoapp_server import debate_director as director


def profiles():
    return [
        {'name':name,'identity':identity,'prompt':prompt,'roleType':kind,'avatarSeed':i,
         'voice':{'description':description,'examples':examples}}
        for i,(name,identity,prompt,kind,description,examples) in enumerate([
            ('Alex','Group organizer','Cares about commitments, but can tolerate a smaller turnout.','Builder',
             'Dry little comparisons and short questions.','Who is picking up that bill?|That is an expensive maybe.'.split('|')),
            ('Ben','Budget-conscious friend','Cares about affordability, but can tolerate a less convenient plan.','Skeptic',
             'Plain, serious questions; no jokes.','Can everyone afford it?|Then wait until they answer.'.split('|')),
            ('Mia','Frequent traveler','Cares about keeping options open, but can accept a cost for certainty.','Analyst',
             'Quick, curious follow-ups with casual contractions.','Hang on, what changed?|Would that actually help?'.split('|'))])]


class VoiceValidationTests(unittest.TestCase):
    def test_next_turn_joins_the_exchange_and_new_human_input_can_be_answered(self):
        opening={'sourceId':'opening-question:0','speakerType':'user'}
        peer={'sourceId':'saved-message:one','speakerType':'simulated_adviser','speakerId':'a'}
        human={'sourceId':'saved-message:human','speakerType':'user'}
        payload={'participants':[{'id':'a'}],'allowedActions':['speak'],'allowedModes':['debate'],'conversation':[opening,peer]}
        def targets():
            schema=director.decision_format(payload)['json_schema']['schema']
            return schema['properties']['plan']['anyOf'][0]['properties']['targetMessageId']['enum']
        self.assertEqual(targets(),['saved-message:one'])
        payload['conversation'].append(human)
        self.assertIn('saved-message:human',targets())
        payload['conversation'].pop(); payload['requestedSpeakerId']='a'
        self.assertIn('opening-question:0',targets())

    def test_generated_voice_is_required_distinct_and_bounded(self):
        rows=profiles()
        self.assertEqual(debate_roles._validated_roles(json.dumps({'roles':rows}),require_voice=True),rows)
        for voice in (None,{}, {'description':'x','examples':['one']},
                      {'description':'x'*181,'examples':['one','two']},
                      {'description':'x','examples':['same','SAME']},
                      {'description':'x','examples':['a'*121,'two']}):
            with self.subTest(voice=voice):
                value=profiles(); value[0]['voice']=voice
                with self.assertRaises(ValueError):
                    debate_roles._validated_roles(json.dumps({'roles':value}),require_voice=True)
        rows[1]['voice']=rows[0]['voice']
        with self.assertRaisesRegex(ValueError,'distinct voices'):
            debate_roles._validated_roles(json.dumps({'roles':rows}),require_voice=True)

    def test_old_profiles_stay_valid_and_user_voice_can_have_no_examples(self):
        rows=profiles()
        for r in rows: r.pop('voice')
        self.assertEqual(debate_roles._validated_roles(json.dumps({'roles':rows})),rows)
        self.assertEqual(normalize_voice({'description':'  Direct.  ','examples':[]}),
                         {'description':'Direct.','examples':[]})
        with self.assertRaises(ValueError): normalize_voice({'description':'Direct.','examples':[]},generated=True)


class VoiceHttpTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.app=create_app({'TESTING':True,'AUTO_MIGRATE':True,'DEBATE_DIRECTOR_ENABLED':True,
            'DB_PATH':Path(temp.name)/'voice.db','SECRET_KEY':'voice-fixture','WEB_SEARCH_ENABLED':False,
            'RESEND_API_KEY':'','ACCOUNT_STARTER_REPLIES':4,'DEBATE_ROLE_MODEL':'role-fixture',
            'DEBATE_SPEAKER_MODEL':'speech-fixture'},shell_variant='text')
        self.client=authenticated_client(self.app)

    def generate(self):
        with patch.object(llm,'is_configured',return_value=True),patch.object(llm,'chat',return_value=json.dumps({'roles':profiles()})) as model:
            response=self.client.post('/api/debate/roles/generate',json={'question':'Should we wait before booking?'})
        self.assertEqual(response.status_code,200,response.json)
        self.assertEqual(model.call_args.kwargs['model'],'role-fixture')
        item=model.call_args.kwargs['response_format']['json_schema']['schema']['properties']['roles']['items']
        self.assertIn('voice',item['required'])
        return response.json['roles']

    def create(self,roles):
        saved=self.client.post('/api/debate/sessions',json={'question':'Should we wait before booking?',
            'participants':[{**r,'avatar':r['name'][0]} for r in roles], 'messages':[], 'draft':'',
            'pendingUserMessages':[],'debateStarted':True,'paused':False})
        self.assertEqual(saved.status_code,201,saved.json)
        return '/api/debate/sessions/'+saved.json['session']['id']

    def test_generate_save_reload_and_actual_actor_request_use_only_the_selected_voice(self):
        roles=self.generate(); base=self.create(roles)
        restored=self.client.get(base).json['session']
        self.assertEqual([r['voice'] for r in restored['participants']],[r['voice'] for r in roles])
        plan=speaking(speaker=roles[0]['id'])
        with patch.object(llm,'chat',return_value=json.dumps(plan)),patch.object(llm,'stream_chat',return_value=iter(['Who covers ','the gap?'])) as writer:
            reply=self.client.post(base+'/reply',json={},headers={'Accept':'text/event-stream'})
            events=[json.loads(line[6:]) for line in reply.text.splitlines() if line.startswith('data: ')]
        self.assertEqual(events[-1]['type'],'done',events)
        self.assertEqual(events[-1]['message']['roleId'],roles[0]['id'])
        self.assertEqual(writer.call_args.kwargs['model'],'speech-fixture')
        system=writer.call_args.args[0][0]['content']
        self.assertIn(roles[0]['voice']['description'],system)
        self.assertIn(roles[0]['voice']['examples'][0],system)
        self.assertNotIn(roles[1]['voice']['description'],system)
        self.assertNotIn('"issueKey"',system)
        self.assertNotIn('"pointKey"',system)
        self.assertNotIn('"choice"',system)
        self.assertEqual(self.client.get(base).json['session']['messages'][-1]['body'],'Who covers the gap?')
        self.assertEqual(self.client.get('/api/account/usage').json['usage']['used'],1)

    def test_editing_or_removing_voice_survives_reload_but_another_account_cannot_edit_it(self):
        base=self.create(self.generate()); saved=self.client.get(base).json['session']
        changed={'description':'Serious, short and direct.','examples':[]}
        saved['participants'][0]['voice']=changed
        response=self.client.put(base,json={**saved,'expectedRevision':saved['revision']})
        self.assertEqual(response.status_code,200,response.json)
        self.assertEqual(self.client.get(base).json['session']['participants'][0]['voice'],changed)
        outsider=authenticated_client(self.app)
        self.assertEqual(outsider.put(base,json={**saved,'expectedRevision':saved['revision']}).status_code,404)
        saved=self.client.get(base).json['session']; saved['participants'][0].pop('voice')
        self.assertEqual(self.client.put(base,json={**saved,'expectedRevision':saved['revision']}).status_code,200)
        self.assertNotIn('voice',self.client.get(base).json['session']['participants'][0])

    def test_single_generation_receives_existing_voices_and_requires_one_new_voice(self):
        old=profiles()[1]; generated={**profiles()[0],'roleType':'Builder'}
        with patch.object(llm,'is_configured',return_value=True),patch.object(llm,'chat',return_value=json.dumps({'roles':[generated]})) as model:
            response=self.client.post('/api/debate/roles/generate-one',json={'question':'Should we wait before booking?',
                'roleType':'Builder','existingParticipants':[old]})
        self.assertEqual(response.status_code,200,response.json)
        self.assertEqual(response.json['role']['voice'],generated['voice'])
        self.assertIn(old['voice']['description'],model.call_args.args[0][1]['content'])
        schema=model.call_args.kwargs['response_format']['json_schema']['schema']['properties']['roles']
        self.assertEqual(schema['maxItems'],1)
        self.assertEqual(schema['items']['properties']['roleType']['enum'],['Builder'])

    def test_invalid_snapshot_voice_is_rejected_before_any_provider_request(self):
        roles=self.generate(); base=self.create(roles); saved=self.client.get(base).json['session']
        saved['participants'][0]['voice']['unexpected']='anything'
        with patch.object(llm,'chat') as model:
            response=self.client.put(base,json={**saved,'expectedRevision':saved['revision']})
        self.assertEqual(response.status_code,400,response.json)
        model.assert_not_called()
