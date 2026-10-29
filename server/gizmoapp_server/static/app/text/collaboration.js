import { agentAvatarId } from './agent-avatars.js?v=characters-104';
import { requestJson, requestEventStream } from '../api.js?v=flow-77';
import { discussionTurnDelay, conversationMention } from './interaction-utils.js?v=host-billing-94';

export function canRunRound(room, userId, now = Date.now()) {
  return Boolean(room?.enabled && room.controllerId === userId && room.leaseUntil * 1000 > now && !room.busy);
}

// Shared histories are append-only on the server; only the current person's draft is saved locally.
export function createCollaboration({ state, workspace, sessionApi, options, render, rememberDraft, checkpoint }) {
  let pollBusy = false, sending = false, stream = null, retryMessage = null, nextAt = 0, lastSync = 0, judgment = null;
  const user = () => workspace.profile()?.id;
  const current = (id, actor) => state.sessionId === id && user() === actor && !state.navigationPending && !state.restoreFailed;
  function apply(saved) {
    if (saved.id !== state.sessionId) return;
    const previous = state.sessionRevisions.get(saved.id);
    if (typeof previous === 'number' && saved.revision < previous) return;
    const previousRoom = JSON.stringify(state.collaboration);
    const previousPaused = state.paused;
    const previousReplies = state.savedParticipantReplyCount;
    const wasBusy = Boolean(state.collaboration?.busy);
    if (stream && saved.messages.at(-1)?.recipientId && saved.collaboration?.epoch !== state.collaboration?.epoch) {
      cancel(); void workspace.refreshUsage();
    }
    state.collaboration = saved.collaboration || null;
    state.discussion = saved.discussion || null;
    if (!stream) {
      state.streamingReply = saved.collaboration?.busy && saved.collaboration.speakerId
        ? { roleId: saved.collaboration.speakerId, body: saved.collaboration.partialText || '' } : null;
      state.replyMode = saved.collaboration?.replyMode || '';
    }
    state.authors = saved.authors || {};
    state.access = saved.access;
    state.readOnly = !['owner', 'member'].includes(saved.access);
    state.title = saved.customTitle || '';
    state.sharingEnabled = Boolean(saved.sharingEnabled);
    state.archived = Boolean(saved.archived);
    if (JSON.stringify(state.messages) !== JSON.stringify(saved.messages)) {
      state.summaryContentVersion += 1;
      if (state.summaryText) state.summaryDirty = true;
    }
    state.messages = saved.messages;
    state.roles = saved.participants.map(role => ({...role, avatarId:agentAvatarId(role)}));
    state.pendingUserMessages = [];
    state.savedParticipantReplyCount = saved.messages.filter(m => m.kind === 'participant').length;
    state.sessionRevisions.set(saved.id, saved.revision);
    state.paused = saved.paused || Boolean(saved.collaboration?.controllerId && saved.collaboration.leaseUntil * 1000 <= Date.now());
    state.roundComplete = false;
    if (state.access === 'owner' && (state.savedParticipantReplyCount !== previousReplies || wasBusy && !saved.collaboration?.busy)) void workspace.refreshUsage?.();
    if (saved.summary) {
      state.summaryText = saved.summary.summary;
      state.summaryDirty = saved.summary.isStale;
      state.summaryMessageCount = saved.summary.summarizedMessageCount;
      state.summarySourceRevision = saved.summary.sourceRevision;
    }
    // Lightweight live updates contain no filing/title metadata.
    if (typeof saved.question === 'string' && saved.createdAt) workspace.recordSession(saved);
    if (saved.revision !== previous || previousRoom !== JSON.stringify(state.collaboration) || previousPaused !== state.paused) render();
  }
  async function sync() {
    if (pollBusy || !state.sessionId || state.readOnly || state.restoreFailed || state.navigationPending || document.hidden) return;
    if (!state.collaboration && Date.now() - lastSync < 5000) return;
    const id = state.sessionId, actor = user();
    if (!actor) return;
    pollBusy = true;
    lastSync = Date.now();
    try {
      const result = await requestJson(sessionApi('/' + id + (state.collaboration ? '?afterRevision=' + state.sessionRevisions.get(id) : '')));
      if (!current(id, actor)) return;
      const session = result.session || (result.unchanged ? { id, access: state.access, customTitle: state.title,
        collaboration: result.collaboration, authors: state.authors, messages: state.messages, participants: state.roles,
        sharingEnabled: state.sharingEnabled, archived: state.archived, revision: result.revision, paused: result.paused, summary: result.summary, discussion: result.discussion } : null);
      if (session?.collaboration) apply(session);
    } catch (error) {
      if (current(id, actor) && error.status === 404 && state.collaboration) {
        cancel(); state.restoreFailed = true; state.restoreMessage = 'You no longer have access to this conversation.'; render();
        void workspace.syncHistory();
      }
    } finally { pollBusy = false; }
  }
  async function save(snapshot, revision) {
    const id = state.sessionId, actor = user();
    const result = await requestJson(sessionApi('/' + id), options('PUT', {
      draft: snapshot.draft, draftAttachments: snapshot.draftAttachments,
      ...(state.access === 'owner' ? { participants: snapshot.participants, expectedRevision: revision } : {}),
    }));
    if (current(id, actor)) apply(result.session);
    return result;
  }
  async function send() {
    if (sending || state.navigationPending || state.readOnly || workspace.uploading()) return false;
    const id = state.sessionId, actor = user(), body = state.composeDraft.trim();
    const attachments = state.draftAttachments.map(a => ({ ...a }));
    if (!body && !attachments.length) return false;
    const mentioned = conversationMention(body, state.roles, state.collaboration?.members);
    if (/(?:^|\s)@/u.test(body) && !mentioned) { workspace.notify('Choose someone from the @ menu, or remove the mention.'); return false; }
    const key = JSON.stringify([id, actor, body, attachments.map(a => a.id)]);
    if (retryMessage?.key !== key) retryMessage = { key, id: 'msg-' + crypto.randomUUID() };
    sending = true;
    try {
      // Finish any pending draft write before clearing the server draft on send.
      await state.saveQueue;
      const { session } = await requestJson(sessionApi('/' + id + '/messages'), options('POST', {
        id: retryMessage.id, body, attachments,
        participantId: mentioned && !mentioned.isHuman ? mentioned.id : null,
        recipientId: mentioned?.isHuman ? mentioned.id : null,
      }));
      if (!current(id, actor)) return false;
      if (state.composeDraft.trim() === body) state.composeDraft = '';
      if (JSON.stringify(state.draftAttachments.map(a => a.id)) === JSON.stringify(attachments.map(a => a.id))) state.draftAttachments = [];
      retryMessage = null;
      state.mentionOpen = false; state.replyError = false; state.replyMessage = ''; state.replyRetryTarget = null;
      rememberDraft(); apply(session); render(); nextAt = Date.now() + 600;
      return true;
    } catch (error) { if (current(id, actor)) workspace.notify(error.message); return false; }
    finally { sending = false; }
  }
  async function toggle() {
    const id = state.sessionId, actor = user();
    if (state.paused && state.access === 'owner' && !await workspace.ensureReplyAvailable()) return;
    try {
      const { session } = await requestJson(sessionApi('/' + id + '/run'), options('POST', { paused: state.discussion?.state && state.discussion.state !== 'active' ? false : !state.paused, expectedRevision: state.sessionRevisions.get(id) }));
      if (current(id, actor)) { state.replyError = false; state.replyMessage = ''; apply(session); nextAt = Date.now() + 400; }
    } catch (error) { if (current(id, actor)) { workspace.notify(error.message); await sync(); } }
  }
  async function nextReply() {
    if (state.collaboration?.turnDecision) { await decideTurn(); return; }
    if (state.discussion?.state && state.discussion.state !== 'active') return;
    if (stream || sending || state.replyPending || state.paused || state.stage !== 'debate' || state.readOnly || state.navigationPending || document.hidden || Date.now() < nextAt || !canRunRound(state.collaboration, user())) return;
    const id = state.sessionId, actor = user(), controller = new AbortController();
    stream = controller;
    state.replyPending = true; state.replyError = false; state.streamingReply = { roleId: '', body: '' };
    let done = false, receipt = false;
    try {
      await requestEventStream(sessionApi('/' + id + '/reply'), { ...options('POST', {
        expectedRevision: state.sessionRevisions.get(id),
        ...(state.collaboration.requestedRole ? { participantId: state.collaboration.requestedRole } : {}),
      }, 120000), signal: controller.signal }, event => {
        if (!current(id, actor) || stream !== controller) return;
        if (event.type === 'start') { state.replyMode = event.replyMode; state.streamingReply = { roleId: event.speakerId, body: '' }; render(); }
        else if (event.type === 'delta') { state.streamingReply.body += event.text; render(); }
        else if (event.type === 'activity') { state.streamingReply.phase = event.phase; render(); }
        else if (event.type === 'citations') { state.streamingReply.body = event.text; state.streamingReply.citations = event.citations; render(); }
        else if (event.type === 'done') { done = true; receipt = Boolean(event.message?.id); state.discussion = event.discussion || null; }
        else if (event.type === 'settled') { done = true; state.discussion = event.discussion; }
        else if (event.type === 'error') throw new Error(event.message || 'Couldn’t get a reply. Try again.');
      });
      if (!done) throw new Error('This reply stopped early.');
    } catch (error) {
      if (current(id, actor) && !controller.signal.aborted && ![409, 404].includes(error.status)) {
        // Recover a durable receipt before offering a retry after a lost connection.
        try {
          const result = await requestJson(sessionApi('/' + id));
          if (current(id, actor)) {
            receipt = result.session.messages.some(m => m.id && !state.messages.some(old => old.id === m.id) && m.kind === 'participant')
              || ['converged','stalled','needs_input'].includes(result.session.discussion?.state);
            apply(result.session);
          }
        } catch { /* Keep the draft and normal retry below. */ }
        if (!receipt && current(id, actor)) {
          state.replyError = true; state.replyMessage = error.status === 402
            ? state.access === 'member' ? 'AI is paused because the host is out of replies.' : 'You’re out of AI replies. Open Usage to request more.'
            : 'Couldn’t get a reply. Try again.';
          state.replyRetryTarget = { roleId: null }; state.paused = true;
          nextAt = Date.now() + 60000;
          try { await requestJson(sessionApi('/' + id + '/run'), options('POST', { paused: true })); } catch { /* Retry remains available. */ }
        }
      }
    } finally {
      if (stream === controller) {
        stream = null;
        if (current(id, actor)) {
          state.replyPending = false; state.streamingReply = null;
          nextAt = Math.max(nextAt, Date.now() + discussionTurnDelay(state.messages.at(-1)?.body || ''));
          await sync(); render();
          if (!receipt || state.access !== 'owner') void workspace.refreshUsage();
          if (receipt) void checkpoint();
        }
      }
    }
  }
  async function decideTurn() {
    const gate = state.collaboration?.turnDecision, id = state.sessionId, actor = user();
    if (!gate || sending || state.stage !== 'debate' || state.readOnly || state.navigationPending || state.restoreFailed || document.hidden || !canRunRound(state.collaboration, actor)) return;
    const key = [id, actor, gate.messageId].join(':');
    if (judgment === key) return;
    judgment = key;
    try {
      const { session } = await requestJson(sessionApi('/' + id + '/turn-decision'), options('POST', { messageId: gate.messageId }, 120000));
      if (current(id, actor)) { apply(session); nextAt = Date.now() + 600; }
    } catch { /* Keep the humans' saved message; polling can recover the decision. */ }
    finally { if (judgment === key) judgment = null; }
  }
  function cancel() { stream?.abort(); stream = null; state.streamingReply = null; state.replyPending = false; }
  const timer = window.setInterval(() => { void sync().then(nextReply); }, 1800);
  window.addEventListener('pagehide', cancel);
  return { apply, sync, save, send, toggle, cancel, nextReply, dispose: () => { clearInterval(timer); cancel(); } };
}
