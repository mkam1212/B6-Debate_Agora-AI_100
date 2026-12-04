"""Private, durable decision questions for semantic completion (not a turn quota)."""
from __future__ import annotations

import re


GUIDANCE = (
    'Maintain coverage: a compact map of the consequential questions needed to answer the user, including '
    'distinct relevant participant priorities not yet voiced. For an open decision this usually means 2–4 '
    'different questions, not 2–4 paraphrases of the same trade-off. Narrow factual tasks may use an empty map. '
    'Do not invent remote edge cases or a project plan. Preserve every previousCoverage key and question within '
    'this exchange; update its status and evidence instead of forgetting it when the conversation moves on. '
    'Add a question only if actual discussion exposes a consequential missing consideration. '
    'Each item is {key,question,status,reason,examination}. status is open, examined or limited. '
    'An open question may have null examination. examined and limited need '
    '{test:sourceId,response:sourceId,assessment:sourceId} referencing three chronological '
    'adviser messages: a consequential challenge, another adviser engaging it, and a later adviser evaluating '
    'whether the reason or proposed remedy holds up. The evaluator need not be the original challenger. '
    'Assessment must add reasoning, a concrete consequence, a grounded concession or a remaining conflict; '
    'mere agreement, restating conditions or promising a trial does not qualify. Do not request a ceremonial '
    'acknowledgment when actual speech already supplies this evaluation. Several questions may share evidence '
    'only when those words genuinely address each one. '
    'Use limited only after that exchange shows a specific fact or value difference cannot be resolved here; '
    'explain what is established and why more reasoning would repeat it. Missing numbers alone do not prevent '
    'examining incentives, who bears costs, who is excluded, or whether a proposed comparison answers the question. '
    'Agreeing HOW to compare policies is not yet comparing their merits. "Try both", "fund it properly", '
    '"if it works" and "we need data" must not short-circuit answerable trade-offs. For a local policy, check '
    'whether existing arrangements or who has authority/funding materially changes the proposal; do not invent '
    'current facts. If genuinely relevant and unknown, ask a speaker to verify them using available search. '
    'Do not conclude while any coverage question is open, except for checkpointSummaryOnly: then preserve '
    'open statuses and summarize the unfinished discussion honestly without inventing examination. '
    'Focus the next contribution on the most useful gap, '
    'preferably continuing a live disagreement before opening another. Keep all this bookkeeping out of speech. '
    'Reference actual message IDs; do not copy their text into coverage. Keep reason to one short sentence '
    'under 280 characters and question under 220. coverage has at most 5 items. '
)


def previous(state, human_source):
    """Old releases have no coverage; changed user input starts a fresh scope."""
    if state.get('humanSource') != human_source:
        return []
    return state.get('review', {}).get('coverage', [])


def schema(source):
    def obj(fields):
        return {'type': 'object', 'properties': fields, 'required': list(fields), 'additionalProperties': False}
    examination = obj({key: source for key in ('test', 'response', 'assessment')})
    item = obj({
        'key': {'type': 'string', 'maxLength': 64},
        'question': {'type': 'string', 'maxLength': 220},
        'status': {'type': 'string', 'enum': ['open', 'examined', 'limited']},
        'reason': {'type': 'string', 'maxLength': 280},
        'examination': {'anyOf': [examination, {'type': 'null'}]},
    })
    return {'type': 'array', 'items': item, 'maxItems': 5}


def validate(items, conversation, *, prior, required, concluding, text):
    if not isinstance(items, list) or len(items) > 5 or (required and not items):
        raise ValueError('an open decision needs a coverage map of its consequential questions')
    sources = {m['sourceId']: m for m in conversation}
    order = {m['sourceId']: i for i, m in enumerate(conversation)}
    seen = {}
    for item in items:
        if not isinstance(item, dict) or set(item) != {'key', 'question', 'status', 'reason', 'examination'}:
            raise ValueError('invalid coverage question')
        key = item['key']
        if not isinstance(key, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', key) or key in seen:
            raise ValueError('coverage keys must be stable and unique')
        seen[key] = text(item['question'], 220)
        text(item['reason'], 280)
        if item['status'] not in {'open', 'examined', 'limited'}:
            raise ValueError('invalid coverage status')
        examination = item['examination']
        if examination is None:
            if item['status'] != 'open':
                raise ValueError('a covered question needs a test, response and reasoned assessment')
        else:
            if not isinstance(examination, dict) or set(examination) != {'test', 'response', 'assessment'}:
                raise ValueError('invalid coverage examination')
            if any(not isinstance(source, str) or source not in sources for source in examination.values()):
                raise ValueError('coverage must reference actual saved speech')
            test, response, assessment = (sources[examination[k]]
                                          for k in ('test', 'response', 'assessment'))
            if (any(m['speakerType'] != 'simulated_adviser' for m in (test, response, assessment))
                    or test['speakerId'] == response['speakerId']
                    or response['speakerId'] == assessment['speakerId']
                    or not order[test['sourceId']] < order[response['sourceId']] < order[assessment['sourceId']]):
                raise ValueError('coverage needs a peer response followed by a later peer assessment')
        if concluding and item['status'] == 'open':
            raise ValueError('a consequential coverage question is still open; continue with its missing reasoning')
    for item in prior:
        if seen.get(item['key']) != item['question']:
            raise ValueError('previous coverage questions cannot be dropped or rewritten within the same exchange')
