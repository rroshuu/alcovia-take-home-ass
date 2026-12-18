"""HTTP layer: envelope handling only. All rules live in access.py and tools.py."""
import logging
from pathlib import Path

from flask import Flask, jsonify, request

from .access import identify
from .errors import ToolError
from .registry import TOOL_SPECS
from .store import Store
from .tools import TOOLS

ROOT = Path(__file__).resolve().parent.parent
log = logging.getLogger("alcovia")


def _error(code, message, status=200):
    return jsonify({"ok": False, "error": {"code": code, "message": message}}), status


def create_app(data_dir=None, log_path=None):
    app = Flask(__name__)
    app.json.sort_keys = False
    store = Store(data_dir or ROOT / "data", log_path or ROOT / "actions_log.jsonl")

    @app.get("/")
    def index():
        return jsonify({
            "service": "Alcovia tool layer",
            "tools_list": "GET /tools",
            "call_a_tool": "POST /tools/<tool_name>",
            "reset": "POST /reset",
        })

    @app.get("/tools")
    def list_tools():
        return jsonify({"tools": TOOL_SPECS})

    @app.post("/reset")
    def reset():
        with store.lock:
            store.reset()
        return jsonify({"ok": True, "data": {"message": "Dataset restored and action log cleared."}})

    @app.post("/tools/<name>")
    def call_tool(name):
        if name not in TOOLS:
            return _error("not_found", f"Unknown tool '{name}'. See GET /tools.", 404)
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            return _error("invalid_request", "Body must be a JSON object with caller_id, role and args.")
        args = body.get("args", {})
        try:
            with store.lock:
                caller = identify(store, body.get("caller_id"), body.get("role"))
                data = TOOLS[name](store, caller, args)
            return jsonify({"ok": True, "data": data})
        except ToolError as err:
            return _error(err.code, err.message)
        except Exception:  # never leak internals to a model
            log.exception("tool %s crashed", name)
            return _error("invalid_request", "The request could not be processed.", 500)

    return app
