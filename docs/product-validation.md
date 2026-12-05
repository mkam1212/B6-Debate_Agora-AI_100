# Product validation before public launch

The initial use case is a real decision with competing priorities: help someone discover a missed consideration, understand a trade-off, or identify a small next test. Product, Work and Life remain examples of this same job.

## Observe 5–8 representative people

Ask each person to bring a real, non-sensitive decision. Do not demonstrate the interface first. Observe the first useful contribution, confusion during sign-in/start, whether they need persona editing, and what they do when credits end. Ask them to state what they learned and what they would do next. Record their words with permission rather than interpreting time spent as success.

A successful session should provide a concrete new consideration, distinguish evidence from assumptions, and leave the person with an understandable next step or a narrower unresolved question. More messages, forced disagreement and unanimous agents are not success criteria.

## Release checks

- Home → sign-in → generated agents → streamed conversation, without a second topic submission; Customize agents first still opens setup.
- Ask a practical choice (free workshop vs small fee), an opinion (meeting frequency), and a factual lookup. Roles should address the same actual claim through different stakes, acknowledge uncertainty, and update when the user corrects a premise.
- At three saved AI replies, a checkpoint becomes available without stopping the conversation. Open Summary while another reply is running, reload, and verify the saved outcome and its stale state.
- Use a separate signed-in browser with no local storage. Its history should load from the account; another account must not see it. Rename must not rewrite the opening question. Archive, restore and delete should have predictable results.
- Open a viewing link as a guest. Confirm no composer, agent editing, pause/resume, generation, quota use or draft visibility. Revoke/replace the link and confirm both conversation and attachment access stop.
- Verify zero-credit reading, referral +100 each once, a pending credit request, operator-only review, and a repeated approval producing no second grant.
- Exercise mobile 390×844 and desktop, keyboard-only use, reduced motion, upload/model failures, long names/titles and empty search.

## Remaining real-world evidence

A synthetic transcript cannot establish that real people make better decisions or return to the product. Run these trials and review optional Summary feedback before expanding scope or making outcome claims.


## Verification recorded on 2026-10-21

- 221 related Python checks and 40 frontend checks passed, including account boundaries, cross-browser history, share rotation/revocation, attachment visibility, legacy private copies, summary persistence, credit review and duplicate grants.
- An isolated real-provider session completed four AI turns and a summary. The user corrected a funding assumption midway; later turns and the summary retained that correction and left costs/demand unresolved. Main-account credit was not used.
- Browser checks covered direct start from a suggested question, optional role setup, guest view-only reading, an allowance request and operator approval, plus desktop/mobile layout.
- The repository-wide discovery run also found preexisting missing scaffolding/deployment/fixture files and local-socket sandbox restrictions. Its no-Node structural checker misreads existing JavaScript regular expressions. These are not reported as a fully passing repository suite; the changed JavaScript passed Node syntax and behavioral checks.
- User interviews and actual decision outcomes remain to be gathered; the test transcript is not a substitute for them.

## Follow-up refinement, 2026-10-21

- Default three-agent rounds now use an opening, focused exchange, and three distinct closing turns, with a nine-reply limit. The closing marker is saved with the final reply, so refreshing cannot silently restart a completed round. New input or explicit Resume starts a new round. Other group sizes stay within 6–12 replies.
- The coordinator includes the complete current round and restricts candidates to prevent consecutive automatic turns from one speaker and repeated closing statements. Explicit user mentions remain authoritative. Reply streaming still uses a single participant model stream, with no post-generation rewrite or duplicated completion.
- Two isolated real-provider rounds on AI in creative work completed nine replies and persisted summaries. The final run selected Maya, Owen and Nina without consecutive repeats, challenged consent/copying/replacement distinctions, and recorded specific concessions. No main-account credit was spent. These samples show improved interaction, not a guarantee that every discussion reaches a sound outcome.
- Browser checks confirmed automatic summary opening, a saved zero-credit pause after the last reply, New debate during an active stream and from an unavailable session, account-only reviewer UI, and sign-out removing the conversation and Recent in both open test tabs. Desktop and 390×844 mobile layouts were checked.
- Credit-review authorization is restricted to the designated school email even when a stale database grant exists for another account. The local preview database retains only the designated reviewer grant.
- Usage and invite empty states are shorter; the credit explanation and early-access review copy are removed. Customize agents is now a quiet action inside the composer; feedback and allowance requests use text actions. The summary avatar stack is larger and properly overlaps, and recovery content and its retry action are centered together.

- Final related checks: 229 Python tests and 40 frontend tests passed (269 total). Node syntax checks and whitespace validation passed. The previously documented repository-wide baseline issues remain separate.

## Allowance and icon update, 2026-10-21

- New verified registrations receive 50 replies. Each successful verified invitation adds 100 replies to the inviter and invitee, once. Existing ledger entries retain their original amounts.
- The designated reviewer can edit a request's grant before approval (1–1000 replies, initially 50). Server validation rejects non-integers and out-of-range amounts. Approval remains account-restricted, transactional, and idempotent.
- Customize agents now uses a person/edit SVG in both states, with blue icon color and a light blue selection treatment when on. The accessible toggle state and optional pre-debate setup behavior are retained.
- The starter-allowance sentence has been removed from registration.

- This update passed 231 related Python tests and 40 frontend tests. An isolated browser approval granted 137 replies exactly, retained the second request’s edited amount, and declined that second request without a grant. Both icon states and the registration copy were visually checked.

## Durable delivery and repository packaging, 2026-10-21

- Registered email addresses are skipped before invitation delivery, including retries. A mixed batch sends only to eligible recipients and reports skipped addresses in the form.
- Reply content, closing/pause state and usage commit atomically before acknowledgement. Lost completion events can recover the saved reply. Late draft saves preserve paid replies; unrelated edits from other tabs still conflict. Partial failures refund the unused hold. Legacy run/continue endpoints return 410, retaining saved-history access.
- Explicitly removed unreferenced uploads are discarded after the draft save. Attachment links track current messages, queues and drafts. Abandoned unlinked uploads expire after a 24-hour grace period; saved references are retained.
- Isolated browser checks verified mixed-batch invitations, streaming while typing, manual pause, refresh recovery and removing an attachment without losing the text draft. Delivery was mocked and no main-account credits were used.
- The final feature regression passed 251 Python checks and 40 frontend checks. Repository packaging adds safe environment examples, threaded Gunicorn startup settings, focused code-map documentation and runtime/artifact exclusions.
- Full repository validation passed: 313 Python checks ran with two explicit skips for unavailable optional historical tools/fixtures, plus 40 frontend checks. JavaScript now uses Node's actual parser rather than the previous structural checker that misread valid regular expressions. No production deployment or real-user outcome validation is implied by this upload.

## Conversation organization and mobile refinement, 2026-10-23

- Both Add agent entry points use the same editor. Question-tailored templates preserve edits made while generation is pending, ignore responses after closing, and consider existing participants when suggesting a new perspective.
- Private folders support creation, renaming, moving conversations and removal without deleting conversations. Folder membership does not alter conversation revisions, reply delivery, sharing or AI context. Ordering follows conversation creation time, with independent pagination for each list.
- Workspace navigation changes conversations without reloading the document, retains drafts and reading positions, and rejects stale asynchronous responses after navigation or sign-out.
- Desktop and mobile checks covered long folder names, compact selection pills, interrupted expand/collapse animations, reduced motion, narrower drawers and a bounded folder control in the composer. Mention selection uses the established solid blue treatment.
- Release validation passed: 323 Python tests ran with two explicit skips for unavailable optional historical tools/fixtures; all 75 frontend tests passed. Tests use temporary databases and mocked providers, without real-user credits or email delivery.
- Database migration 16 adds private folders and nullable conversation membership. Its regression test upgrades a version-15 database while preserving existing conversation drafts.
- Web-tool tests explicitly select a mocked model, retaining the production checkout's test-isolation fix without depending on local provider configuration.

## Multiplayer local integration, 2026-10-23

- The approved sharing surface uses the existing Account tabs, Invite friends input, native icons and compact confirmation controls. Enter sends prompts, chat messages and invitation forms; Shift+Enter and IME composition retain their native behavior. The compact native conversation-style picker has fixed typography and equal vertical spacing. Phone drawers are opaque, and sidebar benefit rows are compact on both screen sizes.
- Conversation invitations are separate from referral rewards. They support existing verified accounts and registration followed by email verification. Signed, recipient-bound links expire after seven days; cancellation, leaving and removal invalidate old invitations. Failed email delivery retains a copyable invitation link; retries reuse the persisted email payload and provider idempotency key. Sending invitations requires the configured public origin.
- The host alone manages invitations, agents and view-only links. Members can send messages, trigger host-funded AI replies, view accepted participants and leave. Explicit viewing URLs remain read-only even for signed-in members and never expose private drafts, member management or controller information.
- Shared human turns are appended under a database transaction with per-person idempotency keys. Whole-snapshot saves cannot replace the shared transcript or spoof authors. Concurrent sends retain both messages; an ordinary new human turn does not erase a reply already streaming. Inviting people during a solo reply preserves that delivery and its original payer. Self, other people and agents use the same avatar, name, body and action layout; only agents have the .ai suffix.
- All shared AI replies charge the host, regardless of who sent a message, mentioned an agent or resumed the conversation. Members can participate with zero personal credits. Reservations fix the host account before model work and separately retain the requester for authorization and cancellation. Failed work refunds the host; successful replies and host charges commit together. Removing or leaving cancels that requester's unfinished work and refunds its original payer. Host allowance exhaustion pauses the room; members' personal allowances cannot pause it or become a fallback payer. Human messages remain free.
- Solo and shared discussions continue beyond five replies without an inline continuation card or a fixed message-count stop. Periodic reflection and background summaries do not interrupt speaking. Manual pause, account limits and conversation capacity remain effective. Historical round-end markers do not force an otherwise running conversation to stop after restoration.
- The mention menu includes accepted people and agents, excluding pending invitees and the current person. A .ai suffix distinguishes an agent from a person with the same name. Mentioning a person saves the human message immediately, cancels unfinished AI work and refunds its hold. A separate small LLM call decides whether to let humans talk or resume with one relevant agent. Human chat and this decision do not use reply credits; only completed AI replies charge the host. The existing Resume control or a new ordinary/agent-directed message can bring agents back. Summaries update in the background without opening an interrupting modal.
- An active controller's visible browser continues the discussion through the existing model coordinator, streaming adapter, web tools and summary flow; the host remains the payer even when another member drives the replies. Other members follow revision-aware polling and the persisted live partial; an expired browser lease requires explicit Resume. Model requests are driven by an active participant’s browser, without a separate background worker.
- Accepted conversations are filed into a personal Invited folder. Filing, archiving and drafts are independent for each member; removing a folder preserves membership and messages. Unsent attachments remain private and are retained without becoming visible to the host. Three avatar slots put joined people first by server-recorded join time, then agents; solo rooms show the first three agents.
- Migrations 17–19 upgrade private-folder databases without changing conversation text, folders, drafts or wallet balances. Migration 18 records each reply request's actor separately from its payer and backfills earlier reservations without rewriting their financial history. Migration 19 persists per-message turn decisions to prevent duplicate model work. No production database migration or deployment has been performed.
- Regression checks cover registered/unregistered invitations, wrong accounts, revoked/expired links, access restrictions, private drafts and attachments, per-person filing, concurrent and duplicate sends, failed/completed reply accounting, removal during streaming, rejoining, invitation during generation, old asynchronous responses and lightweight polling without blank history rows.
- Host-funded continuous discussion is covered by zero-credit member participation, completion beyond five turns, manual resume, host-quota exhaustion, failed-work refunds, requester removal/leave, migration preservation and historical-marker restoration tests. Full `make validate` passes with 347 Python tests (two optional historical-tool skips) and 84 frontend tests; JavaScript syntax and whitespace checks pass.
- Local browser checks use two independent synthetic accounts with temporary SQLite data and mocked AI/mail. They cover joining, live membership changes, message synchronization, payer balances, phone Invited/Move to, opaque drawers, avatar order, native picker dimensions and equal spacing. Live email delivery and real-provider multiplayer behavior still need a controlled deployment trial; no real-user credits or emails were used for these checks.

## Human-mention turn decisions, 2026-10-23

- The shared conversation's active browser resolves a pending human-mention decision through the existing configured LLM. The model receives only the topic, up to eight visible turns, the human recipient's name and a bounded agent directory; no private drafts, account emails or wallet details. It returns strict wait/reply JSON and, for reply, a saved agent ID. It does not generate a hidden chat reply or replace the existing streaming/web-tool pipeline.
- Personal exchanges and requests to let humans speak should wait; requests for AI/group assistance can resume continuous discussion. Unavailable providers, malformed decisions, unknown speakers and abandoned requests default to waiting without a retry loop or continuation card. This is a model policy to evaluate with real exchanges, rather than a guarantee of perfect turn-taking.
- The human message is acknowledged before model work. Decisions are claimed once in SQLite, and no network call holds the write transaction. New messages, manual pause/resume, agent edits and membership removal/leave supersede pending work. Completion checks the current message, room epoch, controller lease, membership and host wallet again before allowing AI to speak. Late frontend responses cannot overwrite a newer pause or another conversation.
- Targeted mocked checks cover wait/reply, duplicate requests, unavailable/invalid output, host-funded completion, zero-credit members, refunding the final held credit, allowance changes during judgement, concurrent writes, explicit pause, newer messages, access revocation and abandoned work. Desktop browser checks verify immediate message display, waiting without credit use, and automatic resumption with the selected agent. Real-provider decision quality has not been measured by these fixture checks.
- Full `make validate` passes: 356 Python tests ran with two optional historical-tool skips, and all 87 frontend tests passed. JavaScript syntax and whitespace checks pass. All new checks use temporary databases and mocked providers; this change remains local and undeployed.

## Real-provider human-mention check, 2026-10-23

- At the user's explicit request, an isolated runner used the configured `gpt-6-luna` provider through the production message, decision and streamed-reply endpoints. Accounts and SQLite data were disposable, mail was disabled, and no real account wallets were accessed. External web tools were disabled because the scenarios supplied their own workshop budget and attendance assumptions. Live probes and raw synthetic transcripts remain in ignored `design/multiplayer-integration/live-check/`, outside the mocked regression suite and repository uploads.
- Initial repeated runs exposed an occasional interruption after a plain human-directed “thoughts?”, plus missed polite AI requests and short confirmations. The decision prompt now explicitly distinguishes the human addressee, polite requests for agent help, and acceptance of an earlier AI handoff. Current human input is sent separately as `latestHumanMessage`; up to seven preceding turns are supplied as history. A past request to wait cannot outweigh a newer explicit handoff, while an actual manual pause still supersedes the pending server decision.
- The final context/prompt version covered 24 distinct English/Chinese cases and three four-turn human exchanges. Across the main run and the supplementary retry, all 37 valid model decisions matched the predeclared labels. These included ordinary questions, logistics, disagreements, quoted instructions, asking humans to finish, polite AI requests and identical short confirmations with different preceding context. One API connection failure was recorded separately, rather than credited as a correct wait; the failed request stayed quiet and spent no reply credit. The failed case was then successfully checked twice.
- All six actual AI replies streamed with multiple delta events, produced durable completion receipts, and were saved to the temporary conversation. The synthetic host wallet went from 50 to 44; the participating member stayed at zero. The agent chosen by the gate spoke first, later agents addressed an earlier agent's actual claim, and a later human-only exchange stopped further automatic requests.
- Decision latency for successful final-version gate calls had a median of about 0.9 seconds, excluding browser polling. These are small synthetic examples, not a guarantee of production accuracy or availability. There remains a separate answer-quality issue: one budget reply recommended free entry while treating the $150 budget as required, without explaining where that funding would come from. Turn-taking success does not establish the correctness of the debate's conclusions.
- Final mocked `make validate` passed again: 356 Python checks ran (two optional historical-tool skips), all 87 frontend checks passed, and JavaScript syntax/whitespace checks passed. No production deployment, database change, email delivery or real-user credit use was performed.

## Conversational debate voice, initial pass, 2026-10-23

- This initial pass emphasized challenging a specific weak assumption or consequence, defending a position under pressure, and acknowledging a concession. It reserved names for ambiguity or an earlier speaker; the subsequent group-chat refinement below replaces that overly restrictive policy. Routine name-led praise, compulsory both-sides recaps and formal mini-essays were discouraged. Light, relevant wit was allowed without required jokes, and sensitive topics retained a considerate tone.
- Speaker coordination, opening/reflection guidance, newly generated personas and web-assisted replies use the same direction. Profiles can have distinct spoken voices without preset pro/con positions. A short server-owned delivery guide is supplied to the actual reply model, alongside the selected speaker and source directory. JSON and SSE regression checks inspect the real SDK request so a guide passed only to the coordinator cannot falsely satisfy the check.
- Recognized app-generated Conversation style footers are refreshed for inference. Older Balanced wording no longer forces every turn back into a pros-and-cons recap. The persisted profile and the person's substantive custom instructions remain unchanged; the JSON/SSE regression verifies this preservation. Balanced, Exploratory, Challenging and Concise retain their separate purposes.
- The user-authorized real-provider comparison used identical saved personas, including old style footers, on creative-work disclosure, a constrained workshop budget and a Chinese social question. Name-led openings fell from 11 of 14 baseline replies to zero of 14 comparable final replies. Mean English length for the comparable cases fell from 41.7 to 32.8 words. Two additional sensitive-topic replies stayed considerate, and four replies with newly generated Chinese-topic roles also completed without name-led openings.
- The final 20 real replies streamed and saved successfully. One Chinese exchange used the image of a phone custodian on duty; the next speakers debated whether a shared rule merely shifts the policing burden. The budget exchange kept the unfunded $150 requirement explicit instead of assuming a free event could meet it. These are small, subjective voice checks rather than a guarantee that every turn will be witty, concise or logically sound. One automatic coordinator decision failed output validation and used the established deterministic fallback; the actual reply still streamed normally.
- Full mocked validation passed: 356 Python tests ran with two optional historical-tool skips, all 87 frontend tests passed, and JavaScript syntax/whitespace checks passed. Live probes used temporary databases and synthetic wallets, with mail and web tools disabled. Read-only native-app samples are served separately on local port 8019 with no configured model key. Nothing was deployed or pushed.

## Group-chat voice refinement, 2026-10-23

- The user's review found the initial pass too formal and anonymous. Direct address is now welcome as a personal reaction, including when the addressee is obvious; names are neither required on each turn nor restricted to disambiguation. Coordination and reply guidance allow answers, genuine agreement, callbacks, questions and objections, rather than requiring a fresh rebuttal. A reasonable answer should not trigger moving the goalposts.
- Delivery targets one small spoken contribution, usually 10–25 English words or 20–50 Chinese characters. Short examples illustrate direct address, playful reactions and acceptance without prescribing a joke or a name schedule. Saved profile content, fact provenance, streaming and payer rules remain intact. Generated personas and web-assisted reply instructions follow the same direction; existing app-owned style footers receive the revised canonical guidance at inference time.
- After an initial tuning run, the final prompt version produced 20 real streamed replies across creative-work disclosure, the constrained workshop budget, a Chinese gathering/phone discussion and a sensitive bereavement example. Another six replies used newly generated personas on a Chinese group-ordering question. All 26 replies streamed multiple deltas and were durably saved in disposable databases; their reports match the final prompt source hashes. Synthetic wallets went from 50 to 30 and from 50 to 44 respectively. No real-user credits or emails were used, and web tools were disabled for these supplied scenarios.
- On comparable English cases, mean length fell from the initial pass's 32.8 to 22.4 words. The phone sample fell from 60 to 36.9 Chinese characters per reply. Fourteen of the 20 main replies and three of the six new-persona replies mentioned another participant; there were also unnamed reactions and agreement instead of automatic opposition. The Chinese phone exchange included playful comparisons to a phone inspection and needing permission to take a photo. Budget turns preserved the conditional $5 × 30 = $150 requirement; the sensitive sample stayed considerate. These are small subjective samples: some professional-topic wording and repeated agreement still appear, and the checks do not establish consistently witty dialogue or eliminate model errors.
- Full `make validate` passed: 356 Python tests ran (two optional historical skips), all 87 frontend tests passed, and JavaScript syntax/whitespace checks passed. Existing prompt-contract assertions were updated for the new length and conversational turn types. The native read-only local preview on port 8019 shows actual final-version generated messages. No deployment or GitHub push was performed.

## Reasoned disagreement refinement, 2026-10-23

- User review found the previous group-chat pass too quick to agree and prone to repeating an approval phrase. The approval examples and generic-acceptance guidance were removed. Coordination now follows an actual unanswered reason and gives its proponent a chance to answer; a shared fact or small clarification does not settle a different value judgment. Replies preserve their own stated view until its reason is answered, distinguish partial agreement from endorsing the whole proposal, and retire genuinely answered objections. The reply and coordinator also preserve the opponent's stated exceptions instead of attacking a stronger restriction than was proposed.
- Periodic closing phases remain non-interrupting reflection checkpoints, but explicitly do not schedule a concession. They can sustain an unresolved disagreement. Persona generation now requests a distinct dominant criterion for each role and a lesser cost it would tolerate to protect that priority, while keeping recommendations open to evidence. This addresses fresh profiles that all repeated similar fairness-and-practicality checklists. There is no forced pro/con assignment, extra model layer, reply rewrite or new stop condition.
- An initial live run found the shared-priority problem and motivated the persona refinement. The final source version produced eight actual phone-discussion turns and six actual group-ordering turns with freshly generated personas, both from empty histories. It separately produced ten actual replies in five predeclared fixture scenarios: an unanswered objection at a reflection checkpoint, user-confirmed funding, an unconfirmed agent funding claim, a user-settled decision and an explicit clarification that photography needs no permission. The scenario histories were authored fixtures, not generated evidence; only their ten new streamed replies count toward the total of 24. All reports match final prompt source hashes, all replies streamed multiple deltas and saved durably, and synthetic balances were 42, 44 and 40 from separate starting balances of 50. No real-user wallet or email was used; web tools were disabled.
- Manual review: the phone conversation sustained the difference between prior agreement and informal reminders through turns 4–8, including reflection, instead of switching to a chorus of acceptance. The new-persona conversation retained a disagreement about who should cover a separate order's fee. The targeted first replies kept an unanswered objection alive, accepted genuinely confirmed funding, declined to treat an agent claim as payment confirmation, followed the settled welcome-notice request and respected the no-permission clarification. No final reply used the previous repeated Chinese approval catchphrase. Mean Chinese character counts were 44 for phones, 49.7 for new-persona ordering and 39.9 for fixture continuations; some individual replies exceeded the soft length target.
- These small synthetic checks establish examples, not a guarantee of sound or lively debate. Some replies still use agreement prefaces, and longer runs can repeat a reason or sound explanatory. Generic agreement frequency alone is not a quality metric: a reasoned change of view is desirable, and a resolved objection must not be revived merely to prolong an argument. Native read-only previews on local port 8019 contain the two conversations generated from empty histories, not the authored fixture scenarios.
- Final `make validate` passed: 356 Python tests ran with two optional historical skips, all 87 frontend checks passed, and JavaScript syntax/whitespace checks passed. No deployment, production data change or GitHub push was performed.

## Frozen-version English endurance checks, 2026-10-23

- At the user's request, the current prompt and product code were held fixed while real `gpt-6-luna` conversations ran on four new English topics. Each used genuinely generated personas and an initially empty transcript: remote design reviews (12 replies), workshop fees (12), cabin booking (12), and a limited product preview (7). Rubrics for substantive interaction, semantic stalls, phantom disagreement, persuasion and supplied constraints were saved before generation. Work and budget received predefined user clarifications after reply 6; release received a settled decision and a two-sentence-note request after reply 6. These are fictional test inputs, not claims about real people or businesses.
- All 43 actual replies streamed multiple deltas and saved exactly once. All four reports match the same frozen prompt source hashes. Each case used its own temporary SQLite database, synthetic account and wallet; remaining balances were 38, 38, 38 and 43 from starting balances of 50. Mail and web tools were disabled. No failed provider output was counted as a successful reply. One trip coordinator result failed focus validation and used the existing deterministic fallback; the reply still completed. Raw transcripts and assistant review annotations remain in ignored `design/multiplayer-integration/live-check/english-endurance-*.json` files.
- Remote-work findings: the supplied facts led to legitimate early convergence on online review plus optional coworking. The issue is continuing afterward: turns 4–6 repeat the no-known-benefit / three-hour-commute reason, and turns 10–12 repeat it again after the user clarification. The model respected equal remote decision rights and did not invent an attendance penalty.
- Workshop findings: before funding, access and viability had a real conditional disagreement. After the user confirmed the full $150 payment, the funding objection was correctly retired. Turns 7–9 let each participant respond to that fact, but turns 10–12 add no substantive development beyond the same free-entry conclusion. Ellie also describes the funding gap as her prior reason to charge despite having advocated conditional free entry / cost reduction; this is an imprecise account of her own earlier position.
- Cabin findings: the refund cutoff and three-person budget shortfall were recognized, but the exchange cycles around the same risk. Maya's turn 7 says the answer changes her advice although she already advised waiting in turns 1 and 4. More clearly, Ben says “I'd wait too” at turn 10, and Maya replies “Ben, no” while advocating the same choice at turn 11. That is a misdirected rebuttal, not a meaningful difference in priorities. Turn 8 reached 51 words against the soft 10–25-word target.
- Product-preview findings: turns 1–6 sustain a substantive disagreement about learning quickly versus the perceived trust cost of a cosmetic reset. The speakers distinguish that perception from a proven data-loss or access failure. After the user's decision, the dissenting speaker writes the requested two-sentence tester note without reopening the release debate. This sample did not show the phantom-opposition failure found in the trip case.
- The frozen-version result is mixed, rather than a blanket voice-quality pass: longer conversations can stall, claim a change of view that did not occur, or rebut someone already agreeing. A useful follow-up is a deliberate no-new-contribution outcome in coordination and a check of the addressee's current stance before rebuttal; no such new product behavior was implemented during this test-only round. The native read-only preview includes all four full English transcripts, with the scripted user updates in their original positions. No product logic was edited, no production data changed, and nothing was deployed or pushed. The prior full mocked validation remains the check for this unchanged product source; this round added live tests and review evidence only.

## Stateful discussion director and spoken delivery, local, 2026-10-24

- Migration 20 adds a per-session director ledger and reservation generation. The shared director proposes a typed action and one grounded turn plan; the speaking stage streams that contribution using the selected role's voice. Source IDs and author ownership are constrained by the provider schema and validated again locally. The server attaches source text rather than asking the model to transcribe quotations. Historical role instructions, attachment isolation and existing web/citation tools remain in place.
- The ledger records actual speaker positions, open/resolved/uncertain issues, completed semantic contributions and unanswered direct challenges. A changed stance requires a new statement from its actual speaker. The same recommendation cannot be labeled an opposing choice. Repeated reasoning can answer a new direct challenge once; repeating it again without a new challenge is blocked. Exhausted plans can take one bounded conclusion-only pass instead of generating another paid message. This enforces references and turn relationships; it does not prove every semantic interpretation correct.
- Natural completion saves a summary, refunds the pending reply hold and emits a `settled` receipt. It appends no charged reply and does not set manual pause. Open issues or conflicting recorded choices produce a conservative unresolved completion rather than forced consensus. A copied spoken artifact can get an isolated recap refinement. New human input, including a queued composer message, reopens discussion. A pending queued message cannot run against old context. State and summaries survive reload and a lost terminal receipt can be recovered without retrying speech.
- Manual control generations, room epochs, active membership and current history are checked before saving a decision. The current speaker is selected before `start`; the UI uses a neutral preparation placeholder until then. A human message arriving during a streamed question cannot cause that old question to quiet the changed room. Host-funded transactional charging and durable streaming are preserved; no five-reply cutoff or mandatory continuation card was added.
- Normal startup enables the director. Older mocked provider fixtures use the legacy request contract unless they explicitly opt in with `DEBATE_DIRECTOR_ENABLED=True`; the dedicated director suite and all live probes explicitly enable it. Invalid plans have bounded repair and fail closed with refunds rather than selecting an arbitrary speaker.
- Retained real-provider records cover five English scenarios: remote review, workshop funding, cabin booking, a preview release and dinner choice. Across the retained records, 22 actual replies streamed multiple deltas and saved exactly once; synthetic balances from 50 ended at 45, 44, 48, 44 and 47 respectively. Discussion phases ended naturally, and confirmed sponsorship/user decisions were introduced after an earlier completion when necessary. Reports come from successive iterations, not one frozen head-to-head benchmark. All earlier failed trials remain in ignored `design/multiplayer-integration/live-check/` files.
- Quality is mixed: some turns are still formal or longer than the desired spoken rhythm, and some opening reasons overlap. The cabin record incorrectly describes the interval between seven days and three days before travel as three days; it is four. This is retained as an observed reasoning failure, not counted as a quality pass. The director architecture reduces control and attribution errors but does not eliminate model factual errors or guarantee humor. The release record preserves a genuine trust-versus-early-feedback disagreement; its user-requested tester note is fulfilled without reopening the settled release decision.
- Same-plan short delivery probes compared the configured `gpt-6-luna` with `gpt-6-sol`. Both sometimes remained formal; the samples did not justify changing production model configuration. A shorter speaking context and illustrative spoken rhythm are used without rewriting already streamed speech or inserting canned jokes.
- Native browser verification uses local port 8020, an isolated temporary database, synthetic account and disabled email. An actual new message saying the color bug was fixed reopened the completed release conversation without Continue; Ethan withdrew his earlier delay recommendation, then the room ended again. Only that completed reply reduced the synthetic allowance, from 12 to 11. Browser testing found and fixed an old-quiet-status response to queued user input; an API regression now covers it. Earlier port 8019 comparison records remain separate. No production database was migrated, and nothing was deployed or pushed.
- Final mocked `make validate`: 386 Python checks ran with two optional historical-fixture skips; all 92 frontend checks passed, together with JavaScript syntax checks. Coverage includes pending-message reopening, new queued input during planning, durable outcome recovery, last-credit conclusion refunds, member removal, host charging, source-owned stance updates, actual challenge defenses and artifact recap refinement. The local preview's continuation receipt contains one completed reservation and one refunded conclusion hold.


## Persistent personal speaking profiles, local, 2026-10-24

- Generated roles now have a separate bounded `voice` with a concrete speaking manner and two small examples. Strict provider schemas require it for normal director-enabled generation. The three-person and single-agent paths preserve it through frontend normalization, editor races, snapshot validation, save and reload. The existing agent editor exposes a quiet Voice field. Changing its description drops the old examples; clearing it restores legacy profile behavior. Existing conversations and historical speech are not rewritten.
- Role priorities are shorter and reusable; speaking habits are no longer buried after an analytical checklist. The selected actor receives its own voice and an everyday turn task, without internal issue/point/choice keys. Other roles' voice examples are not copied into that actor's instructions. After the first answer, the next unrequested plan's provider schema targets actual peer speech rather than the opening again. New human input and explicit agent requests remain answerable directly. Source attribution, attachments, real web citations and the durable stream are preserved.
- Optional `DEBATE_ROLE_MODEL` and `DEBATE_SPEAKER_MODEL` settings separate profile generation and speech from the shared director model. Empty values inherit the existing configured model. JSON, plain streaming, web-assisted speech and tool-outage fallback honor the appropriate override without mutating global client/model settings. Non-reasoning GPT-4.1 requests omit unsupported effort parameters. Mocked test applications do not inherit a developer's local stage experiments unless explicitly configured.
- Same-context probes compared `gpt-6-luna`, `gpt-4.1` and `gpt-6.1-sol`. Follow-up whole conversations found that GPT-4.1 could still produce 40–50-word turns; it was not selected for the local preview. Local role generation and speech use `gpt-6.1-sol`, while coordination retains the configured model. This is local configuration only; production configuration was not changed. These are small empirical comparisons, not a general model ranking.
- Three retained final conversations cover office attendance, roommate dishes and Chinese dinner organizing. All 12 replies emitted multiple deltas, saved exactly once and used exactly 12 synthetic credits across three disposable wallets. English turns were 16–21 words. The Chinese playful role opened with ““顺手”怎么总顺到同一个人头上？” and the serious role challenged mandatory rotation; the group differentiated voluntary responsibility from compulsory chores. No presenter labels, numbered reports or `Update:` prefixes appeared. Some English wording still sounds polished, and humorous examples do not guarantee a joke in every message. No forced opposition or fabricated experience was required. Earlier less successful records are retained under ignored design files.
- Native UI checks on local port 8020 confirmed saved Voice values in Edit agent. A normal Chinese message about nobody volunteering reopened the completed conversation without Resume, streamed a reply from the actual selected speaker and settled again; the synthetic wallet changed from 12 to 11. The old preview's `Update:` was a scripted human test message; the fresh preview uses ordinary prompts and messages. Email and web search are disabled for these finite voice probes, so they do not establish live web-search quality. Mocked adapter tests cover voice/model preservation through real-tool and outage request paths. No real user credits or emails were used, and nothing was deployed or pushed.
- Final `make validate`: 396 Python checks ran successfully (two optional historical-fixture skips); all 97 frontend checks and JavaScript syntax checks passed. The checks include generated-voice validation, selected-speaker request isolation, save/reload and account boundaries, single-agent context, editing during generation, stale/fallback template voices, stage model routing, real-tool request adaptation and outage fallback.


## Frozen-source English voice endurance study, local, 2026-10-24

- Tested four fresh English topics with real providers: weekend itinerary, TV spoilers, workplace idea credit and a friend cancelling plans. Profile generation and speech used `gpt-6.1-sol`; coordination used the existing configured `gpt-6-luna`. The Python product-source hashes were identical throughout all eight records. Initial profiles were generated afresh, while three further pressure checks restored the exact same profiles, saved messages and director ledger in a new disposable database. One targeted user mention sampled a previously less-heard role. These are test inputs, not rewritten AI replies.
- The three completed topics have two ordinary discussion phases plus one additional targeted follow-up. Across all records, 19 actual replies streamed multiple deltas and saved exactly once, spending 19 synthetic credits in total. Replies were 17–22 English words (median 19). Failed planning attempts did not spend credits. Every saved Voice remained unchanged across reload. No real user credits or emails were used. Web tools were disabled, so this study does not verify live search.
- Voice quality remains mixed. The travel role's “you’re away, not on shift” fits the topic naturally; Inez later distinguishes equal say from equal phone calls when the group says the planner enjoys booking. However, Mara and Ben's later turns both use “I’d reserve …” followed by a short explanation. The workplace case contains an actual public-versus-private disagreement and accepts the later public correction, but Mira and Tess still sound similar. In the cancellation case, the playful speaker answers a harder emotional follow-up without a glib joke; several turns remain generic compact advice. Nina has only one observed reply there, so consistency for every individual is not established. Distinct priorities must not be counted as proof of distinct voices. No forced humor was apparent in these retained samples, which is a limited qualitative observation.
- The spoiler topic failed twice with different generated casts, each after one completed reply. A numeric-leading choice such as `48_hour_unmarked_window` fails the current semantic-key validator. The bounded repair repeats that key. The first record returned one HTTP 503; the second also retried once and returned two. Both records, the failed plans and refunded holds are retained. The spoiler case is not counted as a successful multi-turn voice test. No product repair was made during this frozen study.
- Three full native read-only previews are on local port 8021. Port 8020 and its existing test conversations were left running. The full unedited records and qualitative review remain under ignored `design/multiplayer-integration/live-check/`; no credentials, production data or preview data were uploaded. `make validate` again ran 396 Python checks successfully (two optional historical-fixture skips), with all 97 frontend checks and JavaScript syntax checks passing. Those checks establish regressions and accounting behavior, not voice quality or the correctness of every live plan. Nothing was deployed or pushed.


## Default blue signup avatars and simpler swatches, local, 2026-10-24

- Registration now asks for name, email and password only. Newly verified accounts start with the shared blue default, including older clients that submit a valid different color or have an older pending challenge. Invalid legacy color payloads remain rejected. Account settings still saves a selected color, and custom profile colors survive sign-in and name-only edits. Existing accounts are not recolored.
- The shared account/AI color picker uses the check inside the swatch for selection, with no selected outer circle. Keyboard focus is indicated inside the swatch. The native registration, Account settings and Edit agent surfaces were visually checked using the existing disposable previews; no real registration email or user credit was used.
- Targeted account checks and avatar frontend checks passed. Final `make validate` ran 396 Python checks successfully with two optional historical-fixture skips; all 97 frontend checks and JavaScript syntax checks passed. Nothing was deployed or pushed.

## Share surface refinement, local, 2026-10-24

- Share now reuses the existing blue Usage/Invite banner asset, quiet surface and 14px corner radius. A shorter header contains the conversation title with single-line truncation. Compact body spacing retains the Account-style sliding tabs, inline email / Send field and name-only member list. The member-only People dialog shares this visual treatment without gaining invitation or viewing-link controls.
- Viewing-link status, generated-link field, copy action and footer have consistent compact spacing. Responsive rules reduce padding on narrow screens and keep long titles and URLs within the dialog. Desktop People, View only and generated-link states were visually verified in the native local preview with a disposable account. Actual phone-width visual verification was not performed in this round.
- Sharing/invitation permissions and action handlers remain unchanged. Targeted collaboration frontend checks and final `make validate` passed: 396 Python tests with two optional historical-fixture skips, all 97 frontend checks and JavaScript syntax checks. No real emails or credits were used; nothing was deployed or pushed.

## Release preparation, 2026-10-24

- Fixed the numeric-leading semantic-key rejection found by the frozen English study: labels such as `48_hour_unmarked_window` now retain their exact identity across ledger updates and repeat checks. Empty, unsafe and oversized keys remain rejected. This addresses the concrete validator failure; it does not establish that every live planning failure or voice-quality concern is resolved.
- Restored the existing older-viewing-link retirement control in the unified Share dialog. The 390px responsive check confirmed both Share tabs remain inside the viewport without horizontal overflow; the temporary viewport override was cleared afterward. Desktop visual checks and the previous synthetic collaboration checks remain applicable.
- Release validation passed with 398 Python tests (two optional historical skips), all 97 frontend checks and JavaScript syntax checks. Candidate files contain no credential-pattern matches, databases, logs or design-preview artifacts.

## Viewer-relative human messages, 2026-10-25

- Human messages use the signed-in account ID to determine their side: the viewer's own messages, avatar and actions are on the right; other people and AI remain on the left. Host status, reply payer and duplicate display names do not affect placement. Older private messages and the private pending-send queue retain the owner's right-side placement; unattributed viewing-link messages are not claimed by a viewer.
- Behavioral regression checks cover three account perspectives, duplicate names, old solo messages, anonymous/read-only viewers and pending-to-saved transitions. A paused conversation with two disposable accounts was checked in both host/member perspectives on desktop and at 390px phone width, including a message written before collaboration. No real-user credits, model calls or emails were used.
- Full `make validate` passed: 398 Python checks with two optional historical-fixture skips, all 100 frontend checks and JavaScript syntax checks. The frontend asset versions changed so existing clients receive the corrected rendering after reloading.

## Small personality avatars, local, 2026-10-28

- Added 12 local SVG characters extending the homepage trio. The existing role-generation request selects a validated `avatarId` alongside the voice; this adds no separate provider call. Newly generated groups prefer distinct faces. Old profiles receive a deterministic voice/seed-based fallback, while saved choices remain fixed when names, voices or ordering change. Human initials and viewer-relative message placement remain unchanged.
- Both agent editors expose the same compact avatar/color picker from the header avatar. Selection uses a quiet blue fill; outside clicks and Escape dismiss the picker. Shared setup saves preserve its open state, keyboard focus and reading position. The face is reused in the chat, role lists, mentions, participant stack and summary. Changing appearance does not change personality or voice.
- Native browser checks used a paused synthetic conversation on loopback port 8023. Desktop, 390px and 320px checks covered the two editors, color and face selection, outside-click/Escape behavior, save/reload and the mention list. At 320px the color row stays on one line. The preview has no real model or email access and uses disposable accounts and a temporary database. Its sample conversation is scripted, not a voice-quality evaluation.
- Mocked-provider and API checks cover selection within the existing generation call, invalid IDs/markup rejection, persistence and consistent owner/member/read-only payloads, and denial of member edits. Frontend regressions cover stable faces, human rendering, delayed generation after manual edits, and picker preservation during shared saves.
- Final `make validate` passed: 401 Python checks (two optional historical-fixture skips), all 106 frontend checks and JavaScript syntax checks. No new real-provider avatar-matching evaluation was performed. Nothing was pushed or deployed.

## Frozen-source real avatar selection study, local, 2026-10-28

- Called the current role-generation API with its configured `gpt-6.1-sol` model for eight independent English groups: weekend planning, roommate dishes, a friend cancelling plans, workplace credit, AI illustration and a student concert, plus fresh repeats of weekend planning and dishes. Two existing-group additions brought the total to 26 generated roles. All ten API requests succeeded, with ten application-level model calls and no format-repair call. Full provider text, accepted roles, completion metadata and source hashes are retained under ignored `design/agent-avatars/live-check/`. No product source or generation rule was changed during the study.
- The 24 initial roles used only five of twelve faces: `wry` 8, `calm` 6, `gentle` 6, `bold` 3 and `reflective` 1. The top three accounted for 20/24. Every group had three different faces, and the actual frontend assignment function changed none of the model's choices. Both repeated topics reproduced their first ordered avatar combination. Five of eight groups used the same unordered calm/wry/gentle trio. These are small-sample observations, not estimates of long-run probabilities.
- Qualitative inspection found sensible matches for dry comparisons (`wry`), unhurried empathetic questions (`gentle`) and blunt serious questioning (`bold`). `calm` was less specific: it was also assigned to short, direct, unsmoothed questioning, where the relaxed face can feel too soft. The study does not establish an objective match-accuracy score. Voice descriptions themselves repeatedly used short serious questions versus playful concrete comparisons; the same scaffolding/sandwich example occurred three times. The evidence suggests voice-generation concentration as well as avatar-selection concentration, without isolating their causal contributions.
- Given existing participant profiles and avatar IDs, the added travel role selected `reflective` and the added relationship role selected `curious`; both avoided the existing faces without frontend replacement. That demonstrates the addition path can use alternatives, not that it will reliably cover the whole library. No debate replies were generated, so this study evaluates generated profile/voice-to-avatar fit, not sustained conversational personality.
- Synthetic account allowance was unchanged. Mail and web tools were disabled; no real-user credits or emails were used. Product Python and frontend JavaScript hashes were unchanged from the start to the end of the run. The preceding full validation remains applicable to that same source. Nothing was pushed or deployed.
# Initial depth implementation — 2026-12-02 (superseded below)

- Open-ended discussion now uses server-side readiness checkpoints: an initial
  exchange needs at least six saved replies, up to three distinct voices, and
  two distinct challenge → targeted answer → challenger assessment cycles.
  The planning target is 8–12 useful replies, not a fixed stopping count.
  Follow-ups need their own shorter exchange; earlier discussion cannot satisfy
  its checkpoints. Direct factual tasks, explicit summary requests and already
  settled user decisions use a separate answer mode, locked until new user input.
- A tracked reply on another subject no longer counts as answering a challenge.
  Reassessing a new answer can reuse a reason once; repeating the same point into
  the room remains rejected. Early repeated plans get one bounded recovery toward
  missing examination, not an automatic summary. Failed planning still refunds
  the pending hold. Blocking questions can still wait for user input.
- Spoken delivery allows a claim plus its concrete reason (usually 25–55 English
  words) while preserving individual voices. Conclusion guidance asks which
  argument survived scrutiny, what changed and why, and what remains uncertain;
  it does not award a winner by agent agreement or invent a concession.
- School V4's existing request/stream contract is unchanged: eight mocked replies
  stream and persist once each, followed by the existing uncharged `settled`
  receipt and cached summary. No frontend changes or database migration are
  required. Existing completed sessions are not automatically restarted.
- `make validate` passed: 416 Python tests ran (two optional historical-fixture
  skips), 106 frontend tests passed, and JavaScript syntax checks passed. All new
  tests use temporary accounts/databases and mocked models. These prove control
  flow and compatibility, not real-model depth, naturalness or factual accuracy.
  No live model evaluation, production deployment or GitHub push was performed.

## Follow-up real-model study — 2026-12-02

- Explicit user authorization permitted real models with disposable accounts and
  databases. A frozen backend was tested on rent splitting, a 32-hour workweek,
  AI-assisted art eligibility and a settled cancellation task. Real generated
  casts used the configured role/speaker model (gpt-6.1-sol); the director used
  gpt-6-luna. The tool adapter was enabled but hypothetical prompts disabled web
  research. No real account credits, mail, production API or deployment were used.
- Rent and workweek each completed 10 initial replies and 7 after new facts.
  The cancellation task completed after one reply. Art produced 11 replies then
  HTTP 503 during repeated-plan recovery, with no final summary or follow-up.
  All 46 replies streamed and persisted once; disposable-wallet debits matched
  completed replies. The failed art planning request was refunded.
- Quality is not a release pass. Rent repeated its premium-versus-exact-amount
  distinction. Workweek reasoned correctly about six saved hours versus eight
  removed hours, but its summary strengthened an estimate-first objection into
  a proof-first requirement. Rent's first summary leaked internal message IDs.
  Art corrected an actual claim but later repeated an explicitly hypothetical
  access concern; an obsolete earlier challenge still blocked completion after
  three recorded examination cycles. Exact reply linkage did not establish that
  the underlying objection was still live. The tool adapter also retains 10–25
  word guidance conflicting with the newer 25–55 word speech instruction.
- Full unchanged transcripts, summaries, failures and accounting are retained in
  ignored `var/studies/depth-20261202-v1-*.json`, with the qualitative review in
  `var/studies/depth-20261202-review.md`. Initial harness setup failed before
  discussion due to an omitted avatar field; generated casts were then reused.
  Invalid public-snapshot readiness observations were explicitly flagged and
  replaced for assessment by replaying every accepted model plan against saved
  speech (`replayAudit`). No product fixes were mixed into this frozen study.

## Semantic completion and grounded summaries — 2026-12-02

- Production now uses `debate_review.py` alongside the director. The independent
  reviewer reads attributed speech and participant priorities, classifies actual
  objections, and directs the next useful response or verifies completion. The
  earlier numeric depth floor and exact reply-chain requirements remain only in
  the legacy path; they do not decide production completion. Initial open debates
  must cite an actual consequential test and a later peer response before closing.
  A materially open objection prevents closure; a withdrawn or indirectly answered
  objection does not require ceremonial repetition. Follow-ups can end after a
  sufficient answer without forcing another speaker to spend a reply.
- The reviewer writes public findings with private exact-quote evidence. Unknown
  sources, misquoted support, missing two-sided evidence for comparative judgments,
  internal identifiers and unsupported resolution chronology are rejected. This
  validates provenance, not semantic truth; manual transcript assessment remains
  necessary. Manual summaries use the same review path without ending the room.
  Length-only format repair preserves its continue/conclude decision, with bounded
  retries and unchanged pending-hold refunds on failure.
- Web-enabled and plain speaking paths share the 25–55-word delivery guidance.
  The speaking layer retains each role's voice with shorter instructions and no
  requirement to repeat caveats, suggest scripts, or manufacture witty opposition.
  The school frontend, public API/SSE shapes, sharing, membership and accounting
  contracts are unchanged. No frontend import or database migration is needed
  for these refinements; nothing was pushed or deployed.
- Intermediate live batches are retained, including failures. `semantic-v2`
  accepted conditional agreement too quickly; `semantic-v3` exposed a one-speaker
  follow-up/repeat dead end; `semantic-v4` exposed overlong review tasks and a
  format repair that changed a continue decision into early closure. These runs
  prompted the final evidence and length-repair changes rather than being omitted
  from evaluation.
- Frozen `semantic-v5` used real configured models on AI-assisted art eligibility,
  volunteer concert tickets, code review, shared dinner costs, transit allocation
  and individual project grading, each followed by a changed fact; a settled picnic
  cancellation was the control. Six casts came from earlier real generation; the
  grading cast was generated afresh. All 13 phases completed normally, producing
  27 durable replies and 21 independent review calls, without failed requests or
  hitting the harness cap. Disposable-wallet debits matched the 27 completed
  replies; summaries did not spend replies. Real users' credits and email were
  untouched. Hypothetical questions disabled web research, so this does not test
  factual retrieval accuracy.
- Manual inspection found a concrete command-versus-typo distinction, a revised
  ticket decision after a prior promise surfaced, correct appetizer accounting,
  preserved transport uncertainty, and a five-reply grading exchange distinguishing
  effort, useful output, demonstrated understanding and corroborated participation.
  Its summary retained the unresolved weighting preference instead of inventing
  a winning ratio. Art completed both phases and distinguished eligibility from
  authorship and unverifiable hours. The first five questions requested explicit
  assumption labeling; grading omitted that extra instruction. Serious voices
  remain fairly measured, and several simple follow-ups finish after one reply.
  These are qualitative small-sample improvements, not guaranteed depth or style.
- Added review work has a cost: final-batch spoken-request durations had a median
  of 5.74 seconds and maximum of 19.93 seconds in the local harness. Summary review
  requests are separate; these are not browser latency measurements or a service
  guarantee. Full validation passed: 433 Python tests (two optional historical
  skips), 106 frontend tests, and JavaScript syntax checks. Inspection report and
  full conversations: ignored `var/studies/depth-20261202-fixed-review.md` and
  `var/studies/depth-20261202-semantic-v5-*.json`.

### Private administration and lifetime invitations — 2026-12-03

- Five lifetime referral recipients enforced by the backend across email and
  invite links; atomic batches, duplicate/failed-email retries, concurrent final
  slots and verified redemption tested. Historical rewards are preserved.
- `/admin/operator` requires the exact approved admin account and server-side
  privilege; generic admin paths return 404. CSRF, self-lockout prevention,
  idempotent audited edits, safe exports and HTML escaping tested.
- Suspension revokes sessions, blocks new sign-ins and host spending; blocking
  conversations invalidates pending replies and viewing links. Refunds and
  available-balance edits are transactional.
- Synthetic desktop/mobile browser checks covered admin login, account details,
  the confirmation dialog, balance updates and conversation inspection.
- Existing school account/debate/SSE payloads and app assets remain unchanged.
  No school frontend reimport is required. Actual school iframe not exercised.
- Actual provider token counts are recorded going forward, including terminal
  streaming usage. Missing/historical counts remain unavailable.
