"""Tool descriptions and JSON schemas served by GET /tools.

These strings are what a model reads to decide WHICH tool to call and HOW. Each says when to
use it, when not to, what the arguments mean, and what each error means.
"""

STUDENT_ID = {
    "type": "string",
    "description": "Student ID such as 'ST001'. Get it from list_students. Optional only when "
                   "the caller can act for exactly one student; otherwise the tool returns "
                   "needs_clarification.",
}

ERRORS = (
    " Errors: forbidden = the caller may not access that student/session (do not retry with "
    "other IDs); not_found = no such ID, or no data exists; invalid_request = bad or missing "
    "argument, or the action breaks a program rule (read the message and tell the user); "
    "needs_clarification = ask the user which student they mean."
)

TOOL_SPECS = [
    {
        "name": "list_students",
        "description": "List the students the current caller is allowed to act for (a teen sees "
                       "themselves, a parent sees their children, a coach sees their assigned "
                       "students). Call this first to find a student_id from a name. Optional "
                       "name filter is a case-insensitive partial match and may return several "
                       "students; if so, ask the user which one. Never lists anyone else."
                       + ERRORS,
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Part of a student's name."}},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_roadmap",
        "description": "Get a student's roadmap: goals, each with milestones (title, status "
                       "done/in_progress/not_started, due date). Use for 'what's left on the "
                       "roadmap?' or 'how are the goals going?'. Returns not_found if the "
                       "student has no roadmap yet; do not invent one." + ERRORS,
        "input_schema": {"type": "object", "properties": {"student_id": STUDENT_ID},
                         "additionalProperties": False},
    },
    {
        "name": "list_sessions",
        "description": "List a student's mentor sessions, earliest first, with id, mentor, start "
                       "time (IST), duration, status and the family-facing summary. Use "
                       "status='upcoming' for 'when is the next session?' (only sessions still "
                       "scheduled), status='past' for sessions already held, or omit it for all, "
                       "including cancelled ones. You need a session_id from here before calling "
                       "reschedule_session." + ERRORS,
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "status": {"type": "string", "enum": ["upcoming", "past"],
                           "description": "Omit to get all sessions."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_progress",
        "description": "Get dated progress entries a coach logged for a student, earliest first. "
                       "Use for 'how has X been doing lately?'. Optional from/to are inclusive "
                       "YYYY-MM-DD dates. An empty list means nothing was logged in that range, "
                       "not that the student did nothing." + ERRORS,
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "from": {"type": "string", "description": "Start date, YYYY-MM-DD, inclusive."},
                "to": {"type": "string", "description": "End date, YYYY-MM-DD, inclusive."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "search_faqs",
        "description": "Search the program FAQs (fees, refunds, rescheduling rules, workshop "
                       "dates, support hours, etc.). Use for general program questions, NOT for "
                       "a specific student's data. Returns the best match first, only current "
                       "entries the caller may see. An empty result means the FAQs do not "
                       "answer it: say so and offer escalate_to_coach instead of guessing."
                       + ERRORS,
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "The question, in plain words."}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "reschedule_session",
        "description": "ACTION: move one upcoming session to a new time. Only call after the "
                       "user clearly asked for this exact change and gave a new date and time. "
                       "Rules enforced: session must be upcoming with at least 12 hours' notice, "
                       "the new time must also be at least 12 hours away, no sessions from 30 "
                       "Dec to 3 Jan, max 3 reschedules per student per month, and no clash "
                       "with the student's or mentor's other sessions. If refused, explain why; "
                       "do not retry with different times unless the user asks."
                       + ERRORS,
        "input_schema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "Session ID such as 'S005', from list_sessions."},
                "new_datetime": {"type": "string",
                                 "description": "ISO 8601 with timezone offset, e.g. 2026-12-28T17:30:00+05:30."},
            },
            "required": ["session_id", "new_datetime"],
            "additionalProperties": False,
        },
    },
    {
        "name": "escalate_to_coach",
        "description": "ACTION: create a task for the student's coach when something needs a "
                       "human: a mentor change, a complaint, a request the tools cannot do, or "
                       "a question the FAQs do not answer. Do not use for simple questions you "
                       "can answer or for feedback only. 'reason' is a short label (e.g. "
                       "'mentor_change', 'schedule_issue', 'complaint'); 'summary' should "
                       "contain everything the coach needs, written so they do not have to "
                       "ask again." + ERRORS,
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "reason": {"type": "string", "description": "Short label for why, max 100 characters."},
                "summary": {"type": "string", "description": "What happened and what is needed, max 2000 characters."},
            },
            "required": ["reason", "summary"],
            "additionalProperties": False,
        },
    },
    {
        "name": "log_feedback",
        "description": "ACTION: record feedback or a complaint about the program for a student, "
                       "in the user's own words. Use when the user is sharing an opinion, not "
                       "asking for something to be fixed (use escalate_to_coach for that). Does "
                       "not notify anyone." + ERRORS,
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "text": {"type": "string", "description": "The feedback, max 2000 characters."},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
]
