"""Persisted local character IDs; models choose artwork, never provide markup or URLs."""
AGENT_AVATARS = {
    'spark': 'lively, animated', 'wry': 'dry wit, raised eyebrow',
    'scholar': 'precise, thoughtful, glasses', 'gentle': 'warm, empathetic',
    'sunny': 'cheerful, optimistic', 'curious': 'questioning, inquisitive',
    'bright': 'quick, alert', 'calm': 'measured, relaxed',
    'bold': 'blunt, confident', 'reflective': 'quiet, reflective',
    'playful': 'playful, teasing', 'dreamer': 'imaginative, wondering',
}


def normalize_agent_avatar(value):
    if not isinstance(value, str) or value not in AGENT_AVATARS:
        raise ValueError('Choose an available agent avatar.')
    return value


AVATAR_INSTRUCTION = (
    'Choose avatarId from this local character library to match the speaking personality and voice, '
    'not the name, nationality, job, or position in the debate: '
    + '; '.join(f'{key} ({description})' for key, description in AGENT_AVATARS.items())
    + '. Prefer different avatarIds within this group and from existingParticipants. '
    'The avatar is a visual choice only; do not change the person to fit it. '
)
