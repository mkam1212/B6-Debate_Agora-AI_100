import { esc, icon, avatar, agentName } from './ui.js?v=startup-111';
import { renderCitedText, trustedCitations } from './sources.js?v=startup-111';
import { DEMO_QUERY, DEMO_TITLE } from './demo-conversation.js?v=perspectives-112';

export function renderDemoSidebar(appPath, selected) {
  return `<div class="recent-item filed-session sidebar-demo${selected ? ' is-current' : ''}"><a class="filed-session-link" data-workspace="session" href="${esc(appPath)}/debate?demo=${DEMO_QUERY}" ${selected ? 'aria-current="page"' : ''} title="${esc(DEMO_TITLE)}"><span>${esc(DEMO_TITLE)}</span></a></div>`;
}

export function renderDemoIntro() {
  return `<li class="demo-intro"><div class="demo-caption"><span class="demo-badge">Demo</span><span>Fictional group · Prewritten replies</span></div><p>A Friday deadline. An AI-built app. Three very different takes.</p><nav class="demo-shortcuts" aria-label="Explore the demo"><button data-action="demo-jump" data-demo-target="demo-05">${icon('at')}Mentions</button><button data-action="demo-jump" data-demo-target="demo-06">${icon('globe')}Web search</button><button data-action="summary">${icon('document')}Summary</button></nav></li>`;
}

export function renderDemoAgentDetails(role, index) {
  return `<form data-workspace-form="agent-details">
    <div class="agent-editor-identity">${avatar(role, index)}<div><strong>${esc(agentName(role))}</strong><span>${esc(role.identity)}</span></div></div>
    <label class="field">Name<input value="${esc(role.name)}" readonly></label>
    <label class="field">Perspective<input value="${esc(role.identity)}" title="${esc(role.identity)}" readonly></label>
    <label class="field">Personality<textarea rows="4" readonly>${esc(role.prompt)}</textarea></label>
    <label class="field agent-voice-field">Voice<textarea rows="2" readonly>${esc(role.voice?.description || '')}</textarea></label>
    <div class="dialog-actions"><button type="button" class="button button-primary" data-workspace="close">Done</button></div>
  </form>`;
}

export function renderDemoText(message, roles) {
  // Match only known display names; escape first and never accept markup from the fixture.
  const names = new Map(roles.map(role => [`${role.name}.ai`, role]));
  return renderCitedText(message.body, message.citations).replace(/@([A-Za-z]+\.ai)\b/g,
    (match, name) => names.has(name) ? `<button type="button" class="demo-mention" data-action="view-agent" data-role-id="${esc(names.get(name).id)}" aria-label="View ${esc(name)}">${match}</button>` : match);
}

export function renderDemoSearch(message) {
  if (!message.demoSearch) return '';
  const citations = trustedCitations(message.citations);
  return `<details class="demo-search"><summary>${icon('globe')}<span>Web search</span><small>Demo · ${citations.length} source${citations.length === 1 ? '' : 's'}</small>${icon('down')}</summary><div class="demo-search-body"><p>Scripted search · real reference page</p><span class="demo-search-query">${esc(message.demoSearch.query)}</span>${citations.map(source => `<a href="${esc(source.url)}" target="_blank" rel="noopener noreferrer"><strong>${esc(source.title)}</strong><span>${esc(source.excerpt)}</span>${icon('external')}</a>`).join('')}</div></details>`;
}

export function renderDemoSummary() {
  return `<li class="demo-outcome"><div class="demo-caption">${icon('document')}<h2>Where this landed</h2></div><p>Keep the prototype. Cut extra features. Test the shared link before calling it ready.</p><span>Milo changed his mind after the fresh-browser failure. June backed a smaller demo, with checks still to pass.</span><button class="dialog-text-button" data-action="summary">Read summary ${icon('right')}</button></li>`;
}
