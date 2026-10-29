import json
import unittest
from unittest.mock import patch

from server.gizmoapp_server.agent_avatars import AGENT_AVATARS
from server.gizmoapp_server.debate_roles import _validated_roles, RoleValidationError
from tests import test_collaboration as collaboration_fixture
from tests.test_debate import generated_roles_response


class AgentAvatarTests(unittest.TestCase):
    def setUp(self):
        self.fixture = collaboration_fixture.CollaborationTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)

    def test_existing_role_call_selects_local_art_without_extra_provider_calls(self):
        payload = json.loads(generated_roles_response())
        for role, avatar in zip(payload['roles'], ('wry', 'gentle', 'scholar')):
            role['avatarId'] = avatar
        with patch('server.gizmoapp_server.debate_roles.llm.is_configured', return_value=True), \
             patch('server.gizmoapp_server.debate_roles.llm.chat', return_value=json.dumps(payload)) as model:
            response = self.fixture.host.post('/api/debate/roles/generate', json={'question':'Should our workshop be free?'})
        self.assertEqual(response.status_code, 200, response.json)
        self.assertEqual([r['avatarId'] for r in response.json['roles']], ['wry','gentle','scholar'])
        model.assert_called_once()
        fields = model.call_args.kwargs['response_format']['json_schema']['schema']['properties']['roles']['items']
        self.assertIn('avatarId', fields['required'])
        self.assertEqual(set(fields['properties']['avatarId']['enum']), set(AGENT_AVATARS))

    def test_changes_persist_for_owner_member_and_readonly_viewer(self):
        f = self.fixture
        payload = {**f.snapshot, 'expectedRevision':1}
        payload['participants'][0].update(avatarId='wry', avatarColor='#8b5cf6')
        saved = f.host.put(f.base, json=payload)
        self.assertEqual(saved.status_code,200,saved.json)
        f.join()
        token = f.host.post(f.base+'/sharing',json={}).json['token']
        payload.update(expectedRevision=f.host.get(f.base).json['session']['revision'])
        payload['participants'][0].update(avatarId='playful', name='Renamed')
        self.assertEqual(f.host.put(f.base,json=payload).status_code,200)
        for client, suffix in [(f.host,''),(f.member,''),(f.app.test_client(),'?share='+token)]:
            result = client.get(f.base+suffix).json['session']['participants'][0]
            self.assertEqual(result['avatarId'],'playful')
            self.assertEqual(result['avatarColor'],'#8b5cf6')
            self.assertEqual(result['prompt'], 'Test the idea.')
        payload['participants'][0]['avatarId'] = 'calm'
        self.assertEqual(f.member.put(f.base,json=payload).status_code,403)
        self.assertEqual(f.host.get(f.base).json['session']['participants'][0]['avatarId'],'playful')
        self.assertEqual(f.app.test_client().put(f.base+'?share='+token,json=payload).status_code,401)

    def test_artwork_ids_reject_markup_urls_and_invalid_types(self):
        for invalid in ('<svg onload="bad">', 'https://example.com/image.png', '', [], None):
            with self.subTest(value=invalid):
                payload = json.loads(generated_roles_response())
                payload['roles'][0]['avatarId'] = invalid
                with self.assertRaises(RoleValidationError):
                    _validated_roles(json.dumps(payload))
                f = self.fixture
                f.snapshot['participants'][0]['avatarId'] = invalid
                self.assertEqual(f.host.post('/api/debate/sessions',json=f.snapshot).status_code,400)
        self.assertEqual(len(_validated_roles(generated_roles_response())),3)


if __name__ == '__main__':
    unittest.main()
