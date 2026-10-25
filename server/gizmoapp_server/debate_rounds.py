"""Discussion phases derived from saved dialogue, without automatic turn limits."""

from __future__ import annotations

from typing import Any


def round_context(session: dict[str, Any]) -> dict[str, Any]:
    messages = [m for m in session.get("messages", []) if isinstance(m, dict)
                and not any(m.get(k) is True for k in ("isMock", "is_mock", "mock"))
                and m.get("source") != "mock" and m.get("origin") != "mock"]
    start = 0
    for index, message in enumerate(messages):
        if message.get("kind") == "user" or message.get("roundEnd") is True:
            start = index + 1
    turns = [m for m in messages[start:] if m.get("kind") == "participant"]
    participants = session.get("participants", [])
    checkpoint = min(12, max(6, len(participants) * 3))
    closing_turns = min(2, max(1, len(participants)))
    closing_at = checkpoint - closing_turns
    count = len(turns)
    cycle_count = count % checkpoint
    cycle_turns = turns[count - cycle_count:] if cycle_count else []
    has_prior_reply = any(m.get("kind") == "participant" for m in messages[:start])
    phase = "closing" if cycle_count >= closing_at else "opening" if count == 0 and not has_prior_reply else "debate"
    return {
        "phase": phase,
        "replyNumber": count + 1,
        "replyLimit": None,
        "finalReply": False,
        "closingSpeakerIds": [m.get("roleId") for m in cycle_turns[closing_at:]],
        "continuedRound": start > 0,
        "turns": turns,
    }


def round_guidance(session: dict[str, Any]) -> str:
    context = round_context(session)
    if context["phase"] == "closing":
        return (
            "Check whether an actual objection to YOUR earlier position has been answered, without ending the discussion. "
            "This is a reflection checkpoint, not a scheduled concession. If your reason still holds, explain the "
            "unanswered gap; if it was answered, show how that changes your judgment. Accepting part does not settle "
            "a different remaining objection. If no one challenged your view, do not invent a challenge: pick up a "
            "genuinely unresolved point. Skip a recap, approval phrase or closing speech. Do not invent a past stance, "
            "agreement, evidence or winner, repeat an answered objection, or add an unrelated hurdle. "
            "The app updates a summary in the background; keep speaking naturally instead of announcing an ending."
        )
    if context["phase"] == "opening":
        return "Say what you would choose and give one concrete reason. Start the conversation with a claim others can challenge, not a balanced overview."
    return (
        "Stay on the central disagreement in the user's question while actually talking to each other. Pick up one "
        "specific reason: answer the person's question, defend your still-unanswered objection, or test whether their "
        "proposal actually fixes it. A minor clarification is not a reason to endorse the whole recommendation. "
        "Occasional names, callbacks and a little wit can make it personal; do not turn every reply into a named rebuttal. "
        "Let a genuinely answered objection go. Do not keep moving the goalposts or add another 'but' just to keep arguing. "
        "Do not drift into designing studies, collecting more data, contracts or checklists unless that is the actual "
        "disagreement. When persuaded, show the precise change in judgment and its reason, without generic approval."
    )
