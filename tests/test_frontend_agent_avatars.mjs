import test from 'node:test';
import assert from 'node:assert/strict';
import { AGENT_AVATARS, agentAvatarId, agentAvatarSvg, assignAgentAvatars, isAgentAvatar } from '../server/gizmoapp_server/static/app/text/agent-avatars.js';
import { avatar, agentAvatarPicker } from '../server/gizmoapp_server/static/app/text/ui.js';
import { AGENT_TEMPLATES, createAgentTemplateDraft } from '../server/gizmoapp_server/static/app/text/agent-templates.js';

test('only known local artwork can be rendered, including corrupted stored choices', () => {
  assert.equal(new Set(AGENT_AVATARS.map(a => a.id)).size, 12);
  for (const value of [null, {}, '<img src=x onerror=alert(1)>', 'https://example.com/face.svg']) {
    assert.equal(isAgentAvatar(value), false);
    assert.equal(agentAvatarSvg(value), agentAvatarSvg('spark'));
    const rendered = avatar({name:'<script>', roleType:'Analyst', avatarId:value, avatarColor:'red;display:none'});
    assert.ok(!rendered.includes('<script>') && !rendered.includes('<img') && !rendered.includes('display:none'));
    assert.match(rendered, /<svg/);
  }
});

test('a saved face and color survive renaming, voice changes and reorder; humans retain initials', () => {
  const role = {id:'one',name:'Maya',roleType:'Analyst',avatarId:'curious',avatarColor:'#8b5cf6'};
  assert.equal(avatar(role,0), avatar({...role,name:'New name',voice:{description:'Very serious.'}},7));
  for (const human of [{name:'Maya'}, {...role,isHuman:true}, {...role,kind:'person'}]) {
    assert.doesNotMatch(avatar(human), /agent-avatar|<svg/);
    assert.match(avatar(human), />M<\/span>/);
  }
});

test('legacy faces use voice or a stable seed, while newly generated groups avoid duplicates', () => {
  assert.equal(agentAvatarId({voice:{description:'Dry wit and quick replies.'}}), 'wry');
  const old = {id:'legacy',avatarSeed:93};
  assert.equal(agentAvatarId(old), agentAvatarId({...old,name:'Renamed'}));
  const generated = assignAgentAvatars(Array.from({length:16},(_,id)=>({id,avatarId:'wry'})));
  assert.equal(new Set(generated.slice(0,12).map(r=>r.avatarId)).size,12);
  assert.ok(generated.every(r=>isAgentAvatar(r.avatarId)));
  assert.equal(assignAgentAvatars([{avatarId:'wry'}],['wry'])[0].avatarId,'bold');
  assert.equal(agentAvatarId({avatarId:'wry',voice:{description:'Warm and gentle.'}}),'wry');
});

test('the editor offers labeled radio choices and a single selected face without duplicating role bindings', () => {
  const picker=agentAvatarPicker({id:'role-one',avatarId:'calm',avatarColor:'#2563eb'});
  assert.equal((picker.match(/name="avatarId"/g)||[]).length,12);
  assert.match(picker,/value="calm" aria-label="Calm" checked/);
  assert.equal((picker.match(/data-role-avatar="role-one"/g)||[]).length,1);
  assert.doesNotMatch(agentAvatarPicker({avatarId:'calm'},0,{disabled:true}),/<details|<input/);
});

test('manual avatar changes survive a delayed role-generation result', async () => {
  let finish;
  const fields={name:'',identity:'',prompt:'',avatarId:'spark'};
  const draft=createAgentTemplateDraft({generate:()=>new Promise(r=>{finish=r;}), readFields:()=>({...fields}),applyFields:v=>Object.assign(fields,v),existingNames:()=>[],changed:()=>{}});
  const pending=draft.select(AGENT_TEMPLATES[0]);
  fields.avatarId='playful'; draft.edit('avatarId');
  finish({name:'Maya',identity:'A planner',prompt:'Check practical costs.',roleType:'Analyst',avatarId:'scholar'});
  await pending;
  assert.equal(fields.avatarId,'playful');
  assert.equal(fields.name,'Maya');
});
