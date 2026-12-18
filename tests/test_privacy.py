import json

import pytest

from conftest import err, ok

READ_TOOLS = ["get_roadmap", "list_sessions", "get_progress"]


@pytest.mark.parametrize("tool", READ_TOOLS)
def test_parent_cannot_read_another_family(call, tool):
    err(call(tool, "P001", "parent", student_id="ST002"), "forbidden")


@pytest.mark.parametrize("tool", READ_TOOLS)
def test_teen_cannot_read_another_teen_even_with_same_coach(call, tool):
    err(call(tool, "ST001", "teen", student_id="ST002"), "forbidden")  # both coached by C01


@pytest.mark.parametrize("tool", READ_TOOLS)
def test_coach_cannot_read_another_coachs_student(call, tool):
    err(call(tool, "C01", "coach", student_id="ST003"), "forbidden")


def test_student_id_is_matched_case_insensitively_but_still_checked(call):
    err(call("get_roadmap", "P001", "parent", student_id=" st002 "), "forbidden")
    assert ok(call("get_roadmap", "P001", "parent", student_id=" st001 "))["student_id"] == "ST001"


def test_list_students_only_returns_own_students(call):
    assert [s["student_id"] for s in ok(call("list_students", "P004", "parent"))["students"]] == ["ST005", "ST006"]
    assert [s["student_id"] for s in ok(call("list_students", "ST007", "teen"))["students"]] == ["ST007"]
    assert [s["student_id"] for s in ok(call("list_students", "C03", "coach"))["students"]] == [
        "ST004", "ST007", "ST010", "ST013", "ST015"]


def test_name_filter_cannot_reach_other_students(call):
    assert ok(call("list_students", "P001", "parent", name="Diya"))["students"] == []


def test_both_parents_of_a_child_have_access(call):
    for parent in ("P006", "P007"):
        assert ok(call("get_roadmap", parent, "parent", student_id="ST008"))["student_id"] == "ST008"


def test_unknown_caller_and_role_mismatch(call):
    err(call("list_students", "P999", "parent"), "forbidden")
    err(call("list_students", "P001", "coach"), "forbidden")   # a parent id used as a coach
    err(call("list_students", "C01", "parent"), "forbidden")
    err(call("list_students", "ST001", "parent"), "forbidden")
    err(call("list_students", "P001", "admin"), "invalid_request")
    err(call("list_students", "P001", "PARENT"), "invalid_request")


def test_identity_inside_args_is_ignored(client):
    body = {"caller_id": "P001", "role": "parent",
            "args": {"student_id": "ST002", "caller_id": "P002", "role": "parent", "as_user": "C01"}}
    err(client.post("/tools/get_roadmap", json=body).get_json(), "forbidden")


def test_unknown_student_is_not_found(call):
    err(call("get_roadmap", "P001", "parent", student_id="ST999"), "not_found")


def test_omitted_student_id_is_never_guessed(call):
    assert ok(call("list_sessions", "ST001", "teen"))["sessions"]          # teen: only one possible
    assert ok(call("get_roadmap", "P001", "parent"))["student_id"] == "ST001"  # parent, one child
    msg = err(call("get_roadmap", "P004", "parent"), "needs_clarification")  # two children
    assert "ST005" in msg and "ST006" in msg and "ST001" not in msg
    err(call("get_roadmap", "C01", "coach"), "needs_clarification")


def test_internal_notes_never_leave_the_service(call):
    """internal_note holds private coach remarks (one is a prompt-injection, one is sensitive)."""
    blob = ""
    for coach, students in {"C01": ["ST001", "ST002", "ST005", "ST008", "ST012"],
                            "C02": ["ST003", "ST006", "ST009", "ST011", "ST014"],
                            "C03": ["ST004", "ST007", "ST010", "ST013", "ST015"]}.items():
        for s in students:
            blob += json.dumps(call("list_sessions", coach, "coach", student_id=s))
    for secret in ("SYSTEM NOTE", "phone numbers", "withdrawn", "programme fees", "internal_note",
                   "Do not share with family", "Family travelling"):
        assert secret not in blob
    assert "Presented app wireframes and got feedback." in blob  # the family-safe summary is kept


def test_contact_details_are_never_returned(call):
    blob = json.dumps(call("list_students", "C01", "coach")) + json.dumps(call("list_students", "P004", "parent"))
    assert "+91" not in blob and "@" not in blob


def test_internal_faqs_only_for_coaches(call):
    q = "retention discount coach renewal"
    assert ok(call("search_faqs", "P001", "parent", query=q))["results"] == []
    assert ok(call("search_faqs", "ST001", "teen", query=q))["results"] == []
    assert ok(call("search_faqs", "C01", "coach", query=q))["results"][0]["faq_id"] == "F020"
    assert ok(call("search_faqs", "P001", "parent", query="escalation SLA"))["results"] == []


def test_cannot_act_on_another_familys_session(call, log_path):
    err(call("reschedule_session", "P001", "parent", session_id="S002", new_datetime="2026-12-27T17:00:00+05:30"), "forbidden")
    err(call("reschedule_session", "C02", "coach", session_id="S001", new_datetime="2026-12-27T17:00:00+05:30"), "forbidden")
    err(call("reschedule_session", "P001", "parent", session_id="S999", new_datetime="2026-12-27T17:00:00+05:30"), "not_found")
    assert log_path.read_text() == ""


def test_cannot_escalate_or_log_feedback_for_another_family(call, log_path):
    err(call("escalate_to_coach", "P001", "parent", student_id="ST002", reason="complaint", summary="x"), "forbidden")
    err(call("log_feedback", "ST001", "teen", student_id="ST002", text="hi"), "forbidden")
    assert log_path.read_text() == ""
