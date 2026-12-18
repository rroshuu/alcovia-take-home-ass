from conftest import err, ok

NAMES = {"list_students", "get_roadmap", "list_sessions", "get_progress", "search_faqs",
         "reschedule_session", "escalate_to_coach", "log_feedback"}


def test_tools_endpoint_describes_every_tool(client):
    tools = client.get("/tools").get_json()["tools"]
    assert {t["name"] for t in tools} == NAMES
    for t in tools:
        assert len(t["description"]) > 80
        assert t["input_schema"]["type"] == "object"
        assert "forbidden" in t["description"]


def test_action_tools_are_marked_as_actions(client):
    tools = {t["name"]: t for t in client.get("/tools").get_json()["tools"]}
    for name in ("reschedule_session", "escalate_to_coach", "log_feedback"):
        assert tools[name]["description"].startswith("ACTION")


def test_unknown_tool_and_malformed_bodies(client):
    assert client.post("/tools/delete_everything", json={}).get_json()["error"]["code"] == "not_found"
    for body in ("not json", "[]", "null"):
        r = client.post("/tools/list_students", data=body, content_type="application/json").get_json()
        assert r["ok"] is False and r["error"]["code"] == "invalid_request"
    r = client.post("/tools/list_students", json={"role": "parent"}).get_json()
    assert r["error"]["code"] == "invalid_request"
    r = client.post("/tools/list_students", json={"caller_id": "P001", "role": "parent", "args": [1]}).get_json()
    assert r["error"]["code"] == "invalid_request"


def test_missing_args_object_is_treated_as_empty(client):
    r = client.post("/tools/list_students", json={"caller_id": "P001", "role": "parent"}).get_json()
    assert ok(r)["students"][0]["student_id"] == "ST001"
