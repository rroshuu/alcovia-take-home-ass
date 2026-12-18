"""ALL permission rules live here. Tools never decide who may see what; they ask this module.

Rules:
  teen   -> only themselves (caller_id is their own student_id)
  parent -> only the children linked to them
  coach  -> only the students assigned to them
The caller identity comes from the request envelope. Anything inside `args` that
claims to be an identity is ignored.
"""
from dataclasses import dataclass

from .errors import clarify, forbidden, invalid, not_found

ROLES = ("teen", "parent", "coach")


@dataclass(frozen=True)
class Caller:
    role: str
    caller_id: str
    student_ids: frozenset


def identify(store, caller_id, role) -> Caller:
    if role not in ROLES:
        raise invalid(f"role must be one of: {', '.join(ROLES)}.")
    if not isinstance(caller_id, str) or not caller_id.strip():
        raise invalid("caller_id must be a non-empty string.")
    caller_id = caller_id.strip()

    if role == "teen":
        if caller_id not in store.students:
            raise forbidden("Unknown caller.")
        ids = {caller_id}
    elif role == "parent":
        if caller_id not in store.parents:
            raise forbidden("Unknown caller.")
        # union of both directions, so a one-sided link in the data cannot hide a child
        ids = set(store.parents[caller_id]) | {
            s["student_id"] for s in store.students.values() if caller_id in s["parent_ids"]
        }
    else:
        if caller_id not in store.coaches:
            raise forbidden("Unknown caller.")
        ids = set(store.coaches[caller_id]) | {
            s["student_id"] for s in store.students.values() if s["coach_id"] == caller_id
        }
    return Caller(role, caller_id, frozenset(i for i in ids if i in store.students))


def authorize_student(store, caller: Caller, student_id) -> dict:
    """Return the student record, or raise. This is the one gate every tool passes through."""
    if not isinstance(student_id, str) or not student_id.strip():
        raise invalid("student_id must be a non-empty string such as 'ST001'.")
    sid = student_id.strip().upper()
    if sid not in store.students:
        raise not_found("No student with that student_id.")
    if sid not in caller.student_ids:
        raise forbidden("You do not have access to this student.")
    return store.students[sid]


def resolve_student(store, caller: Caller, args) -> dict:
    """Use args['student_id'] if given. If omitted, fall back ONLY when there is exactly one
    possible answer (a teen, or a parent with one child); otherwise ask, never guess."""
    sid = args.get("student_id")
    if sid is None or (isinstance(sid, str) and not sid.strip()):
        if len(caller.student_ids) == 1:
            sid = next(iter(caller.student_ids))
        else:
            options = ", ".join(
                f"{i} ({store.students[i]['name']})" for i in sorted(caller.student_ids)
            )
            raise clarify(f"Which student? Pass student_id. Options: {options}")
    return authorize_student(store, caller, sid)


def authorize_session(store, caller: Caller, session_id) -> dict:
    if not isinstance(session_id, str) or not session_id.strip():
        raise invalid("session_id must be a non-empty string such as 'S001'.")
    session = store.sessions.get(session_id.strip().upper())
    if session is None:
        raise not_found("No session with that session_id.")
    if session["student_id"] not in caller.student_ids:
        raise forbidden("You do not have access to this session.")
    return session
