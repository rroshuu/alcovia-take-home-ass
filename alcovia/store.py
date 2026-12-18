"""Loads the JSON files, cleans the known mess ONCE, and holds the mutable state.

Everything the tools return comes from this cleaned copy, so a data quirk is fixed
in exactly one place. Private fields (session `internal_note`, progress `logged_by`,
phone numbers, emails) are dropped here and never reach a tool.
"""
import json
import re
import threading
from datetime import date, datetime
from pathlib import Path

DMY = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")


def clean_name(name: str) -> str:
    """' aarav khanna' -> 'Aarav Khanna'. Names that already have casing are left alone."""
    name = " ".join(name.split())
    return name.title() if name == name.lower() else name


def clean_id(value: str) -> str:
    """'st003 ' -> 'ST003'."""
    return value.strip().upper()


def clean_date(value: str) -> str:
    """Progress dates arrive as 2026-12-05 or 17/12/2026. We read slashes as day/month/year
    (17/12/2026 can only be day-first, so the file's own evidence says dd/mm/yyyy)."""
    value = value.strip()
    m = DMY.match(value)
    if m:
        day, month, year = m.groups()
        value = f"{year}-{month}-{day}"
    return date.fromisoformat(value).isoformat()


class Store:
    def __init__(self, data_dir, log_path):
        self.data_dir = Path(data_dir)
        self.log_path = Path(log_path)
        self.lock = threading.RLock()
        self.reset()

    def _read(self, name):
        return json.loads((self.data_dir / name).read_text(encoding="utf-8"))

    def reset(self):
        """Restore the original dataset and empty the action log."""
        with self.lock:
            meta = self._read("meta.json")
            self.now = datetime.fromisoformat(meta["now"])
            self.tz = self.now.tzinfo  # fixed +05:30 offset, no tz database needed

            self.students = {
                s["student_id"]: {
                    "student_id": s["student_id"],
                    "name": clean_name(s["name"]),
                    "grade": s["grade"],
                    "coach_id": s["coach_id"],
                    "parent_ids": list(s["parent_ids"]),
                    "status": s["status"],
                }
                for s in self._read("students.json")
            }
            self.parents = {p["parent_id"]: set(p["student_ids"]) for p in self._read("parents.json")}
            self.coaches = {c["coach_id"]: set(c["student_ids"]) for c in self._read("coaches.json")}
            self.roadmaps = {r["student_id"]: r for r in self._read("roadmaps.json")}

            # Sessions: drop exact duplicate ids (S057 appears twice), move every time
            # to the program timezone, and keep ONLY the family-safe summary.
            self.sessions = {}
            for s in self._read("sessions.json"):
                if s["session_id"] in self.sessions:
                    continue
                self.sessions[s["session_id"]] = {
                    "session_id": s["session_id"],
                    "student_id": clean_id(s["student_id"]),
                    "mentor_id": s["mentor_id"],
                    "mentor_name": s["mentor_name"],
                    "type": s["type"],
                    "start": datetime.fromisoformat(s["start"]).astimezone(self.tz),
                    "duration_min": s["duration_min"],
                    "status": s["status"],
                    "summary": (s.get("summary_for_family") or "").strip() or None,
                }

            self.progress = [
                {
                    "log_id": p["log_id"],
                    "student_id": clean_id(p["student_id"]),
                    "date": clean_date(p["date"]),
                    "text": p["text"],
                }
                for p in self._read("progress_logs.json")
            ]

            # FAQs: where two entries ask the same question, only the most recently
            # updated one is current (F002/F017 reschedule rules, F003/F018 refunds).
            newest = {}
            for f in self._read("faqs.json"):
                key = " ".join(f["question"].lower().split())
                if key not in newest or f["updated_at"] > newest[key]["updated_at"]:
                    newest[key] = f
            self.faqs = sorted(newest.values(), key=lambda f: f["faq_id"])

            self.actions = []
            self._task_n = 0
            self._feedback_n = 0
            self.log_path.write_text("", encoding="utf-8")

    # ---- actions ----------------------------------------------------------------
    def record_action(self, action, **fields):
        entry = {"ts": self.now.isoformat(), "action": action, **fields}
        self.actions.append(entry)
        with self.log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
        return entry

    def next_task_id(self):
        self._task_n += 1
        return f"T-{self._task_n:04d}"

    def next_feedback_id(self):
        self._feedback_n += 1
        return f"FB-{self._feedback_n:04d}"
