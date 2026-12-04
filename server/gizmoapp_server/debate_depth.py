"""Completion readiness from durable exchanges, never from planned speech."""

CHALLENGES = {'challenge_choice', 'challenge_reason'}
ANSWERS = {'answer', 'defend', 'concede', 'clarify'}
REACTIONS = CHALLENGES | {'answer', 'defend', 'concede', 'clarify', 'build'}


def exchange(saved, contributions):
    messages = saved['messages']
    start = max((i for i, m in enumerate(messages) if m.get('kind') == 'user'), default=-1)
    roles = {p['id'] for p in saved['participants']}
    turns = [m for m in messages[start + 1:]
             if m.get('kind') == 'participant' and m.get('roleId') in roles]
    order = {m['id']: i for i, m in enumerate(turns)}
    speakers = {m['id']: m['roleId'] for m in turns}
    # Only successfully saved replies can satisfy a reasoning checkpoint.
    ledger = [c for c in contributions if c.get('messageId') in order
              and c.get('speakerId') == speakers[c['messageId']]]
    return turns, order, ledger, any(m.get('kind') == 'participant' for m in messages[:start + 1])


def challenge_responses(saved, contributions):
    turns, order, ledger, _ = exchange(saved, contributions)
    tracked = {c['messageId'] for c in ledger}
    results = []
    for challenge in ledger:
        target = challenge.get('targetSpeakerId')
        if challenge.get('move') not in CHALLENGES or target == challenge['speakerId']:
            continue
        if target not in {p['id'] for p in saved['participants']}:
            continue
        answer = next((c for c in ledger
                       if order[c['messageId']] > order[challenge['messageId']]
                       and c['speakerId'] == target and c.get('move') in ANSWERS
                       and c.get('targetMessageId') == 'saved-message:' + challenge['messageId']), None)
        # Old messages have no plan metadata. Preserve their answer opportunity;
        # a tracked reply to a different subject does not discharge the challenge.
        legacy_answer = any(m['id'] not in tracked and m['roleId'] == target
                            and order[m['id']] > order[challenge['messageId']] for m in turns)
        reaction = next((c for c in ledger if answer
                         and order[c['messageId']] > order[answer['messageId']]
                         and c['speakerId'] == challenge['speakerId']
                         and c.get('move') in REACTIONS
                         and c.get('targetMessageId') == 'saved-message:' + answer['messageId']), None)
        results.append((challenge, answer, reaction, legacy_answer))
    return results


def readiness(saved, contributions, mode):
    turns, _, _, followup = exchange(saved, contributions)
    # Direct tasks (including an explicit request to summarize) are not debates.
    if mode == 'answer' or len(saved['participants']) < 2:
        return {'ready': bool(turns), 'phase': 'answer', 'gaps': [] if turns else ['Answer the user.']}
    responses = challenge_responses(saved, contributions)
    tested = {tuple(c.get('key', [])) for c, answer, reaction, _ in responses if answer and reaction}
    pending = [{'speakerId': c['speakerId'], 'answerMessageId': answer['messageId']}
               for c, answer, reaction, _ in responses if answer and not reaction]
    required_cycles = 1 if followup else 2
    minimum_turns = 3 if followup else 6
    required_voices = min(2 if followup else 3, len(saved['participants']))
    gaps = []
    if len({m['roleId'] for m in turns}) < required_voices:
        gaps.append('Hear the distinct relevant priorities before judging the question settled.')
    if len(tested) < required_cycles:
        gaps.append('Test distinct reasons: challenge an actual assumption or trade-off, let its author answer, '
                    'then let the challenger assess that answer. Agreement alone is not a test.')
    if len(turns) < minimum_turns:
        gaps.append('The discussion is still opening. Develop the reasoning, not another version of the advice.')
    return {'ready': not gaps, 'phase': 'evaluate' if not gaps else 'examine',
            'replyCount': len(turns), 'testedReasons': len(tested), 'requiredTestedReasons': required_cycles,
            'suggestedReplies': '4–8' if followup else '8–12', 'pendingAssessments': pending, 'gaps': gaps}
