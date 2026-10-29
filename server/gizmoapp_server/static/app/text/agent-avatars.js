// Small, original SVG characters in the same family as the homepage trio.
// IDs are persisted with the role. Artwork is local and never supplied by a model.
const eyes = '<rect x="23" y="24" width="6" height="13" rx="3"/><rect x="38" y="24" width="6" height="13" rx="3"/>';
const closed = '<path d="M20 30q4 7 9 0m9 0q4 7 9 0" fill="none" stroke="currentColor" stroke-width="4.5" stroke-linecap="round"/>';
const smile = '<path d="M28 42q5 5 10 0" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round"/>';
export const AGENT_AVATARS = [
  { id:'spark', label:'Lively', shape:'M9 25C9 15 17 8 27 8h12c10 0 17 7 17 17v12c0 10-8 17-18 17H24l-10 5 1-11c-4-3-6-8-6-14Z', light:'M15 25c0-8 6-12 14-12h9', face:`<g transform="rotate(-9 33 31)">${eyes}</g>` },
  { id:'wry', label:'Wry', shape:'M23 12c5-6 12-6 17 0l16 21c6 9 0 21-10 21H18C7 54 2 42 8 34Z', light:'m24 19 3-4q4-5 8-1', face:'<path d="m19 30 11-3" stroke="currentColor" stroke-width="2.8" stroke-linecap="round"/><path d="M20 36q4-6 10-3" fill="none" stroke="currentColor" stroke-width="4.5" stroke-linecap="round"/><rect x="39" y="29" width="6" height="13" rx="3" transform="rotate(8 39 29)"/>' },
  { id:'scholar', label:'Thoughtful', shape:'M22 7h20q4 0 6 4l10 17q2 4 0 8L48 53q-2 4-6 4H22q-4 0-6-4L6 36q-2-4 0-8l10-17q2-4 6-4Z', light:'m13 25 6-11q1-2 4-2h11', face:'<g fill="none" stroke="currentColor" stroke-width="2.8"><circle cx="24" cy="30" r="8"/><circle cx="43" cy="30" r="8"/><path d="M32 29h3m-22-2 3 1m35 0 3-1"/></g><rect x="22" y="26" width="4" height="8" rx="2"/><rect x="41" y="26" width="4" height="8" rx="2"/>' },
  { id:'gentle', label:'Gentle', shape:'M32 8C16 7 5 21 7 37s15 21 30 19 24-8 21-21S47 9 32 8Z', light:'M13 26q5-11 17-12', face:`${eyes}<path d="m18 40-2 4m7-3-2 4m25-5-2 4m7-3-2 4" stroke="#f8b6b0" stroke-width="3" stroke-linecap="round"/>` },
  { id:'sunny', label:'Sunny', shape:'M27 9C13 1 3 18 7 34s18 25 33 22 24-17 16-28C50 19 38 26 27 9Z', light:'M13 26q0-10 8-12', face:'<path d="M18 31q4-8 8 0m12 3q4-8 8 0" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round"/><path d="M26 40q6 3 12 0c0 15-12 15-12 0Z"/>' },
  { id:'curious', label:'Curious', shape:'M22 7h20q5 0 8 5l8 15q3 5 0 10L48 53q-2 4-7 4H22q-4 0-7-5L6 37q-3-5 0-10l9-15q3-5 7-5Z', light:'M13 25 20 14q2-2 6-2h7', face:'<path d="M36 21q4-5 8-1" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"/><rect x="22" y="29" width="6" height="12" rx="3"/><rect x="38" y="27" width="6" height="12" rx="3"/><ellipse cx="34" cy="47" rx="3.5" ry="4"/>' },
  { id:'bright', label:'Alert', shape:'M27 8q5-5 10 0l21 21q5 5 0 10L37 59q-5 4-10-1L7 38q-5-5 0-10Z', light:'m12 29 17-17', face:`${eyes}<ellipse cx="33" cy="45" rx="3.5" ry="4"/>` },
  { id:'calm', label:'Calm', shape:'M31 9C14 9 4 25 7 39s18 18 32 16 23-14 18-27S43 8 31 9Z', light:'M14 27q4-10 15-12', face:closed+smile },
  { id:'bold', label:'Bold', shape:'M6 47C5 24 18 9 34 10s25 18 24 38q0 7-7 7H13q-7 0-7-8Z', light:'M13 33q4-13 15-17', face:'<path d="m21 31 10-1-8 8" fill="none" stroke="currentColor" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/><rect x="41" y="29" width="6" height="13" rx="3"/>' },
  { id:'reflective', label:'Reflective', shape:'M27 7q5-6 11 1c5 6 20 23 20 34 0 12-13 17-26 16S6 51 7 39C8 28 20 14 27 7Z', light:'m15 29 13-17', face:closed+smile },
  { id:'playful', label:'Playful', shape:'M17 25C16 7 43 4 48 23c14-1 17 23 4 30-8 6-33 6-41-1C0 44 5 28 17 25Z', light:'M23 22q2-8 11-9M11 36q1-5 5-6', face:'<path d="m23 29 7 5-7 4m20-9-7 5 7 4" fill="none" stroke="currentColor" stroke-width="3.8" stroke-linecap="round" stroke-linejoin="round"/><path d="M27 43h11c-1 13-10 13-11 0Z"/>' },
  { id:'dreamer', label:'Dreamy', shape:'M26 9q6-11 12 0l6 11 12 4q11 4 3 13l-8 8 1 12q1 10-11 5l-9-5-10 5q-12 5-10-7l1-10-8-9q-8-9 4-13l11-3Z', light:'m23 22 6-12', face:`<g transform="translate(0 5)">${eyes}${smile}</g>` },
];
export const isAgentAvatar = value => typeof value === 'string' && AGENT_AVATARS.some(item => item.id === value);

export function agentAvatarId(role) {
  if (isAgentAvatar(role?.avatarId)) return role.avatarId;
  // Older/custom profiles get a stable starting face without a provider request.
  const voice = String(role?.voice?.description || role?.prompt || '').toLowerCase();
  const cues = [['wry',/dry|wry|sarcas|冷幽默|吐槽/],['playful',/playful|jok|幽默|俏皮/],['gentle',/warm|gentle|empat|温和|共情/],['curious',/curious|question|好奇|追问/],['bold',/blunt|direct|直率|直接/],['calm',/calm|measured|平静|冷静/],['reflective',/reflect|thoughtful|沉思/],['scholar',/precise|careful|serious|严谨|严肃/],['sunny',/optimis|cheer|乐观/]];
  for (const [id, pattern] of cues) if (pattern.test(voice)) return id;
  const key = String(role?.avatarSeed ?? role?.id ?? 'agent');
  let seed = 0;
  for (const c of key) seed = (seed * 31 + c.codePointAt(0)) >>> 0;
  return AGENT_AVATARS[seed % AGENT_AVATARS.length].id;
}

export function assignAgentAvatars(roles, used = []) {
  const taken = new Set(used);
  return roles.map(role => {
    let avatarId = agentAvatarId(role);
    if (taken.has(avatarId)) {
      const families = [['wry','bold','playful'],['scholar','reflective','calm'],['spark','bright','curious'],['gentle','sunny','dreamer']];
      avatarId = families.find(group => group.includes(avatarId))?.find(id => !taken.has(id))
        || AGENT_AVATARS.find(item => !taken.has(item.id))?.id || avatarId;
    }
    taken.add(avatarId);
    return { ...role, avatarId };
  });
}

export function agentAvatarSvg(id) {
  const art = AGENT_AVATARS.find(item => item.id === id) || AGENT_AVATARS[0];
  return `<svg viewBox="0 0 64 64" aria-hidden="true" focusable="false"><path d="${art.shape}" fill="var(--agent-color)"/><path d="${art.light}" fill="none" stroke="#fff" stroke-opacity=".55" stroke-width="3" stroke-linecap="round"/><g fill="currentColor">${art.face}</g></svg>`;
}
