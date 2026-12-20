from typing import Any

CAIRO_LANDMARKS: dict[str, tuple[float, float]] = {
    "ميدان التحرير — وسط القاهرة": (30.0444, 31.2357),
    "العباسية — جامعة عين شمس": (30.0772, 31.2859),
    "المطرية — ميدان المطرية": (30.1219, 31.3136),
    "مدينة نصر — شارع مصطفى النحاس": (30.0566, 31.3425),
    "مصر الجديدة — شارع الثورة": (30.0908, 31.3247),
    "المعادي — كورنيش النيل": (29.9602, 31.2569),
    "الجيزة — ميدان الجيزة": (30.0131, 31.2089),
}

AUTHORIZED_SOURCES: list[dict[str, str]] = [
    {
        "id": "EG-EMA",
        "name": "الهيئة العامة للأرصاد الجوية المصرية (EMA)",
        "domain": "الطقس والسيول والظواهر الجوية",
        "status": "مصدر مرجعي (بيانات تجريبية)",
        "updated_at": "2026-12-20 15:00 EET",
    },
    {
        "id": "EG-CAPMAS-GIS",
        "name": "الإطار الجغرافي المرجعي المعتمد (نطاق المدن الكبرى)",
        "domain": "الإحداثيات ونقاط الدعم الطوارئ",
        "status": "مصدر مرجعي (بيانات تجريبية)",
        "updated_at": "2026-12-20 15:00 EET",
    },
    {
        "id": "EG-HEALTH-DIR",
        "name": "دليل نقاط الإسعاف والحماية المدنية الاسترشادي",
        "domain": "توجيه الفرق الميدانية",
        "status": "مرجع توضيحي غير متصل بالشبكة الفعلية",
        "updated_at": "2026-12-20 15:00 EET",
    },
]


def resolve_coordinates(location: str, lat: float | None, lon: float | None) -> tuple[float, float, str]:
    if lat is not None and lon is not None:
        return float(lat), float(lon), "إحداثيات محددة"
    loc_clean = (location or "").strip()
    for key, coords in CAIRO_LANDMARKS.items():
        if loc_clean and (loc_clean in key or key in loc_clean):
            return coords[0], coords[1], f"مطابقة مرجعية: {key}"
    return 30.0444, 31.2357, "افتراضي القاهرة الكبرى"


def build_map_records(reports: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows = []
    for r in reports:
        if r.get("lat") is None or r.get("lon") is None:
            continue
        an = r.get("analysis", {})
        ver = an.get("verification", {})
        live_flag = "مباشر" if r.get("live_sharing") else "ثابت"
        rows.append({
            "id": r["id"],
            "type": r["type"],
            "location": r.get("location", ""),
            "lat": float(r["lat"]),
            "lon": float(r["lon"]),
            "live": live_flag,
            "priority": an.get("priority", ""),
            "consistent": "متسق" if ver.get("consistent", True) else "تعارض",
            "channels": ", ".join(r.get("communication_channels") or [r.get("contact_method", "")]),
        })
    return rows
