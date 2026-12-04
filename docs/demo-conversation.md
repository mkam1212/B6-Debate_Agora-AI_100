# Public example conversation

The website sidebar shows the example's question as a normal conversation row,
without an icon or badge, to guests and all signed-in users, including new accounts.
`/app/debate?demo=class-project` opens the same read-only,
prewritten example, scoped under the configured mount prefix. It is a virtual
conversation: no database rows, wallet use, provider calls, live search or emails.
It never appears in private Recent/folders or server exports. The pinned school
client and existing API response shapes are unchanged.

`static/app/text/demo-conversation.js` owns the fictional scenario, character
profiles and summary. `demo-view.js` and `demo.css` add the sidebar link, mention
highlights, expandable search examples and outcome card to the existing renderer.
The demo's agent rows, message portraits/names and mentions open the existing
agent card layout with read-only name, perspective, personality and voice fields.
The card never enters the editing, generation or saving flow. The demo has no
composer, pause/resume, editing, copying into accounts or sharing
controls. Its summary is fixed; viewing it cannot generate a paid summary. The
shared-session polling loop explicitly excludes demos. Start your own opens the
ordinary blank conversation flow and keeps its normal authentication requirements.

Perspective uses the same concrete role/status meaning as live role generation:
Milo is a student developer, June a course teaching assistant, and Nora a student
project lead. These are simulated viewpoints, not members of the user's actual
group or people with knowledge of its grading rules. Personality describes their
priorities, trade-offs and openness to evidence; speaking habits stay in Voice.
The compatibility roleType tags do not substitute for these identities.
A fictional failed fresh-browser check changes the builder's position. The final
summary distinguishes reported facts, external guidance, proposed tests and
unresolved results; it does not claim the app has been fixed or certified safe.

## References

These real primary sources were checked on 2026-12-04. Citations are curated
fixture data, tagged `curated_demo`; their timestamp is a reference-check date,
not a user-triggered live retrieval. Search panels explicitly say they are scripted.

- [UBC academic integrity and GenAI](https://academicintegrity.ubc.ca/genai/):
  course-specific permission, limits and acknowledgement.
- [GitHub Copilot inline suggestions](https://docs.github.com/en/copilot/responsible-use/inline-suggestions):
  human review, generated-code limitations and reviewing generated tests.

When changing the script, keep the source claims within the cited pages and all
mentions matched to actual fixture roles. Never pass the fixture through real
session generation or seed it into user accounts. Tests use the static fixture
and mocked UI/runtime dependencies only.
