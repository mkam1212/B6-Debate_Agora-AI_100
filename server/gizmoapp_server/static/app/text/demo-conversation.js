// Website-only, immutable teaching example. Never saved to an account or sent to a provider.
// Reference pages were checked on 2026-12-04; searches below are scripted, not live tool runs.
export const DEMO_ID = 'demo-class-project-v1';
export const DEMO_QUERY = 'class-project';
export const DEMO_TITLE = 'Our AI-built app works. Are we ready to demo?';
const references = [
  {
    sourceId: 'web-b23ba0b985be0553cf03', fetchedAt: Date.parse('2026-12-04T12:00:00Z'),
    provenance: 'curated_demo',
    url: 'https://academicintegrity.ubc.ca/genai/',
    title: 'UBC · Generative AI and Academic Integrity',
    excerpt: 'AI permission and its limits depend on the course or program. Students should check their instructor’s expectations and how use should be acknowledged.',
  },
  {
    sourceId: 'web-869947bfc369cccb6f9f', fetchedAt: Date.parse('2026-12-04T12:00:00Z'),
    provenance: 'curated_demo',
    url: 'https://docs.github.com/en/copilot/responsible-use/inline-suggestions',
    title: 'GitHub · Responsible use of Copilot inline suggestions',
    excerpt: 'Generated code can be incorrect or insecure. GitHub recommends human review and testing; generated tests also need review and may miss scenarios.',
  },
];
const roles = [
  { id: 'demo-milo', name: 'Milo', identity: 'Build it, then improve it', roleType: 'Builder', avatarId: 'sunny', avatarColor: '#e6a21a',
    voice: { description: 'Upbeat and direct, with an occasional dry joke. Short replies, no speeches.' },
    prompt: 'An upbeat, practical builder. Defends shipping a small working product. Uses dry, light jokes; changes course when a concrete failure disproves a claim.' },
  { id: 'demo-june', name: 'June', identity: 'Make the claim earn its keep', roleType: 'Skeptic', avatarId: 'scholar', avatarColor: '#8b5cf6',
    voice: { description: 'Calm, sharp, and plain-spoken. Asks pointed questions without putting people down.' },
    prompt: 'A precise, plain-spoken skeptic. Tests claims against examples and sources. Does not demand perfection or turn every reply into a lecture.' },
  { id: 'demo-nora', name: 'Nora', identity: 'Think about the person using it', roleType: 'Analyst', avatarId: 'curious', avatarColor: '#059669',
    voice: { description: 'Warm and matter-of-fact. Uses everyday examples and clear, practical questions.' },
    prompt: 'A curious product thinker. Uses everyday scenarios, asks who is left out, and turns disagreement into a concrete next step without flattening it.' },
];
const human = (id, body) => ({ id, kind: 'user', authorId: 'demo-casey', authorName: 'Casey', body });
const reply = (id, roleId, body, extra = {}) => ({ id, kind: 'participant', roleId: `demo-${roleId}`, body, ...extra });
const messages = [
  human('demo-01', 'Our group’s app demo is Friday. AI wrote most of the code. Our instructor allows that if we acknowledge it and explain our work. The app runs on my laptop, but half the group can’t explain how it works. Do we add more features or stop and figure it out?'),
  reply('demo-02', 'milo', 'Keep the app. A working prototype gives us something to learn from. Rewriting it by hand this week sounds like turning a group project into a sleep-deprivation study.'),
  reply('demo-03', 'june', '“Runs on my laptop” is doing a lot of work there. Can someone else log in, save a conversation, and find it again? If only the builder can make it work, we’re not ready.'),
  reply('demo-04', 'nora', 'And a bigger feature list won’t rescue that. I’d rather watch one classmate finish a real task than watch us click through six screens we already know.'),
  human('demo-05', '@June.ai Can you check the actual guidance? I don’t want us making up a “you must type every line” rule.'),
  reply('demo-06', 'june', 'UBC says permission and limits depend on the course or program. There isn’t a blanket “type every line yourself” rule here. Your instructor’s permission matters; so do the limits and acknowledgement they asked for. [1]', {
    citations: [references[0]], demoSearch: { query: 'UBC generative AI coursework permission', label: 'Web search · Demo' },
  }),
  reply('demo-07', 'milo', 'Exactly. We have permission. But “everyone understands everything” is a moving target too. Can we pick a finish line that isn’t secretly “become software engineers by Friday”?'),
  reply('demo-08', 'nora', '@Milo.ai One fresh browser, one classmate, no coaching. They open the app, start a conversation, and return to it. That’s a small finish line. Does it actually work?'),
  reply('demo-09', 'june', 'And don’t let the AI grade its own homework. GitHub’s guidance says generated code needs review and testing, and generated tests can miss cases. Green checks help; they don’t tell us whether we tested the right thing. [1]', {
    citations: [references[1]], demoSearch: { query: 'GitHub Copilot generated code tests human review', label: 'Web search · Demo' },
  }),
  human('demo-10', 'Okay, I tried a fresh browser. The shared link opens a blank page. The AI-written tests all pass. So… that’s awkward.'),
  reply('demo-11', 'milo', 'Well, there goes my “ready to demo” claim. Cut the extra dashboard. Fix the shared link, then repeat Nora’s test. I’m still against a rewrite—the bug gives us a specific thing to learn.'),
  reply('demo-12', 'june', 'Yes to a specific fix. Also check what a signed-out visitor can see and whether logging out hides private conversations. A link opening is one test; showing the wrong person’s work is another.'),
  reply('demo-13', 'nora', 'That gets the product ready. For the group, each person should explain one user journey and change one small thing without blindly accepting a patch. Otherwise we’ve built a demo with one teammate as tech support.'),
  reply('demo-14', 'milo', 'One journey each is doable. Keep AI for explanations and draft fixes, but the person presenting has to say what changed and why. No bonus features until the shared-link test passes.'),
  reply('demo-15', 'june', 'That’s enough for me to support a small demo once those checks pass. I’m not asking for a bug-free app. I’m asking us not to call an untested link “working”.'),
  human('demo-16', '@Nora.ai So what are we actually doing tonight?'),
  reply('demo-17', 'nora', 'Fix the link, try it signed out and in a separate test account, then do the teammate walkthrough. Keep a note of the AI help and anything still broken. The small-demo plan wins here—but it hasn’t passed those checks yet.'),
];
const summary = `## Where this landed
Keep the AI-assisted prototype, cut extra features, and demonstrate one tested user journey. “It runs on my laptop” lost to a concrete counterexample: Casey’s fresh-browser link opened a blank page.

## What changed
Milo withdrew the claim that the app was ready after that failed check, but kept his case against a full rewrite. June accepted a limited demo if the link, access checks, and teammate walkthrough pass. Nora made both usability and shared understanding part of the finish line.

## Evidence & unknowns
UBC’s guidance supports checking course-specific permission and acknowledgement; it does not certify this group’s work. GitHub’s guidance supports reviewing generated code and tests; it does not prove this app is secure. The instructor’s permission and the broken link are facts inside this fictional scenario. No fix or follow-up test has been reported.

## Next steps
- Repair the shared link; try a fresh browser, a signed-out visitor, and a separate test account.
- Have each teammate explain one journey and make a small change they understand.
- Document AI assistance and remaining limitations. Add features only after the agreed checks pass.`;

export function isDemoRoute(url) {
  return url.searchParams.get('demo') === DEMO_QUERY;
}

export function createDemoConversation() {
  return structuredClone({
    demo: true, sessionId: DEMO_ID, stage: 'debate', access: 'demo', readOnly: true,
    title: DEMO_TITLE, question: DEMO_TITLE, roles, messages,
    authors: { 'demo-casey': { name: 'Casey', avatarColor: '#2563eb' } },
    collaboration: null, discussion: null, archived: false, legacyLinkActive: false, sharingEnabled: false,
    groupBuilt: true, debateStarted: true, paused: true, roundComplete: true, waitingForUser: false,
    selectedRoleId: roles[0].id, nextRoleId: 4, savedParticipantReplyCount: messages.filter(m => m.kind === 'participant').length,
    summaryText: summary, summaryDirty: false, summaryMessageCount: messages.length, summaryFeedback: null,
    pendingUserMessages: [], composeDraft: '', draftAttachments: [], mentionOpen: false, mentionQuery: '', mentionRange: null,
    replyPending: false, streamingReply: null, replyMessage: '', replyError: false, replyRetryTarget: null, replyDiagnostics: null,
    failedReplyBody: '', priorityReply: null, replyBlockedBySave: false, discussionStartPending: false,
    saveStatus: '', saveFailed: false, restoreFailed: false, restoreMessage: '', pendingConversationStyle: '',
  });
}
