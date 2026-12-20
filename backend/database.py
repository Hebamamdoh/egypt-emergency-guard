import json
import sqlite3
from pathlib import Path
from typing import Any

DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "emergency_guard.db"


class DatabaseManager:
    def __init__(self, db_path: Path | str = DEFAULT_DB):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS reports (
                    id TEXT PRIMARY KEY,
                    created TEXT NOT NULL,
                    type TEXT NOT NULL,
                    location TEXT NOT NULL,
                    lat REAL,
                    lon REAL,
                    geo_accuracy_m REAL,
                    geo_timestamp TEXT NOT NULL DEFAULT '',
                    geo_source TEXT NOT NULL DEFAULT 'manual',
                    live_sharing INTEGER NOT NULL DEFAULT 0,
                    live_expires_at TEXT NOT NULL DEFAULT '',
                    source_authority TEXT NOT NULL DEFAULT 'بلاغ مواطن مباشر (تجريبي)',
                    contact_method TEXT NOT NULL,
                    channels_json TEXT NOT NULL DEFAULT '[]',
                    attachments_json TEXT NOT NULL DEFAULT '[]',
                    reporter TEXT NOT NULL,
                    callback TEXT NOT NULL,
                    description TEXT NOT NULL,
                    assistive_needs TEXT NOT NULL DEFAULT '',
                    smoke INTEGER NOT NULL DEFAULT 0,
                    heat INTEGER NOT NULL DEFAULT 0,
                    people_inside INTEGER NOT NULL DEFAULT 0,
                    injuries INTEGER NOT NULL DEFAULT 0,
                    hazard_confirmed INTEGER NOT NULL DEFAULT 0,
                    smoke_sensor INTEGER NOT NULL DEFAULT 0,
                    heat_sensor INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    analysis_json TEXT NOT NULL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS location_pings (
                    ping_id TEXT PRIMARY KEY,
                    report_id TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    accuracy_m REAL,
                    source TEXT NOT NULL DEFAULT 'live_share',
                    note TEXT NOT NULL DEFAULT ''
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS accessibility_trials (
                    trial_id TEXT PRIMARY KEY,
                    recorded_at TEXT NOT NULL,
                    disability_group TEXT NOT NULL,
                    assistive_tool TEXT NOT NULL,
                    task_completed INTEGER NOT NULL,
                    completion_seconds REAL NOT NULL,
                    wcag_score INTEGER NOT NULL,
                    notes TEXT NOT NULL DEFAULT ''
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS audit_logs (
                    log_id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    details TEXT NOT NULL DEFAULT ''
                )
            """)
            self._migrate_reports_columns(conn)
            conn.commit()

    def _migrate_reports_columns(self, conn: sqlite3.Connection) -> None:
        existing = {row[1] for row in conn.execute("PRAGMA table_info(reports)").fetchall()}
        migrations = {
            "geo_accuracy_m": "REAL",
            "geo_timestamp": "TEXT NOT NULL DEFAULT ''",
            "geo_source": "TEXT NOT NULL DEFAULT 'manual'",
            "live_sharing": "INTEGER NOT NULL DEFAULT 0",
            "live_expires_at": "TEXT NOT NULL DEFAULT ''",
            "channels_json": "TEXT NOT NULL DEFAULT '[]'",
            "attachments_json": "TEXT NOT NULL DEFAULT '[]'",
            "smoke_sensor": "INTEGER NOT NULL DEFAULT 0",
            "heat_sensor": "INTEGER NOT NULL DEFAULT 0",
        }
        for col, ddl in migrations.items():
            if col not in existing:
                conn.execute(f"ALTER TABLE reports ADD COLUMN {col} {ddl}")

    def add_audit_log(self, log: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO audit_logs (
                    log_id, timestamp, actor, action, target_id, details
                ) VALUES (?, ?, ?, ?, ?, ?)
            """, (
                log["log_id"],
                log["timestamp"],
                log["actor"],
                log["action"],
                log["target_id"],
                log.get("details", ""),
            ))
            conn.commit()

    def list_audit_logs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_logs ORDER BY timestamp DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
        return [dict(r) for r in rows]

    def add_location_ping(self, ping: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO location_pings (
                    ping_id, report_id, recorded_at, lat, lon, accuracy_m, source, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                ping["ping_id"],
                ping["report_id"],
                ping["recorded_at"],
                float(ping["lat"]),
                float(ping["lon"]),
                float(ping["accuracy_m"]) if ping.get("accuracy_m") is not None else None,
                ping.get("source", "live_share"),
                ping.get("note", ""),
            ))
            conn.commit()

    def list_location_pings(self, report_id: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM location_pings WHERE report_id = ? ORDER BY recorded_at DESC",
                (report_id,),
            ).fetchall()
        return [dict(r) for r in rows]

    def upsert_report(self, report: dict[str, Any]) -> None:
        channels = report.get("communication_channels")
        if not channels and report.get("contact_method"):
            channels = [report["contact_method"]]
        attachments = report.get("attachments") or []
        with self._connect() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO reports (
                    id, created, type, location, lat, lon,
                    geo_accuracy_m, geo_timestamp, geo_source,
                    live_sharing, live_expires_at,
                    source_authority, contact_method, channels_json, attachments_json,
                    reporter, callback, description, assistive_needs,
                    smoke, heat, people_inside, injuries, hazard_confirmed,
                    smoke_sensor, heat_sensor,
                    status, decision, analysis_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                report["id"],
                report["created"],
                report["type"],
                report.get("location", ""),
                report.get("lat"),
                report.get("lon"),
                report.get("geo_accuracy_m"),
                report.get("geo_timestamp", ""),
                report.get("geo_source", "manual"),
                int(bool(report.get("live_sharing", False))),
                report.get("live_expires_at", ""),
                report.get("source_authority", "بلاغ مواطن مباشر (تجريبي)"),
                report.get("contact_method", channels[0] if channels else "مكالمة صوتية"),
                json.dumps(channels or [], ensure_ascii=False),
                json.dumps(attachments, ensure_ascii=False),
                report.get("reporter", ""),
                report.get("callback", ""),
                report.get("description", ""),
                report.get("assistive_needs", ""),
                int(bool(report.get("smoke"))),
                int(bool(report.get("heat"))),
                int(bool(report.get("people_inside"))),
                int(bool(report.get("injuries"))),
                int(bool(report.get("hazard_confirmed"))),
                int(bool(report.get("smoke_sensor"))),
                int(bool(report.get("heat_sensor"))),
                report.get("status", "تم استلام البلاغ"),
                report.get("decision", "لم تتم المراجعة البشرية بعد"),
                json.dumps(report.get("analysis", {}), ensure_ascii=False),
            ))
            conn.commit()

    def update_report_live_location(
        self,
        report_id: str,
        lat: float,
        lon: float,
        accuracy_m: float | None,
        timestamp: str,
        live_sharing: bool,
        expires_at: str = "",
    ) -> None:
        with self._connect() as conn:
            conn.execute("""
                UPDATE reports
                SET lat = ?, lon = ?, geo_accuracy_m = ?, geo_timestamp = ?,
                    geo_source = 'live_share', live_sharing = ?, live_expires_at = ?
                WHERE id = ?
            """, (
                float(lat),
                float(lon),
                float(accuracy_m) if accuracy_m is not None else None,
                timestamp,
                int(bool(live_sharing)),
                expires_at,
                report_id,
            ))
            conn.commit()

    def list_reports(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM reports ORDER BY created DESC, id DESC").fetchall()
        out = []
        for r in rows:
            keys = set(r.keys())
            channels = json.loads(r["channels_json"] or "[]") if "channels_json" in keys else []
            if not channels and r["contact_method"]:
                channels = [r["contact_method"]]
            attachments = json.loads(r["attachments_json"] or "[]") if "attachments_json" in keys else []
            out.append({
                "id": r["id"],
                "created": r["created"],
                "type": r["type"],
                "location": r["location"],
                "lat": r["lat"],
                "lon": r["lon"],
                "geo_accuracy_m": r["geo_accuracy_m"] if "geo_accuracy_m" in keys else None,
                "geo_timestamp": r["geo_timestamp"] if "geo_timestamp" in keys else "",
                "geo_source": r["geo_source"] if "geo_source" in keys else "manual",
                "live_sharing": bool(r["live_sharing"]) if "live_sharing" in keys else False,
                "live_expires_at": r["live_expires_at"] if "live_expires_at" in keys else "",
                "source_authority": r["source_authority"],
                "contact_method": r["contact_method"],
                "communication_channels": channels,
                "attachments": attachments,
                "reporter": r["reporter"],
                "callback": r["callback"],
                "description": r["description"],
                "assistive_needs": r["assistive_needs"],
                "smoke": bool(r["smoke"]),
                "heat": bool(r["heat"]),
                "people_inside": bool(r["people_inside"]),
                "injuries": bool(r["injuries"]),
                "hazard_confirmed": bool(r["hazard_confirmed"]),
                "smoke_sensor": bool(r["smoke_sensor"]) if "smoke_sensor" in keys else False,
                "heat_sensor": bool(r["heat_sensor"]) if "heat_sensor" in keys else False,
                "status": r["status"],
                "decision": r["decision"],
                "analysis": json.loads(r["analysis_json"] or "{}"),
            })
        return out

    def update_decision(self, report_id: str, decision: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE reports SET decision = ?, status = ? WHERE id = ?",
                (decision, decision, report_id),
            )
            conn.commit()

    def clear_reports(self) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM reports")
            conn.commit()

    def add_accessibility_trial(self, trial: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO accessibility_trials (
                    trial_id, recorded_at, disability_group, assistive_tool,
                    task_completed, completion_seconds, wcag_score, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                trial["trial_id"],
                trial["recorded_at"],
                trial["disability_group"],
                trial["assistive_tool"],
                int(bool(trial["task_completed"])),
                float(trial["completion_seconds"]),
                int(trial["wcag_score"]),
                trial.get("notes", ""),
            ))
            conn.commit()

    def list_accessibility_trials(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM accessibility_trials ORDER BY recorded_at DESC").fetchall()
        return [dict(r) for r in rows]
