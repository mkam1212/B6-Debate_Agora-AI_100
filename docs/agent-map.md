# Code map

- `server/gizmoapp_server/__init__.py`: application setup and route registration.
- `config.py`, `db.py`: configuration, migrations and backups.
- `account_api.py`, `account_usage.py`, `account_invites.py`: authentication,
  allowance accounting, reviews and invitation delivery.
- `invitation_limits.py`: five lifetime referral recipients across email and links.
- `admin_console.py`, `templates/admin_console.html`, `static/app/admin/`:
  audited administration. `model_usage.py` records provider token counts.
- `commerce.py`, `giveaway.py`, `commerce_jobs.py`: website membership, support,
  scheduled free giveaway and durable confirmation email jobs. Additive schema
  lives in `commerce_schema.py`; rollout and Stripe activation: `docs/commerce.md`.
- `debate_api.py`, `debate_chat.py`, `debate_rounds.py`: streamed replies,
  continuous discussion, summaries and attribution.
- `debate_replies.py`: atomically save completed replies and usage; preserve
  paid replies when rebasing draft saves.
- `debate_director.py`, `debate_review.py`: grounded planning and independent
  semantic completion; summaries retain private quote evidence. `debate_depth.py`
  supplies legacy checkpoints; `debate_speech.py` handles spoken delivery.
  Production enables `DEBATE_DIRECTOR_ENABLED` and
  `DEBATE_SEMANTIC_REVIEW_ENABLED`; fixtures opt in.
- `debate_roles.py`, `debate_voice.py`: speaking profiles separate from viewpoints;
  `llm.py` supports optional role/speaker model settings.
- `agent_avatars.py`, `static/app/text/agent-avatars.js`, `agent-avatars.css`:
  local SVG avatars and picker; existing role-generation calls select stable IDs.
- `session_access.py`, `attachments.py`, `agent_tools.py`: private histories,
  revocable viewing links, file ownership, retention and real web citations.
- `collaboration.py`, `conversation_invites.py`: accepted membership, recipient-bound
  invitation links, append-only human messages, private drafts and per-person filing.
  Shared replies always charge the host; the active controller drives streaming.
- `turn_decisions.py`: a persisted, uncharged LLM gate after human-directed mentions.
  Stale decisions cannot restart a paused room.
- `static/app/text/collaboration.js`, `sharing.js`, `collaboration.css`: live shared
  turns, invitation acceptance, host controls and the unified sharing surface.
- `session_folders.py`, `static/app/text/folders.js`, `folders.css`: private
  conversation filing, folder management and independently paged sidebar lists.
  Filing never shares AI context.
- `static/app/text/debate.js`: setup, composer, streaming and conversation state.
- `static/app/text/navigation.js`: in-document workspace routing, latest-request
  guards and per-conversation reading positions.
- `static/app/text/workspace.js`, `account.js`, `attachments.js`: sidebar,
  dialogs, account interactions and file controls.
- `templates/emails/`: shared verification and invitation email layouts.
- `tests/`: temporary databases and mocked network transports; frontend
  behavioral checks use Node's test runner.
- `docs/product-validation.md`: completed checks and remaining real-user trials.
- `deploy/gunicorn.conf.py`, `scripts/deploy_from_git.sh`: startup defaults and
  deployment validation, backup, rollback and readiness checks.

`var/` and untracked `design/` files are local artifacts, excluded from uploads.
The legacy discussion generation routes are retired; their saved records remain
readable. Historical external-tool fixtures are optional and skipped if absent.
