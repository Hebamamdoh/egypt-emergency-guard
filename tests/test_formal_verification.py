from pathlib import Path

from backend.api import EmergencyBackendService
from backend.database import DatabaseManager
from backend.geo_sources import resolve_coordinates
from backend.justification_engine import (
    JustificationEngine,
    analyze_report,
    build_communication_plan,
    run_formal_verification_suite,
)


def test_application_and_sum_rules():
    eng = JustificationEngine()
    p1 = eng.apply("s₁", "t₁", "دخان", "احتمال حريق", ("بلاغ المواطن",))
    p2 = eng.apply("r₁", "t₂", "حرارة", "احتمال حريق", ("حساس الحرارة",))
    combined = eng.sum_terms([p1, p2])
    assert p1.term == "(s₁·t₁)"
    assert combined is not None
    assert combined.term == "((s₁·t₁) + (r₁·t₂))"
    assert combined.sound is True


def test_attachments_and_live_location_sharing(tmp_path: Path):
    db = DatabaseManager(tmp_path / "v08.db")
    svc = EmergencyBackendService(db=db, uploads_dir=tmp_path / "uploads")
    att = svc.save_attachment_bytes("smoke.png", b"fake-png-bytes", "image/png")
    assert att["kind"] == "image"

    created = svc.submit_report({
        "type": "حريق",
        "location": "المطرية — ميدان المطرية",
        "lat": 30.1219,
        "lon": 31.3136,
        "geo_source": "browser_geolocation",
        "live_sharing": True,
        "live_duration_minutes": 30,
        "communication_channels": ["بلاغ كتابي / محادثة نصية", "فيديو بلغة الإشارة المصرية"],
        "attachments": [att],
        "smoke": True,
        "description": "دخان كثيف",
    })
    assert created["live_sharing"] is True
    assert len(created["attachments"]) == 1

    ping = svc.push_live_location_ping(created["id"], 30.1235, 31.3150, accuracy_m=8.0, note="تحرك للمخرج")
    assert ping["lat"] == 30.1235
    pings = svc.list_location_pings(created["id"])
    assert len(pings) == 2

    svc.stop_live_location_sharing(created["id"])
    refreshed = [r for r in svc.list_reports() if r["id"] == created["id"]][0]
    assert refreshed["live_sharing"] is False


def test_contradiction_and_communication_plan():
    res = analyze_report({
        "type": "حريق",
        "location": "المطرية",
        "lat": 30.1219,
        "lon": 31.3136,
        "geo_source": "manual",
        "smoke": True,
        "smoke_sensor": True,
        "communication_channels": ["بلاغ كتابي / محادثة نصية"],
        "description": "لا يوجد دخان نهائيًا",
    })
    assert res["verification"]["consistent"] is False
    plan = build_communication_plan(["بلاغ كتابي / محادثة نصية", "فيديو بلغة الإشارة المصرية"])
    assert len(plan["protocols"]) == 2
    lat, lon, _ = resolve_coordinates("العباسية — جامعة عين شمس", None, None)
    assert round(lat, 2) == 30.08 and round(lon, 2) == 31.29


def test_formal_suite(tmp_path: Path):
    suite = run_formal_verification_suite()
    assert suite["all_passed"] is True


def test_positive_and_negative_introspection():
    eng = JustificationEngine()
    pos = eng.positive_introspection("t₁", "احتمال حريق", "pos", ("بلاغ المواطن",))
    assert pos.term == "pos_t₁"
    assert pos.sound is True
    neg_ok = eng.negative_introspection("e_0", "حريق", "neg", consistent=True)
    assert neg_ok.sound is True
    neg_conflict = eng.negative_introspection("e_0", "حريق", "neg", consistent=False)
    assert neg_conflict.sound is False
