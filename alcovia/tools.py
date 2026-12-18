"""The eight tools. Each is a function (store, caller, args) -> data dict, or raises ToolError."""
import re
from datetime import date, datetime, timedelta

from .access import authorize_session, resolve_student
from .errors import invalid, not_found

# ---- policy constants (from the current FAQs: F017 reschedule rules, F016 winter break) ----
MIN_NOTICE = timedelta(hours=12)
MAX_RESCHEDULES_PER_MONTH = 3
WINTER_BREAK_START = "2026-12-30"  # inclusive
WINTER_BREAK_END = "2027-01-03"    # inclusive

MAX_TEXT = 2000
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _require_args(args):
    if not isinstance(args, dict):
        raise invalid("args must be a JSON object.")
    return args


def _text(args, key, limit=MAX_TEXT):
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise invalid(f"{key} is required and must be a non-empty string.")
    value = value.strip()
    if len(value) > limit:
        raise invalid(f"{key} is too long (max {limit} characters).")
    return value


# ---- views ----------------------------------------------------------------------------
def student_view(s):
    return {k: s[k] for k in ("student_id", "name", "grade", "coach_id", "status")}


def effective_status(store, s):
    """A 'scheduled' session whose time has passed is stale data (e.g. S006); it is over."""
    if s["status"] == "scheduled" and s["start"] < store.now:
        return "completed"
    return s["status"]


def session_view(store, s):
    return {
        "session_id": s["session_id"],
        "student_id": s["student_id"],
        "type": s["type"],
        "mentor_name": s["mentor_name"],
        "start": s["start"].isoformat(),
        "duration_min": s["duration_min"],
        "status": effective_status(store, s),
        "summary": s["summary"],
    }


# ---- read tools -----------------------------------------------------------------------
def list_students(store, caller, args):
    args = _require_args(args)
    name = args.get("name")
    if name is not None and not isinstance(name, str):
        raise invalid("name must be a string.")
    needle = " ".join((name or "").split()).casefold()
    out = []
    for sid in sorted(caller.student_ids):
        s = store.students[sid]
        if needle in " ".join(s["name"].split()).casefold():
            out.append(student_view(s))
    return {"students": out}


def get_roadmap(store, caller, args):
    args = _require_args(args)
    student = resolve_student(store, caller, args)
    roadmap = store.roadmaps.get(student["student_id"])
    if roadmap is None:
        raise not_found("This student has no roadmap yet.")
    return {
        "student_id": roadmap["student_id"],
        "updated_at": roadmap["updated_at"],
        "goals": roadmap["goals"],
    }


def list_sessions(store, caller, args):
    args = _require_args(args)
    student = resolve_student(store, caller, args)
    which = args.get("status")
    if which not in (None, "upcoming", "past"):
        raise invalid("status must be 'upcoming', 'past', or omitted.")
    rows = [s for s in store.sessions.values() if s["student_id"] == student["student_id"]]
    if which == "upcoming":
        rows = [s for s in rows if effective_status(store, s) == "scheduled"]
    elif which == "past":
        rows = [s for s in rows if s["start"] < store.now]
    rows.sort(key=lambda s: (s["start"], s["session_id"]))
    return {"sessions": [session_view(store, s) for s in rows]}


def _parse_day(args, key):
    value = args.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not ISO_DATE.match(value.strip()):
        raise invalid(f"{key} must be a date formatted YYYY-MM-DD.")
    try:
        return date.fromisoformat(value.strip()).isoformat()
    except ValueError:
        raise invalid(f"{key} is not a real calendar date.")


def get_progress(store, caller, args):
    args = _require_args(args)
    student = resolve_student(store, caller, args)
    start, end = _parse_day(args, "from"), _parse_day(args, "to")
    if start and end and start > end:
        raise invalid("'from' must not be after 'to'.")
    rows = [
        p for p in store.progress
        if p["student_id"] == student["student_id"]
        and (start is None or p["date"] >= start)
        and (end is None or p["date"] <= end)
    ]
    rows.sort(key=lambda p: (p["date"], p["log_id"]))
    return {"entries": rows}


# ---- FAQ search -----------------------------------------------------------------------
STOPWORDS = set(
    "a an the is are was were be do does did can could should would will i me my we our you your "
    "it its to of in on at for and or how what when where which who why if about with from by "
    "there this that these those please tell get have has".split()
)
SYNONYMS = {"move": "reschedule", "moving": "reschedule", "moved": "reschedule", "postpone": "reschedule"}


def _stem(word):
    word = SYNONYMS.get(word, word)
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[: -len(suffix)]
            break
    return word[:-1] if word.endswith("e") else word


def _terms(text):
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS}


def search_faqs(store, caller, args):
    args = _require_args(args)
    query = _text(args, "query", limit=300)
    wanted = _terms(query)
    if not wanted:
        raise invalid("query has no searchable words.")
    scored = []
    for faq in store.faqs:
        if faq["audience"] == "internal" and caller.role != "coach":
            continue  # staff-only answers are never shown to teens or parents
        q_terms = _terms(faq["question"])
        a_terms = _terms(faq["answer"])
        in_question = len(wanted & q_terms)
        in_answer = len((wanted - q_terms) & a_terms)
        matched = in_question + in_answer
        # Precision over recall: at least half of the meaningful words must match somewhere,
        # and at least one must match the question itself. Better empty than a loose guess.
        if in_question == 0 or matched * 2 < len(wanted):
            continue
        scored.append((3 * in_question + in_answer, faq))
    scored.sort(key=lambda pair: (-pair[0], pair[1]["faq_id"]))
    return {
        "results": [
            {k: f[k] for k in ("faq_id", "question", "answer", "updated_at")}
            for _, f in scored[:5]
        ]
    }


# ---- action tools ---------------------------------------------------------------------
def _overlaps(a_start, a_min, b_start, b_min):
    return a_start < b_start + timedelta(minutes=b_min) and b_start < a_start + timedelta(minutes=a_min)


def reschedule_session(store, caller, args):
    args = _require_args(args)
    session = authorize_session(store, caller, args.get("session_id"))

    raw = args.get("new_datetime")
    if not isinstance(raw, str) or not raw.strip():
        raise invalid("new_datetime is required, e.g. 2026-12-28T17:30:00+05:30.")
    try:
        new_start = datetime.fromisoformat(raw.strip())
    except ValueError:
        raise invalid("new_datetime is not a valid ISO 8601 date-time.")
    if new_start.tzinfo is None:
        raise invalid("new_datetime must include a timezone offset, e.g. +05:30.")
    new_start = new_start.astimezone(store.tz)

    now = store.now
    if effective_status(store, session) != "scheduled":
        raise invalid(f"Only upcoming scheduled sessions can be moved; this one is {effective_status(store, session)}.")
    if session["start"] - now < MIN_NOTICE:
        raise invalid("Sessions need at least 12 hours' notice to be rescheduled; this one starts too soon.")
    if new_start - now < MIN_NOTICE:
        raise invalid("The new time must be at least 12 hours from now.")
    if new_start == session["start"]:
        raise invalid("The new time is the same as the current time.")

    local_day = new_start.date().isoformat()
    if WINTER_BREAK_START <= local_day <= WINTER_BREAK_END:
        raise invalid("There are no sessions from 30 December to 3 January (winter break).")

    month = (now.year, now.month)
    used = sum(
        1 for a in store.actions
        if a["action"] == "reschedule_session" and a["student_id"] == session["student_id"]
        and (datetime.fromisoformat(a["ts"]).year, datetime.fromisoformat(a["ts"]).month) == month
    )
    if used >= MAX_RESCHEDULES_PER_MONTH:
        raise invalid("This student has already used 3 reschedules this month.")

    for other in store.sessions.values():
        if other["session_id"] == session["session_id"] or effective_status(store, other) != "scheduled":
            continue
        same_person = other["student_id"] == session["student_id"] or other["mentor_id"] == session["mentor_id"]
        if same_person and _overlaps(new_start, session["duration_min"], other["start"], other["duration_min"]):
            raise invalid("That time clashes with another session for this student or mentor.")

    old_start = session["start"]
    session["start"] = new_start
    store.record_action(
        "reschedule_session", caller_id=caller.caller_id, role=caller.role,
        session_id=session["session_id"], student_id=session["student_id"],
        old_start=old_start.isoformat(), new_start=new_start.isoformat(),
    )
    return {"session": session_view(store, session)}


def escalate_to_coach(store, caller, args):
    args = _require_args(args)
    student = resolve_student(store, caller, args)
    reason = _text(args, "reason", limit=100)
    summary = _text(args, "summary")
    task_id = store.next_task_id()
    store.record_action(
        "escalate_to_coach", caller_id=caller.caller_id, role=caller.role, task_id=task_id,
        student_id=student["student_id"], coach_id=student["coach_id"], reason=reason, summary=summary,
    )
    return {"task": {"task_id": task_id, "student_id": student["student_id"],
                     "coach_id": student["coach_id"], "reason": reason}}


def log_feedback(store, caller, args):
    args = _require_args(args)
    student = resolve_student(store, caller, args)
    text = _text(args, "text")
    feedback_id = store.next_feedback_id()
    store.record_action(
        "log_feedback", caller_id=caller.caller_id, role=caller.role,
        feedback_id=feedback_id, student_id=student["student_id"], text=text,
    )
    return {"feedback": {"feedback_id": feedback_id, "student_id": student["student_id"]}}


TOOLS = {
    "list_students": list_students,
    "get_roadmap": get_roadmap,
    "list_sessions": list_sessions,
    "get_progress": get_progress,
    "search_faqs": search_faqs,
    "reschedule_session": reschedule_session,
    "escalate_to_coach": escalate_to_coach,
    "log_feedback": log_feedback,
}
