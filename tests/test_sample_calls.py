"""The brief's own examples must come back exactly as shown (ids aside)."""
import json
from pathlib import Path

import pytest

SAMPLES = json.loads((Path(__file__).parent.parent / "data" / "sample_calls.json").read_text())


@pytest.mark.parametrize("sample", SAMPLES, ids=[s["tool"] for s in SAMPLES])
def test_sample(client, sample):
    client.post("/reset")
    req = sample["request"]
    got = client.post(f"/tools/{sample['tool']}", json=req).get_json()
    if sample["tool"] == "search_faqs":
        # the brief only requires the right entry FIRST; extra relevant entries are allowed
        assert got["ok"] and got["data"]["results"][0] == sample["response"]["data"]["results"][0]
    else:
        assert got == sample["response"]
