"""Each test pins down one messy thing found in the data and what the tools do about it."""
from conftest import err, ok


def sessions(call, who, role, sid, status=None):
    args = {"student_id": sid}
    if status:
        args["status"] = status
    return ok(call("list_sessions", who, role, **args))["sessions"]


def test_duplicate_session_row_is_returned_once(call):
    ids = [s["session_id"] for s in sessions(call, "C01", "coach", "ST012")]
    assert ids.count("S057") == 1


def test_stale_scheduled_session_in_the_past_is_not_upcoming(call):
    upcoming = [s["session_id"] for s in sessions(call, "P002", "parent", "ST002", "upcoming")]
    past = {s["session_id"]: s for s in sessions(call, "P002", "parent", "ST002", "past")}
    assert "S006" not in upcoming and upcoming == ["S020"]
    assert past["S006"]["status"] == "completed"


def test_cancelled_future_session_is_not_upcoming_but_still_listed(call):
    assert "S009" not in [s["session_id"] for s in sessions(call, "P005", "parent", "ST004", "upcoming")]
    allrows = {s["session_id"]: s for s in sessions(call, "P005", "parent", "ST004")}
    assert allrows["S009"]["status"] == "cancelled"


def test_utc_times_are_converted_to_ist(call):
    s = {x["session_id"]: x for x in sessions(call, "ST010", "teen", "ST010")}
    assert s["S008"]["start"] == "2026-12-20T18:00:00+05:30"
    assert all(x["start"].endswith("+05:30") for x in sessions(call, "C02", "coach", "ST014"))


def test_sessions_are_sorted_earliest_first(call):
    starts = [s["start"] for s in sessions(call, "C03", "coach", "ST007")]
    assert starts == sorted(starts)


def test_slash_dates_in_progress_are_normalised(call):
    entries = {e["log_id"]: e for e in ok(call("get_progress", "P002", "parent", student_id="ST002"))["entries"]}
    assert entries["L006"]["date"] == "2026-12-17"
    in_range = ok(call("get_progress", "P002", "parent", student_id="ST002", **{"from": "2026-12-17", "to": "2026-12-17"}))
    assert [e["log_id"] for e in in_range["entries"]] == ["L006"]  # bounds are inclusive


def test_lowercase_student_id_in_progress_log_is_attributed_correctly(call):
    ids = [e["log_id"] for e in ok(call("get_progress", "P003", "parent", student_id="ST003"))["entries"]]
    assert "L010" in ids
    dates = [e["date"] for e in ok(call("get_progress", "P003", "parent", student_id="ST003"))["entries"]]
    assert dates == sorted(dates)


def test_progress_validation(call):
    err(call("get_progress", "P003", "parent", student_id="ST003", **{"from": "17/12/2026"}), "invalid_request")
    err(call("get_progress", "P003", "parent", student_id="ST003", **{"from": "2026-02-30"}), "invalid_request")
    err(call("get_progress", "P003", "parent", student_id="ST003", **{"from": "2026-12-02", "to": "2026-12-01"}), "invalid_request")


def test_no_data_is_reported_not_invented(call):
    err(call("get_roadmap", "P015", "parent", student_id="ST015"), "not_found")         # new student, no roadmap
    assert ok(call("get_progress", "P015", "parent", student_id="ST015"))["entries"] == []


def test_untidy_name_is_cleaned_and_searchable(call):
    s = ok(call("list_students", "P011", "parent"))["students"][0]
    assert s["name"] == "Aarav Khanna"
    both = ok(call("list_students", "C02", "coach", name="  AARAV "))["students"]
    assert [x["student_id"] for x in both] == ["ST003", "ST011"]  # ambiguous first name: both returned


def test_faq_duplicates_return_only_the_newest_version(call):
    r = ok(call("search_faqs", "P001", "parent", query="How do I reschedule a session?"))["results"]
    assert r[0]["faq_id"] == "F017" and "F002" not in [x["faq_id"] for x in r]
    r = ok(call("search_faqs", "P001", "parent", query="what is the refund policy"))["results"]
    assert [x["faq_id"] for x in r] == ["F018"]


def test_faq_best_match_first_and_no_loose_guesses(call):
    assert ok(call("search_faqs", "ST004", "teen", query="how long is a mentor session"))["results"][0]["faq_id"] == "F004"
    assert ok(call("search_faqs", "ST004", "teen", query="can I move my session"))["results"][0]["faq_id"] == "F017"
    assert ok(call("search_faqs", "ST004", "teen", query="what is the weather in Paris"))["results"] == []
    err(call("search_faqs", "ST004", "teen", query="   "), "invalid_request")
    err(call("search_faqs", "ST004", "teen"), "invalid_request")


def test_bad_arguments(call):
    err(call("list_sessions", "ST001", "teen", status="soon"), "invalid_request")
    err(call("list_students", "ST001", "teen", name=5), "invalid_request")
    err(call("get_roadmap", "ST001", "teen", student_id=7), "invalid_request")
