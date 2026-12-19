"""Validate cross-message invariants in the shared HTTP v2 observation examples."""
import json
import re
from datetime import datetime
from pathlib import Path
from uuid import UUID

def fixture(name):
    return json.loads((Path("fixtures/drift-v1") / (name + ".json")).read_text())

poll = fixture("poll")
challenge = poll["drift"]
assert poll["changed"] is False and poll["jobs"] == []
assert fixture("poll-request")["driftVersion"] == challenge["version"] == 1
assert UUID(challenge["observationId"]).version == 4
for name in ("complete", "unknown"):
    report = fixture(name)
    assert report["manifestVersion"] == poll["manifestVersion"]
    assert report["version"] == 1 and report["mode"] == "system"
    assert report["result"] == name.upper()
    delta = datetime.fromisoformat(challenge["expiresAt"].replace("Z", "+00:00")) - datetime.fromisoformat(report["observedAt"].replace("Z", "+00:00"))
    assert 0 < delta.total_seconds() <= 300

complete = fixture("complete")
assert complete["unexpectedCount"] == 0 and len(complete["entries"]) == 1
entry = complete["entries"][0]
assert str(UUID(entry["jobId"])) == entry["jobId"]
assert re.fullmatch("[a-f0-9]{64}", entry["expected"]) and entry["observed"] == []
unknown = fixture("unknown")
assert unknown["reason"] == "NO_BASELINE" and not {"entries", "unexpectedCount"}.intersection(unknown)
for name in ("accepted", "duplicate"):
    assert fixture(name) == {"observationId": challenge["observationId"], "duplicate": name == "duplicate"}
