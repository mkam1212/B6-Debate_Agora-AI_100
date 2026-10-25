import { esc, icon, avatar } from './ui.js?v=allowance-78';

export function createSharing({ basePath, appPath, getState, getUser, request, open, dialog, notify, showPopover, closePopover, refresh, sync, ensureSignedIn, switchAccount }) {
  let selectedTab = 'people', busy = false, observer, lastMembers = '';
  const button = (label, action, classes = 'dialog-text-button', attrs = '') => `<button type="button" class="${classes}" data-sharing="${action}" ${attrs}>${label}</button>`;
  const current = () => getState().sessionId;
  const hero = saved => `<div class="conversation-share-hero"><p class="conversation-share-topic" title="${esc(saved.title || saved.question)}">${esc(saved.title || saved.question)}</p></div>`;
  async function reload(id = current()) {
    const result = await request('/' + id);
    if (current() === id) {
      getState().collaboration = result.session.collaboration || null;
      getState().sharingEnabled = result.session.sharingEnabled;
      refresh();
    }
    return result.session;
  }
  function membersMarkup(saved) {
    const owner = saved.access === 'owner';
    const people = saved.collaboration?.members || [{ ...getUser(), role: 'owner' }];
    return `<ul class="invite-history-list conversation-members">${people.map(person => `<li>${avatar(person)}<span class="invite-person"><strong>${esc(person.name)}${person.id === getUser()?.id ? ' (you)' : ''}</strong>${person.role === 'owner' ? '<time>Host</time>' : person.role === 'invited' ? `<time>${person.delivery === 'failed' ? 'Invitation pending · link available' : 'Invitation pending'}</time>` : ''}</span>${owner && person.role !== 'owner' ? button(icon('more'), 'member-menu', 'icon-button', `data-person="${esc(person.id)}" aria-label="Options for ${esc(person.name)}"`) : ''}</li>`).join('')}</ul>`;
  }
  function measure(animate = false) {
    const body = dialog.querySelector('.settings-body'), active = body?.querySelector('.is-active');
    if (!active) return;
    if (!animate) body.classList.remove('is-motion-ready');
    body.style.height = `${Math.ceil(active.getBoundingClientRect().height)}px`;
    if (!animate) requestAnimationFrame(() => body.classList.add('is-motion-ready'));
  }
  function tab(name, initial = false) {
    selectedTab = name;
    dialog.querySelector('.settings-tabs')?.style.setProperty('--settings-tab-index', name === 'view' ? 1 : 0);
    dialog.querySelectorAll('[data-sharing-tab]').forEach(b => { b.setAttribute('aria-selected', String(b.dataset.sharingTab === name)); b.tabIndex = b.dataset.sharingTab === name ? 0 : -1; });
    dialog.querySelectorAll('[data-sharing-panel]').forEach(panel => { const active = panel.dataset.sharingPanel === name; panel.classList.toggle('is-active', active); panel.inert = !active; panel.setAttribute('aria-hidden', String(!active)); });
    measure(!initial);
  }
  async function show() {
    const id = current();
    if (!id || getState().readOnly) return;
    try {
      const saved = await reload(id);
      if (current() !== id) return;
      lastMembers = membersMarkup(saved);
      if (saved.access === 'member') {
        open('People', hero(saved) + `<div class="conversation-share-body">${membersMarkup(saved)}<div class="dialog-actions">${button('Leave conversation', 'leave', 'dialog-text-button destructive')}</div></div>`, 'polished-dialog benefit-dialog conversation-share-surface members-dialog');
        return;
      }
      if (saved.access !== 'owner') return;
      open('Share conversation', `${hero(saved)}<div class="conversation-share-body"><nav class="settings-tabs" role="tablist" aria-label="Sharing options">
        <button type="button" role="tab" id="share-people-tab" aria-controls="share-people-panel" data-sharing-tab="people" aria-selected="true">People</button>
        <button type="button" role="tab" id="share-view-tab" aria-controls="share-view-panel" data-sharing-tab="view" aria-selected="false">View only</button></nav>
        <div class="settings-body"><section id="share-people-panel" class="settings-panel is-active" role="tabpanel" aria-labelledby="share-people-tab" data-sharing-panel="people">
          <form data-sharing-form="invite"><div class="invite-email-field conversation-invite-field"><input name="emails" type="email" multiple required maxlength="1500" autocomplete="off" placeholder="Add emails" aria-label="Email addresses, separated by commas" title="Up to 5 email addresses, separated by commas"><button type="submit" class="conversation-invite-send" disabled>Send</button></div><p class="form-error" data-invitation-error role="alert" hidden></p></form>${membersMarkup(saved)}</section>
        <section id="share-view-panel" class="settings-panel" role="tabpanel" aria-labelledby="share-view-tab" data-sharing-panel="view" aria-hidden="true" inert>
          <div class="share-content"><div data-share-controls><p class="dialog-note share-link-status">${icon('link')}<span>${saved.sharingEnabled ? 'A viewing link is active.' : 'Private until you create a viewing link.'}</span></p><button class="dialog-primary share-copy-button" data-workspace="create-share">${icon('link')}<span>${saved.sharingEnabled ? 'Create a new link' : 'Create viewing link'}</span></button>${saved.sharingEnabled ? '<button class="dialog-text-button share-revoke" data-workspace="revoke-share">Turn off sharing</button>' : ''}</div>${saved.legacyLinkActive ? '<div class="legacy-sharing-note"><p>An older viewing link still opens the original conversation.</p><button class="dialog-text-button" data-workspace="retire-legacy">Turn off the older link</button></div>' : ''}</div>
          <div class="share-footer"><button class="dialog-text-button" type="button" data-workspace="export">${icon('download')}Download transcript</button><button class="dialog-text-button" data-workspace="manage">Manage debate</button></div></section></div></div>`, 'polished-dialog benefit-dialog settings-dialog conversation-share-surface conversation-share-dialog');
      tab(selectedTab, true);
      observer?.disconnect(); observer = new ResizeObserver(() => measure(true));
      dialog.querySelectorAll('[data-sharing-panel]').forEach(panel => observer.observe(panel));
    } catch (error) { notify(error.message); }
  }
  function confirm(title, description, action, name = '', person = '') {
    closePopover();
    open(title, `<p class="dialog-note">${description}</p><div class="dialog-actions">${button('Cancel', 'show', 'button button-secondary')}${button(name, action, 'button button-primary', `data-person="${esc(person)}"`)}</div>`, 'polished-dialog folder-editor-dialog compact-confirm-dialog');
  }
  document.addEventListener('input', event => {
    const form = event.target.closest('[data-sharing-form]');
    if (form) form.querySelector('[type=submit]').disabled = busy || !form.checkValidity() || !form.elements.emails.value.trim();
  });
  document.addEventListener('keydown', event => {
    if (!event.target.matches('[data-sharing-tab]') || !['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault(); const name = event.key === 'Home' ? 'people' : event.key === 'End' ? 'view' : selectedTab === 'people' ? 'view' : 'people';
    tab(name); dialog.querySelector(`[data-sharing-tab="${name}"]`)?.focus();
  });
  document.addEventListener('click', async event => {
    const control = event.target.closest('[data-sharing], [data-sharing-tab]');
    if (!control || control.disabled) return;
    event.preventDefault();
    if (control.dataset.sharingTab) { tab(control.dataset.sharingTab); return; }
    const action = control.dataset.sharing, id = current();
    try {
      if (action === 'show') await show();
      else if (action === 'member-menu') {
        const person = getState().collaboration?.members.find(p => p.id === control.dataset.person);
        if (!person || getState().access !== 'owner') return;
        showPopover(control, person.role === 'invited'
          ? button(icon('copy') + 'Copy invite link', 'copy-invite', 'popover-item', `data-person="${esc(person.id)}"`) + button(icon('close') + 'Cancel invitation', 'cancel-invite', 'popover-item destructive', `data-person="${esc(person.id)}"`)
          : button(icon('trash') + 'Remove member', 'remove-member', 'popover-item destructive', `data-person="${esc(person.id)}"`));
      } else if (action === 'copy-invite') {
        const result = await request(`/${id}/invitations/${control.dataset.person}`);
        try { await navigator.clipboard.writeText(result.url); closePopover(); notify('Invitation link copied.'); }
        catch { open('Invitation link', `<div class="share-link-field">${icon('link')}<input readonly aria-label="Invitation link" value="${esc(result.url)}"></div>`, 'polished-dialog share-dialog'); dialog.querySelector('input').select(); }
      } else if (action === 'cancel-invite') confirm('Cancel invitation?', 'This invitation will no longer work.', 'confirm-cancel', 'Cancel invite', control.dataset.person);
      else if (action === 'remove-member') {
        const person = getState().collaboration?.members.find(p => p.id === control.dataset.person);
        confirm(`Remove ${person?.name || 'member'}?`, 'They’ll lose access. Their messages will stay.', 'confirm-remove', 'Remove', control.dataset.person);
      } else if (action === 'leave') confirm('Leave conversation?', 'You’ll lose access. Your messages will stay.', 'confirm-leave', 'Leave');
      else if (['confirm-cancel', 'confirm-remove', 'confirm-leave'].includes(action)) {
        control.disabled = true;
        await request(`/${id}/${action === 'confirm-leave' ? 'leave' : (action === 'confirm-cancel' ? 'invitations/' : 'members/') + control.dataset.person}`, action === 'confirm-leave' ? 'POST' : 'DELETE', {});
        if (action === 'confirm-leave') location.assign(appPath);
        else { await sync(); await show(); }
      } else if (action === 'join') {
        control.disabled = true;
        const token = new URL(location.href).searchParams.get('join');
        const response = await fetch(`${basePath}api/debate/invitations/${encodeURIComponent(token)}`, { method: 'POST', credentials: 'same-origin', headers: { 'Content-Type': 'application/json' }, body: '{}' });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || 'Couldn’t join. Try again.');
        location.assign(result.url);
      } else if (action === 'switch-account') await switchAccount();
    } catch (error) { notify(error.message); control.disabled = false; }
  });
  document.addEventListener('submit', async event => {
    const form = event.target.closest('[data-sharing-form="invite"]');
    if (!form) return;
    event.preventDefault();
    if (busy) return;
    const id = current(), actor = getUser()?.id;
    busy = true; form.querySelector('[type=submit]').disabled = true;
    const error = form.querySelector('[data-invitation-error]'); error.hidden = true;
    try {
      const result = await request(`/${id}/invitations`, 'POST', { emails: form.elements.emails.value });
      if (id !== current() || actor !== getUser()?.id) return;
      await sync(); await show();
      notify(result.emailFailed.length ? 'Invitation ready. Copy the link to share it; the email couldn’t be sent.' : result.invited ? 'Invitation sent.' : 'They’re already invited or in this conversation.');
    } catch (failure) { if (form.isConnected) { error.textContent = failure.message; error.hidden = false; form.querySelector('[type=submit]').disabled = false; } }
    finally { busy = false; }
  });
  dialog.addEventListener('close', () => observer?.disconnect());
  async function joinFromLocation() {
    const token = new URL(location.href).searchParams.get('join');
    if (!token) return;
    try {
      const response = await fetch(`${basePath}api/debate/invitations/${encodeURIComponent(token)}`, { credentials: 'same-origin', cache: 'no-store' });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'This invitation is no longer available.');
      if (!await ensureSignedIn()) return;
      // The signed-in account may have changed during email verification.
      const latest = await fetch(`${basePath}api/debate/invitations/${encodeURIComponent(token)}`, { credentials: 'same-origin', cache: 'no-store' });
      const status = await latest.json();
      if (!latest.ok) throw new Error(status.error);
      if (!status.accountMatches) {
        open('Use your invited account.', `<p class="dialog-note">Sign in with the email address that received this invitation.</p><div class="dialog-actions">${button('Switch account', 'switch-account', 'dialog-primary')}</div>`, 'polished-dialog compact-confirm-dialog');
        return;
      }
      open('Join the conversation', `<div class="share-content"><h3 class="share-topic">${esc(result.topic)}</h3><p class="dialog-note">${esc(result.host)} invited you.</p></div><div class="dialog-actions">${button('Join conversation', 'join', 'dialog-primary')}</div>`, 'polished-dialog share-dialog');
    } catch (error) { open('This invitation won’t open.', `<p class="dialog-note">${esc(error.message)}</p>`, 'polished-dialog compact-confirm-dialog'); }
  }
  function syncMembers() {
    const list = dialog.querySelector('.conversation-members');
    if (!dialog.open || !list || !getState().collaboration) return;
    const body = membersMarkup({ access: getState().access, collaboration: getState().collaboration });
    if (lastMembers !== body) { lastMembers = body; list.outerHTML = body; }
  }
  return { show, joinFromLocation, syncMembers };
}
