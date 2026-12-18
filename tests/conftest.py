import pytest

from alcovia.server import create_app


@pytest.fixture()
def log_path(tmp_path):
    return tmp_path / "actions_log.jsonl"


@pytest.fixture()
def client(log_path):
    app = create_app(log_path=log_path)
    return app.test_client()


@pytest.fixture()
def call(client):
    """call('list_sessions', 'P001', 'parent', student_id='ST001') -> parsed JSON response."""
    def _call(tool, caller_id, role, **args):
        resp = client.post(f"/tools/{tool}", json={"caller_id": caller_id, "role": role, "args": args})
        return resp.get_json()
    return _call


def ok(resp):
    assert resp["ok"] is True, resp
    return resp["data"]


def err(resp, code):
    assert resp["ok"] is False, resp
    assert resp["error"]["code"] == code, resp
    return resp["error"]["message"]
