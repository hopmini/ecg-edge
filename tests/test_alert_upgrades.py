"""Rate evidence survives morphology; filters/export retain authoritative scope."""
import csv
from datetime import datetime, timezone
import io

import pytest

from application import database
from application.models import ECGAlert, Wearer
from application.services.alert_service import evaluate_anomaly
from tests.test_monitoring import monitoring, grant_access  # noqa: F401


@pytest.mark.parametrize("morphology", ["Q", "S", "V", "F"])
@pytest.mark.parametrize("bpm,expected", [(42, "BRADY"), (130, "TACHY"), (160, "TACHY")])
def test_rate_label_keeps_other_evidence_and_strongest_severity(morphology, bpm, expected):
    prediction = {"beat_class": morphology, "anomaly_type": "Synthetic morphology", "confidence": .8}
    result = evaluate_anomaly([prediction], bpm, hrv={"afib_suspect": True, "rmssd_ms": 140, "pnn50_pct": 60})
    assert result["beat_class"] == expected
    assert f"Nhóm {morphology}" in result["anomaly_type"]
    assert "AFIB_SUSPECT" in result["anomaly_type"]
    assert result["severity"] == "critical" and len(result["anomaly_type"]) <= 160
    assert prediction["anomaly_type"] == "Synthetic morphology"


def test_sqi_gate_and_boundary_rules_remain_explicit():
    prediction = {"beat_class": "V", "anomaly_type": "Synthetic morphology", "confidence": .8}
    for bpm in (42, 160):
        assert evaluate_anomaly([prediction], bpm, sqi_score=.1)["beat_class"] == "POOR_SIGNAL"
        assert evaluate_anomaly([prediction], bpm, sqi_score=.1, sqi_gate=False)["beat_class"] in ("BRADY", "TACHY")
    for bpm in (None, 50, 120):
        assert evaluate_anomaly([], bpm) is None
    assert evaluate_anomaly([prediction], 72)["beat_class"] == "V"
    assert evaluate_anomaly([prediction], 130)["severity"] == "critical"
    assert evaluate_anomaly([], 130)["severity"] == "warning"


def test_filters_pagination_count_and_export_share_scope(monitoring):
    client, _, monitor, _, wearer, person, *_ = monitoring
    grant_access(monitoring)
    stamp = datetime.now(timezone.utc)
    with database.SessionLocal() as db:
        other = Wearer(patient_code="PRIVATE", full_name="Unshared synthetic wearer")
        db.add(other)
        db.flush()
        private_id = other.id
        for i in range(65):
            db.add(ECGAlert(patient_id=person, beat_class="TACHY" if i < 55 else "BRADY",
                            origin="rule", severity="warning", status="new" if i % 2 else "resolved",
                            occurred_at=stamp, anomaly_type="Synthetic acceptance", note="=1+1"))
        db.add(ECGAlert(patient_id=private_id, beat_class="TACHY", origin="rule", severity="warning",
                        occurred_at=stamp, anomaly_type="Unshared evidence"))
        db.commit()
    path = "/api/v1/alerts"
    filters = {"beat_class": "TACHY", "status": "new", "source": "rule", "severity": "warning"}
    response = client.get(path, headers=monitor, params={**filters, "limit": 2})
    assert response.status_code == 200
    first = response.json()
    assert first["total"] == 27 and first["num_results"] == 2
    second = client.get(path, headers=monitor, params={**filters, "limit": 2, "offset": 2}).json()
    assert not {a["id"] for a in first["objects"]}.intersection(a["id"] for a in second["objects"])
    assert client.get(path + "/count", headers=monitor, params=filters).json() == {"total": 27, "new": 27}
    exported = client.get(path + "/export/csv", headers=monitor, params=filters)
    assert exported.status_code == 200 and exported.headers["cache-control"] == "no-store"
    rows = list(csv.DictReader(io.StringIO(exported.content.decode("utf-8-sig"))))
    assert len(rows) == 27
    assert all(row["BeatClass"] == "TACHY" and row["Status"] == "new" and row["Note"] == "'=1+1" for row in rows)
    for suffix in ("", "/count", "/export/csv"):
        for invalid in ({"beat_class": "invalid"}, {"severity": "invalid"},
                        {"since": "2026-01-01T00:00:00"},
                        {"since": "2026-02-01T00:00:00Z", "until": "2026-01-01T00:00:00Z"}):
            assert client.get(path + suffix, headers=monitor, params=invalid).status_code == 422
        assert client.get(path + suffix, headers=monitor, params={"patient_id": private_id}).status_code == 403
        assert client.get(path + suffix, params=filters).status_code == 401
    # Wearer export remains limited to own ECG; changing filters cannot widen access.
    assert client.get(path + "/count", headers=wearer, params={"beat_class": "TACHY"}).json()["total"] == 55
