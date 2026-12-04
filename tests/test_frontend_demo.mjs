import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import { readFileSync } from 'node:fs';
import { createDemoConversation, DEMO_ID, isDemoRoute } from '../server/gizmoapp_server/static/app/text/demo-conversation.js';
import { renderDemoSidebar, renderDemoIntro, renderDemoText, renderDemoSearch, renderDemoAgentDetails } from '../server/gizmoapp_server/static/app/text/demo-view.js';
import { collectSources, trustedCitations } from '../server/gizmoapp_server/static/app/text/sources.js';
import { isAgentAvatar } from '../server/gizmoapp_server/static/app/text/agent-avatars.js';

test('the public fixture is isolated on every open, with valid roles, mentions and references', () => {
  const first = createDemoConversation(), second = createDemoConversation();
  first.roles[0].name = 'Changed'; first.messages[0].body = 'Private draft'; first.authors['demo-casey'].name = 'Changed';
  assert.notEqual(second.roles[0].name, 'Changed');
  assert.notEqual(second.messages[0].body, 'Private draft');
  assert.equal(second.authors['demo-casey'].name, 'Casey');
  assert.equal(new Set(second.roles.map(role => role.avatarId)).size, 3);
  assert.ok(second.roles.every(role => isAgentAvatar(role.avatarId)));
  assert.equal(new Set(second.messages.map(message => message.id)).size, second.messages.length);
  for (const message of second.messages) {
    if (message.kind === 'participant') assert.ok(second.roles.some(role => role.id === message.roleId));
    for (const [, name] of message.body.matchAll(/@(\w+)\.ai/g)) assert.ok(second.roles.some(role => role.name === name));
    for (const [, n] of message.body.matchAll(/\[(\d+)\]/g)) assert.ok(trustedCitations(message.citations)[Number(n) - 1]);
  }
  assert.equal(collectSources(second.messages, second.roles).length, 2);
  assert.match(second.summaryText, /No fix or follow-up test has been reported/);
});

test('demo source and mention rendering escapes content and labels searches as scripted', () => {
  const demo = createDemoConversation();
  const html = renderDemoText({ body: '<img src=x onerror=alert(1)> @June.ai @Unknown.ai' }, demo.roles);
  assert.ok(!html.includes('<img'));
  assert.match(html, /<button[^>]+data-role-id="demo-june"[^>]*>@June.ai<\/button>/);
  assert.ok(!html.includes('>@Unknown.ai</button>'));
  const search = renderDemoSearch(demo.messages.find(message => message.demoSearch));
  assert.match(search, /Scripted search · real reference page/);
  assert.match(search, /rel="noopener noreferrer"/);
  assert.ok(!search.includes('Searching the web'));
  assert.match(renderDemoIntro(), /Fictional group · Prewritten replies/);
});

test('each demo role opens its own read-only card without mutating the fixture or entering editing', () => {
  const state=createDemoConversation(), before=structuredClone(state);
  const opened=[];
  const workspaceSource=readFileSync(new URL('../server/gizmoapp_server/static/app/text/workspace.js',import.meta.url),'utf8');
  const scope={getState:()=>state,renderDemoAgentDetails,open:(...args)=>opened.push(args),dialog:{querySelector:()=>({focus(){}})}};
  vm.createContext(scope);
  vm.runInContext(workspaceSource.slice(workspaceSource.indexOf('  function showAgentDetails('),workspaceSource.indexOf('  function showAgentEditor(')),scope);
  for(const role of state.roles){
    scope.showAgentDetails(role.id);
    const [title,html,style]=opened.at(-1);
    assert.equal(title,'Agent details');
    assert.match(style,/polished-dialog agent-dialog/);
    assert.ok(html.includes(role.identity)&&html.includes(role.prompt)&&html.includes(role.voice.description));
    assert.ok([...html.matchAll(/<(?:input|textarea)\b[^>]*>/g)].every(([tag])=>tag.includes('readonly')));
    assert.doesNotMatch(html,/data-workspace-form="agent"|type="submit"|delete-agent|agent-avatar-picker/);
  }
  assert.deepEqual(state,before);
  scope.showAgentDetails('unknown');
  assert.equal(opened.length,3);
  state.demo=false;scope.showAgentDetails(state.roles[0].id);
  assert.equal(opened.length,3);
  const unsafe=renderDemoAgentDetails({...before.roles[0],identity:'<img src=x>',prompt:'</textarea><script>bad()</script>'},0);
  assert.doesNotMatch(unsafe,/<img|<script/);
});

test('entry stays under the mount path and only the known demo route is recognized', () => {
  assert.match(renderDemoSidebar('/agora/app', true), /href="\/agora\/app\/debate\?demo=class-project"/);
  assert.match(renderDemoSidebar('/agora/app', true), /aria-current="page"/);
  assert.ok(!renderDemoSidebar('/app', false).includes('aria-current'));
  for (const path of ['?demo=', '?demo=unknown', '?session=private', '?share=token']) assert.equal(isDemoRoute(new URL('https://app.test/app/debate' + path)), false);
  assert.equal(isDemoRoute(new URL('https://app.test/app/debate?demo=class-project')), true);
});

const source = readFileSync(new URL('../server/gizmoapp_server/static/app/text/debate.js', import.meta.url), 'utf8');
function functionSource(name, next) {
  const start = source.indexOf(`function ${name}(`);
  const end = source.indexOf(`\n${next}`, start);
  assert.ok(start > 0 && end > start);
  return (source.slice(start - 6, start) === 'async ' ? 'async ' : '') + source.slice(start, end);
}
function runtime() {
  const state = { restoreSequence: 0, roleEditVersion: 0, unsavedMessageIds: new Set(['old']), saveTimer: 42 };
  let cancelled = 0, cleared = 0, rendered = 0;
  const scope = { state, DEMO_ID, createDemoConversation, URL, APP_PATH: '/agora/app',
    cancelActiveWork: () => cancelled++, resetSummaryForSession: id => { state.summarySessionId = id; },
    window: { clearTimeout: () => cleared++ }, workspace: { syncRoute() {} }, render: () => rendered++,
  };
  vm.createContext(scope);
  for (const [name, next] of [['openDemoRoute', 'function handlePageHide'], ['saveSessionNow', 'function updatePendingSaveLabels'], ['requestSummary', 'function isMessageListNearBottom'], ['rememberComposeDraft', 'function apiBase']]) {
    vm.runInContext(functionSource(name, next), scope);
  }
  return { scope, state, counts: () => ({ cancelled, cleared, rendered }) };
}

test('opening a demo needs no account or API; saves, drafts and summaries stay local', async () => {
  const { scope, state, counts } = runtime();
  const url = new URL('https://app.test/agora/app?demo=class-project&session=private&share=secret&join=invitation');
  let committed;
  assert.equal(scope.openDemoRoute(url, { commit: () => { committed = url.href; return true; } }), true);
  assert.equal(committed, 'https://app.test/agora/app/debate?demo=class-project');
  assert.equal(state.readOnly, true); assert.equal(state.access, 'demo'); assert.equal(state.paused, true);
  assert.equal(state.unsavedMessageIds.size, 0);
  assert.equal(state.summarySessionId, DEMO_ID);
  // No fetch, storage, account or provider functions exist in this runtime: any call fails.
  assert.equal(await scope.saveSessionNow(), true);
  scope.rememberComposeDraft();
  assert.equal(await scope.requestSummary(true), true);
  assert.equal(state.summaryOpen, true);
  assert.deepEqual(counts(), { cancelled: 1, cleared: 1, rendered: 2 });
});

test('a stale or rejected demo navigation leaves the current conversation untouched', () => {
  const { scope, state, counts } = runtime();
  state.sessionId = 'private';
  assert.equal(scope.openDemoRoute(new URL('https://app.test/agora/app?demo=class-project'), { isCurrent: () => false }), false);
  assert.equal(scope.openDemoRoute(new URL('https://app.test/agora/app?demo=class-project'), { commit: () => false }), false);
  assert.equal(state.sessionId, 'private');
  assert.deepEqual(counts(), { cancelled: 0, cleared: 0, rendered: 0 });
});
