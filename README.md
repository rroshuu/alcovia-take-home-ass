# Alcovia tool layer
HTTP service exposing the 8 assistant tools. Python 3.11+ and Flask.
Alcovia Take-Home: The Tools Behind the Assistant
A small HTTP service that exposes the tools an AI assistant would call for teens, parents and coaches. Every tool enforces who may see or change what in code, so a model that is tricked into asking for something it shouldn't still gets a refusal. The service also cleans the messy source data once at load, never presents a guess as an answer, and refuses unsafe actions such as rescheduling a past session.


```bash
pip install -r requirements.txt
python app.py          # http://localhost:8000  (PORT env var to change)
python -m pytest       # 63 tests
```
`GET /tools` lists tools and schemas, `POST /tools/<name>` calls one, `POST /reset` restores the data and empties `actions_log.jsonl` (the log is also emptied on start-up).

## How it is built
- `alcovia/store.py` loads the JSON and **cleans the data once**. Private fields are dropped here, so they cannot leak later.
- `alcovia/access.py` holds **every permission rule**. Every tool goes through `resolve_student` or `authorize_session`; tools never check permissions themselves.
- `alcovia/tools.py` has the 8 tools, `registry.py` the descriptions/schemas a model reads, `server.py` only the HTTP envelope.
- Identity comes only from `caller_id` and `role`. Anything identity-like inside `args` is ignored. A caller id must exist **for that role**.

## What I found in the data, and what I did
| Finding | Decision |
|---|---|
| `internal_note` on sessions holds private remarks, one a prompt injection, one about a family's finances | Dropped at load. No tool returns it to anyone. Families get `summary_for_family` as `summary`. |
| `S057` appears twice | Returned once. |
| `S006` is "scheduled" but its date passed (its own note says it happened) | Treated as over: shown as `completed`, never upcoming, cannot be rescheduled. |
| Cancelled `S009` is in the future | Not upcoming; visible when `status` is omitted. |
| One time is UTC (`...Z`) | All times converted to +05:30. |
| 3 progress dates are `dd/mm/yyyy`; one `student_id` is `st003` | Dates read day-first (`17/12/2026` proves it); IDs upper-cased and trimmed. |
| `" aarav khanna"` has stray spaces and no capitals; "Aarav" matches two students | Name cleaned. `list_students(name=...)` returns every match. |
| FAQs repeat (F002/F017 reschedule, F003/F018 refund) with different rules | Only the newest version of each question is used. |
| `audience: internal` FAQs | Only shown to coaches. |
| ST015 has no roadmap or progress | Roadmap is `not_found`; progress is an empty list. Nothing invented. |
| `S068` already sits inside the winter break | Reported here, left unchanged. |

## Decisions and assumptions
- **Refusal codes:** unknown id is `not_found`; known id the caller may not see is `forbidden`; broken program rule is `invalid_request`.
- **Omitted `student_id`:** used only when there is exactly one possible student (teen, or parent with one child); otherwise `needs_clarification` listing that caller's own options.
- **Reschedule rules** come from the newest FAQs: 12 hours' notice (current session and new time), max 3 per student per calendar month, no sessions 30 Dec to 3 Jan. I added: the session must still be scheduled, no overlap with the student's or mentor's other sessions, and the new time needs a timezone offset.
- Teens, parents and coaches with access to a student may all use the action tools.
- FAQ search is keyword matching with light stemming. It prefers an empty answer over a loose match.
- HTTP status is 200 for tool-level errors (the envelope carries `ok` and `error.code`); 404 only for an unknown tool name.

## Not done
No auth beyond the trusted envelope, no duplicate-submission guard on `escalate_to_coach`, data is held in memory.
