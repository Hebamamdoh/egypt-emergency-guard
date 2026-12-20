import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend.database import DatabaseManager
from backend.geo_sources import AUTHORIZED_SOURCES, resolve_coordinates
from backend.justification_engine import (
    analyze_report,
    build_communication_plan,
    run_formal_verification_suite,
)

try:
    from fastapi import FastAPI
    from pydantic import BaseModel
    FASTAPI_AVAILABLE = True
except ImportError:  # pragma: no cover
    FASTAPI_AVAILABLE = False

UPLOADS_DIR = Path(__file__).resolve().parent.parent / "uploads"
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".webm"}
MAX_ATTACHMENT_BYTES = 25 * 1024 * 1024


def sanitize_filename(name: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9._-]", "_", name or "attachment")
    return clean[:80] or "attachment"


class EmergencyBackendService:
    def __init__(self, db: DatabaseManager | None = None, uploads_dir: Path | str = UPLOADS_DIR):
        self.db = db or DatabaseManager()
        self.uploads_dir = Path(uploads_dir)
        self.uploads_dir.mkdir(parents=True, exist_ok=True)

    def _log(self, actor: str, action: str, target_id: str, details: str = "") -> None:
        self.db.add_audit_log({
            "log_id": "AUD-" + uuid4().hex[:8].upper(),
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "actor": actor,
            "action": action,
            "target_id": target_id,
            "details": details,
        })

    def save_attachment_bytes(self, filename: str, content: bytes, mime_type: str = "") -> dict[str, Any]:
        if len(content) > MAX_ATTACHMENT_BYTES:
            raise ValueError("حجم المرفق يتجاوز الحد المسموح (25 ميجابايت).")
        ext = Path(filename or "file").suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise ValueError("صيغة المرفق غير مدعومة.")
        stored_name = f"{uuid4().hex[:10]}_{sanitize_filename(Path(filename).stem)}{ext}"
        dest = self.uploads_dir / stored_name
        dest.write_bytes(content)
        kind = "video" if ext in {".mp4", ".mov", ".webm"} else "image"
        return {
            "name": filename or stored_name,
            "stored_path": str(dest),
            "kind": kind,
            "mime_type": mime_type or kind,
            "size_bytes": len(content),
        }

    def submit_report(self, payload: dict[str, Any], actor: str = "مواطن / واجهة") -> dict[str, Any]:
        lat, lon, geo_note = resolve_coordinates(
            payload.get("location", ""),
            payload.get("lat"),
            payload.get("lon"),
        )
        channels = payload.get("communication_channels")
        if not channels:
            channels = [payload.get("contact_method") or "مكالمة صوتية"]
        comm_plan = build_communication_plan(channels, payload.get("assistive_needs", ""))
        geo_source = payload.get("geo_source") or "browser_geolocation"
        geo_accuracy_m = payload.get("geo_accuracy_m")
        geo_timestamp = payload.get("geo_timestamp") or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        live_sharing = bool(payload.get("live_sharing", True))
        live_minutes = int(payload.get("live_duration_minutes") or 30)
        live_expires_at = (
            (datetime.now() + timedelta(minutes=live_minutes)).strftime("%Y-%m-%d %H:%M:%S")
            if live_sharing else ""
        )
        attachments = payload.get("attachments") or []

        report_id = payload.get("id") or ("EG-" + uuid4().hex[:8].upper())
        report = {
            "id": report_id,
            "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "type": payload["type"],
            "location": (payload.get("location") or "").strip(),
            "lat": lat,
            "lon": lon,
            "geo_accuracy_m": float(geo_accuracy_m) if geo_accuracy_m is not None else None,
            "geo_timestamp": geo_timestamp,
            "geo_source": geo_source,
            "live_sharing": live_sharing,
            "live_expires_at": live_expires_at,
            "source_authority": payload.get("source_authority") or f"بلاغ مواطن ({geo_note} | {geo_source})",
            "contact_method": channels[0],
            "communication_channels": channels,
            "attachments": attachments,
            "accessibility_profile": payload.get("accessibility_profile") or {},
            "reporter": (payload.get("reporter") or "").strip(),
            "callback": (payload.get("callback") or "").strip(),
            "description": (payload.get("description") or "").strip(),
            "assistive_needs": (payload.get("assistive_needs") or comm_plan["evacuation_note"]).strip(),
            "smoke": bool(payload.get("smoke", False)),
            "heat": bool(payload.get("heat", False)),
            "people_inside": bool(payload.get("people_inside", False)),
            "injuries": bool(payload.get("injuries", False)),
            "hazard_confirmed": bool(payload.get("hazard_confirmed", False)),
            "smoke_sensor": bool(payload.get("smoke_sensor", False)),
            "heat_sensor": bool(payload.get("heat_sensor", False)),
            "status": "تم استلام البلاغ مع مشاركة موقع مباشرة" if live_sharing else "تم استلام البلاغ عبر طبقة الخادم الخلفي",
            "decision": "لم تتم المراجعة البشرية بعد",
        }
        report["analysis"] = analyze_report(report)
        self.db.upsert_report(report)
        self.db.add_location_ping({
            "ping_id": "PNG-" + uuid4().hex[:8].upper(),
            "report_id": report_id,
            "recorded_at": report["created"],
            "lat": lat,
            "lon": lon,
            "accuracy_m": report["geo_accuracy_m"],
            "source": geo_source,
            "note": "إحداثيات تسجيل البلاغ",
        })
        self._log(
            actor,
            "SUBMIT_REPORT",
            report_id,
            f"{report['type']} | مرفقات={len(attachments)} | مباشر={live_sharing} | {report['analysis']['priority']}",
        )
        return report

    def push_live_location_ping(
        self,
        report_id: str,
        lat: float,
        lon: float,
        accuracy_m: float | None = 10.0,
        duration_minutes: int = 30,
        note: str = "تحديث موقع مباشر",
        actor: str = "مشاركة موقع مباشرة",
    ) -> dict[str, Any]:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        expires = (datetime.now() + timedelta(minutes=int(duration_minutes))).strftime("%Y-%m-%d %H:%M:%S")
        self.db.update_report_live_location(report_id, lat, lon, accuracy_m, ts, True, expires)
        ping = {
            "ping_id": "PNG-" + uuid4().hex[:8].upper(),
            "report_id": report_id,
            "recorded_at": ts,
            "lat": float(lat),
            "lon": float(lon),
            "accuracy_m": accuracy_m,
            "source": "live_share",
            "note": note,
        }
        self.db.add_location_ping(ping)
        self._log(actor, "LIVE_LOCATION_PING", report_id, f"({lat:.4f}, {lon:.4f}) ±{accuracy_m}م")
        return ping

    def stop_live_location_sharing(self, report_id: str, actor: str = "مقدم البلاغ") -> None:
        reports = [r for r in self.db.list_reports() if r["id"] == report_id]
        if not reports:
            return
        r = reports[0]
        r["live_sharing"] = False
        r["live_expires_at"] = ""
        self.db.upsert_report(r)
        self._log(actor, "STOP_LIVE_SHARE", report_id, "إيقاف مشاركة الموقع المباشر")

    def list_location_pings(self, report_id: str) -> list[dict[str, Any]]:
        return self.db.list_location_pings(report_id)

    def seed_jury_conflict_scenario(self) -> dict[str, Any]:
        return self.submit_report({
            "id": "EG-JURY-10",
            "type": "حريق",
            "location": "العباسية — جامعة عين شمس",
            "lat": 30.0772,
            "lon": 31.2859,
            "geo_accuracy_m": 12.0,
            "geo_source": "browser_geolocation",
            "live_sharing": True,
            "live_duration_minutes": 45,
            "source_authority": "سيناريو تحكيم حي v1.3",
            "communication_channels": ["بلاغ كتابي / محادثة نصية", "فيديو بلغة الإشارة المصرية"],
            "reporter": "سيناريو لجنة التحكيم",
            "assistive_needs": "مترجم إشارة + تأكيد مسار إخلاء خالٍ من العوائق",
            "smoke": True,
            "smoke_sensor": True,
            "heat": True,
            "heat_sensor": True,
            "people_inside": True,
            "description": "لا يوجد دخان في الموقع نهائيًا ولكن توجد حرارة مرتفعة.",
        }, actor="عرض لجنة التحكيم")

    def list_reports(self) -> list[dict[str, Any]]:
        return self.db.list_reports()

    def review_report(self, report_id: str, decision: str, actor: str = "مراجع غرفة العمليات") -> None:
        self.db.update_decision(report_id, decision)
        self._log(actor, "REVIEW_DECISION", report_id, decision)

    def reset_reports(self, actor: str = "مشرف النظام") -> None:
        self.db.clear_reports()
        self._log(actor, "CLEAR_REPORTS", "ALL", "تم مسح سجل البلاغات التجريبية")

    def seed_demo_reports(self) -> None:
        samples = [
            {
                "id": "EG-1001",
                "type": "حريق",
                "location": "المطرية — ميدان المطرية",
                "lat": 30.1219,
                "lon": 31.3136,
                "geo_accuracy_m": 12.0,
                "geo_source": "browser_geolocation",
                "live_sharing": True,
                "live_duration_minutes": 30,
                "communication_channels": ["بلاغ كتابي / محادثة نصية", "فيديو بلغة الإشارة المصرية"],
                "reporter": "مستخدم يفضل التواصل الكتابي",
                "description": "رصد دخان داخل الممر ولا أستطيع الاعتماد على الإنذار الصوتي.",
                "assistive_needs": "تواصل كتابي فوري + مترجم إشارة",
                "smoke": True, "smoke_sensor": True, "heat": True, "people_inside": True,
            },
            {
                "id": "EG-1002",
                "type": "حالة طبية طارئة",
                "location": "مدينة نصر — شارع مصطفى النحاس",
                "lat": 30.0566,
                "lon": 31.3425,
                "geo_source": "browser_geolocation",
                "live_sharing": True,
                "communication_channels": ["قارئ شاشة / أوامر صوتية", "توافق برايل الإلكتروني"],
                "reporter": "مستخدم يعتمد على قارئ الشاشة",
                "description": "إغماء مفاجئ وأحتاج توجيهًا صوتيًا وتأكيدًا عند الوصول.",
                "assistive_needs": "تأكيد صوتي + نقطة التقاء واضحة",
                "injuries": True, "people_inside": True,
            },
            {
                "id": "EG-1003",
                "type": "انهيار مبنى",
                "location": "مصر الجديدة — شارع الثورة",
                "lat": 30.0908,
                "lon": 31.3247,
                "geo_source": "map_pin",
                "communication_channels": ["أزرار كبيرة / تقليل الخطوات", "رسائل جاهزة / رموز وصور"],
                "reporter": "مرافق في الموقع",
                "description": "وجود شخص في الطابق الثاني ويحتاج إخلاءً بمعدات مناسبة.",
                "assistive_needs": "معدات إخلاء + التحقق من المداخل",
                "hazard_confirmed": True, "people_inside": True,
            },
        ]
        for s in samples:
            self.submit_report(s, actor="بيانات عرض تجريبية")

    def get_system_metrics(self) -> dict[str, Any]:
        reports = self.list_reports()
        trials = self.list_accessibility_trials()
        ver = self.formal_verification_report()
        urgent = sum(1 for r in reports if "الأولى" in r.get("analysis", {}).get("priority", ""))
        conflicts = sum(1 for r in reports if not r.get("analysis", {}).get("verification", {}).get("consistent", True))
        live = sum(1 for r in reports if r.get("live_sharing"))
        media = sum(len(r.get("attachments") or []) for r in reports)
        wcag_avg = round(sum(t["wcag_score"] for t in trials) / len(trials), 1) if trials else 0.0
        return {
            "version": "1.3.0",
            "total_reports": len(reports),
            "priority_1_count": urgent,
            "conflict_count": conflicts,
            "live_sharing_count": live,
            "attachments_count": media,
            "accessibility_trials_count": len(trials),
            "avg_wcag_score": wcag_avg,
            "formal_verification_passed": f"{ver['passed_count']}/{ver['total_count']}",
        }

    def log_accessibility_trial(self, trial: dict[str, Any], actor: str = "باحث الإتاحة") -> dict[str, Any]:
        record = {
            "trial_id": trial.get("trial_id") or ("TR-" + uuid4().hex[:6].upper()),
            "recorded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "disability_group": trial["disability_group"],
            "assistive_tool": trial["assistive_tool"],
            "task_completed": bool(trial["task_completed"]),
            "completion_seconds": float(trial["completion_seconds"]),
            "wcag_score": int(trial["wcag_score"]),
            "notes": (trial.get("notes") or "").strip(),
        }
        self.db.add_accessibility_trial(record)
        self._log(actor, "LOG_ACCESSIBILITY_TRIAL", record["trial_id"], f"{record['disability_group']} | WCAG={record['wcag_score']}")
        return record

    def list_accessibility_trials(self) -> list[dict[str, Any]]:
        return self.db.list_accessibility_trials()

    def list_audit_logs(self, limit: int = 100) -> list[dict[str, Any]]:
        return self.db.list_audit_logs(limit=limit)

    def authorized_sources(self) -> list[dict[str, str]]:
        return AUTHORIZED_SOURCES

    def formal_verification_report(self) -> dict[str, Any]:
        return run_formal_verification_suite()

    def export_jury_brief_markdown(self) -> str:
        metrics = self.get_system_metrics()
        reports = self.list_reports()
        lines = [
            "# تقرير تحكيم — EGYPT EMERGENCY-GUARD v1.3",
            f"- تاريخ التوليد: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            f"- إجمالي البلاغات: {metrics['total_reports']}",
            f"- بلاغات الأولوية الأولى: {metrics['priority_1_count']}",
            f"- حالات التعارض المكتشفة: {metrics['conflict_count']}",
            f"- التحقق الصوري J4-Lite: {metrics['formal_verification_passed']} ناجح",
            f"- متوسط درجة التوافق WCAG: {metrics['avg_wcag_score']}",
            "",
            "## ملخص البلاغات",
        ]
        for r in reports[:20]:
            an = r.get("analysis", {})
            chs = "، ".join(r.get("communication_channels") or [r.get("contact_method", "")])
            lines.append(
                f"- **{r['id']}** ({r['type']} — وسائل: {chs} — مرفقات: {len(r.get('attachments') or [])} — مباشر: {'نعم' if r.get('live_sharing') else 'لا'}): "
                f"{an.get('priority', '')} | القرار: {r['decision']}"
            )
        return chr(10).join(lines)

    def export_jury_bundle_json(self) -> str:
        payload = {
            "system": "EGYPT EMERGENCY-GUARD v1.3",
            "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "metrics": self.get_system_metrics(),
            "verification": self.formal_verification_report(),
            "reports": self.list_reports(),
            "accessibility_trials": self.list_accessibility_trials(),
            "audit_logs": self.list_audit_logs(limit=100),
        }
        return json.dumps(payload, ensure_ascii=False, indent=2)


if FASTAPI_AVAILABLE:
    app = FastAPI(title="EGYPT EMERGENCY-GUARD Backend API", version="1.3.0")
    service = EmergencyBackendService()

    class ReportIn(BaseModel):
        type: str
        location: str = ""
        lat: float | None = None
        lon: float | None = None
        geo_accuracy_m: float | None = None
        geo_timestamp: str = ""
        geo_source: str = "browser_geolocation"
        live_sharing: bool = True
        live_duration_minutes: int = 30
        source_authority: str = "API Client"
        contact_method: str = "مكالمة صوتية"
        communication_channels: list[str] = []
        attachments: list[dict[str, Any]] = []
        accessibility_profile: dict[str, Any] = {}
        reporter: str = ""
        callback: str = ""
        description: str = ""
        assistive_needs: str = ""
        smoke: bool = False
        heat: bool = False
        people_inside: bool = False
        injuries: bool = False
        hazard_confirmed: bool = False
        smoke_sensor: bool = False
        heat_sensor: bool = False

    class LivePingIn(BaseModel):
        lat: float
        lon: float
        accuracy_m: float | None = 10.0
        duration_minutes: int = 30
        note: str = "تحديث موقع مباشر"

    class DecisionIn(BaseModel):
        decision: str

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "service": "emergency-guard-backend", "version": "1.3.0"}

    @app.get("/metrics")
    def get_metrics() -> dict[str, Any]:
        return service.get_system_metrics()

    @app.get("/reports")
    def get_reports() -> list[dict[str, Any]]:
        return service.list_reports()

    @app.post("/reports")
    def post_report(item: ReportIn) -> dict[str, Any]:
        return service.submit_report(item.model_dump())

    @app.post("/reports/{report_id}/live-location")
    def post_live_location(report_id: str, body: LivePingIn) -> dict[str, Any]:
        return service.push_live_location_ping(
            report_id=report_id,
            lat=body.lat,
            lon=body.lon,
            accuracy_m=body.accuracy_m,
            duration_minutes=body.duration_minutes,
            note=body.note,
        )

    @app.patch("/reports/{report_id}/decision")
    def patch_decision(report_id: str, body: DecisionIn) -> dict[str, str]:
        service.review_report(report_id, body.decision)
        return {"id": report_id, "decision": body.decision}

    @app.get("/sources")
    def get_sources() -> list[dict[str, str]]:
        return service.authorized_sources()

    @app.get("/verification")
    def get_verification() -> dict[str, Any]:
        return service.formal_verification_report()
