import json
import sys
from pathlib import Path
from datetime import datetime
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.api import EmergencyBackendService
from backend.geo_sources import CAIRO_LANDMARKS, build_map_records
from backend.justification_engine import CHANNEL_PROTOCOLS

st.set_page_config(
    page_title="EGYPT EMERGENCY-GUARD | v1.3",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

service = EmergencyBackendService()

ACCESS_PRESETS = {
    "قياسي": {
        "high_contrast": False,
        "large_text": False,
        "reduced_motion": False,
        "voice_auto": False,
        "visual_alert": False,
        "one_tap": False,
        "channels": ["بلاغ كتابي / محادثة نصية"],
        "mobility_aid": "لا يوجد",
        "needs_note": "",
    },
    "مكفوفون / ضعف بصر شديد": {
        "high_contrast": True,
        "large_text": True,
        "reduced_motion": True,
        "voice_auto": True,
        "visual_alert": False,
        "one_tap": True,
        "channels": ["قارئ شاشة / أوامر صوتية", "توافق برايل الإلكتروني"],
        "mobility_aid": "عصا بيضاء / مرافق صوتي",
        "needs_note": "توجيه صوتي واضح + تعريف فوري عند الوصول",
    },
    "صم / ضعف سمع": {
        "high_contrast": False,
        "large_text": True,
        "reduced_motion": False,
        "voice_auto": False,
        "visual_alert": True,
        "one_tap": True,
        "channels": ["بلاغ كتابي / محادثة نصية", "فيديو بلغة الإشارة المصرية"],
        "mobility_aid": "لا يوجد",
        "needs_note": "تنبيه مرئي/اهتزازي + مترجم لغة إشارة مصرية",
    },
    "إعاقة حركية": {
        "high_contrast": False,
        "large_text": True,
        "reduced_motion": True,
        "voice_auto": False,
        "visual_alert": True,
        "one_tap": True,
        "channels": ["أزرار كبيرة / تقليل الخطوات", "رسائل جاهزة / رموز وصور"],
        "mobility_aid": "كرسي متحرك / يحتاج مصعدًا أو منحدرًا",
        "needs_note": "تأكيد مسار إخلاء خالٍ من العوائق والمصاعد",
    },
    "صعوبات كلام وتواصل": {
        "high_contrast": False,
        "large_text": True,
        "reduced_motion": False,
        "voice_auto": False,
        "visual_alert": True,
        "one_tap": True,
        "channels": ["رسائل جاهزة / رموز وصور", "بلاغ كتابي / محادثة نصية"],
        "mobility_aid": "مرافق تواصل",
        "needs_note": "رسائل جاهزة بدون إلزام بالتحدث",
    },
    "إعاقة مزدوجة": {
        "high_contrast": True,
        "large_text": True,
        "reduced_motion": True,
        "voice_auto": True,
        "visual_alert": True,
        "one_tap": True,
        "channels": ["توافق برايل الإلكتروني", "قارئ شاشة / أوامر صوتية", "أزرار كبيرة / تقليل الخطوات"],
        "mobility_aid": "كرسي متحرك + مرافق معتمد",
        "needs_note": "إخلاء بمساعدة مباشرة + إشارات لمسية واضحة",
    },
}

for k, v in {
    "access_preset": "قياسي",
    "high_contrast": False,
    "large_text": False,
    "reduced_motion": False,
    "voice_enabled": True,
    "visual_alert": False,
    "one_tap_mode": False,
    "mobility_aid": "لا يوجد",
    "geo_lat": 30.0444,
    "geo_lon": 31.2357,
    "geo_accuracy": None,
    "geo_timestamp": "",
    "geo_source": "auto_pending",
    "geo_status": "بانتظار التحديد التلقائي من المتصفح أو الخريطة",
    "selected_channels": ["بلاغ كتابي / محادثة نصية"],
}.items():
    if k not in st.session_state:
        st.session_state[k] = v

def apply_preset():
    cfg = ACCESS_PRESETS[st.session_state.access_preset]
    for key in ("high_contrast", "large_text", "reduced_motion", "visual_alert", "mobility_aid"):
        st.session_state[key] = cfg[key]
    st.session_state.voice_enabled = cfg["voice_auto"] or st.session_state.voice_enabled
    st.session_state.one_tap_mode = cfg["one_tap"]
    st.session_state.selected_channels = list(cfg["channels"])
    st.session_state.f_needs = cfg["needs_note"]


def flash(msg: str):
    """رسالة تبقى ظاهرة ومنطوقة بعد إعادة تشغيل الصفحة."""
    st.session_state["_flash"] = msg
    st.rerun()


# إبقاء اختيارات المستخدم عند التنقل بين الصفحات
for key in ("selected_channels", "mobility_aid"):
    st.session_state[key] = st.session_state[key]

if st.session_state.pop("_clear_form", False):
    for key in [k for k in st.session_state if str(k).startswith("f_")]:
        del st.session_state[key]
    st.session_state.upload_n = st.session_state.get("upload_n", 0) + 1


def speak_and_vibrate(text: str):
    if not text:
        return
    safe = json.dumps(text, ensure_ascii=False)
    speak_js = (
        f"if ('speechSynthesis' in window) {{ window.speechSynthesis.cancel(); "
        f"const u = new SpeechSynthesisUtterance({safe}); u.lang = 'ar-EG'; window.speechSynthesis.speak(u); }}"
        if st.session_state.voice_enabled else ""
    )
    vib_js = (
        "if ('vibrate' in navigator) { navigator.vibrate([250, 120, 250]); }"
        if st.session_state.visual_alert else ""
    )
    components.html(
        f"""
        <div aria-live="assertive" role="status" style="position:absolute;left:-9999px;">{text}</div>
        <script>(function(){{ {speak_js} {vib_js} }})();</script>
        """,
        height=0,
    )


geo_component = components.declare_component("geo_locator", path=str(Path(__file__).parent / "geo"))


def render_geolocation_widget():
    st.markdown("### موقعك")
    pos = geo_component(key="geo", default=None)
    if pos and pos["ts"] != st.session_state.get("_geo_ts"):
        st.session_state.update(
            _geo_ts=pos["ts"], geo_lat=pos["lat"], geo_lon=pos["lon"], geo_accuracy=pos["acc"],
            geo_source="browser_geolocation", geo_timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            geo_status="تم التحديد من المتصفح",
        )


hc = st.session_state.high_contrast
bg, surface, fg, line = ("#000000", "#000000", "#FEF08A", "#FACC15") if hc else ("#0B1120", "#111827", "#F8FAFC", "#334155")
font_sz = "120%" if st.session_state.large_text else "100%"
motion = "*, *::before, *::after { transition: none !important; animation: none !important; }" if st.session_state.reduced_motion else ""

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;600;700;800&display=swap');
html {{ font-size: {font_sz}; }}
.stApp, .stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp p, .stApp label, .stApp button, .stApp input, .stApp textarea {{ font-family: 'Cairo', sans-serif; }}
[data-testid="stAppViewContainer"], [data-testid="stHeader"] {{ background: {bg}; color: {fg}; }}
section[data-testid="stSidebar"] {{ background: {surface}; border: 1px solid {line}; }}
[data-testid="stMain"], [data-testid="stSidebarContent"] {{ direction: rtl; text-align: right; }}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .stApp p, .stApp label {{ color: {fg}; }}
div[data-baseweb="input"] > div, div[data-baseweb="select"] > div, div[data-baseweb="textarea"], textarea, input {{ background: {surface} !important; color: {fg} !important; }}
div[data-baseweb="input"], div[data-baseweb="select"] > div, div[data-baseweb="textarea"], [data-testid="stForm"] {{ border-color: {line} !important; }}
.stButton button, .stFormSubmitButton button, .stDownloadButton button {{ min-height: 48px; border-radius: 10px; font-weight: 700; background: {surface}; color: {fg}; border: 1px solid {line}; }}
.stApp button[kind^="primary"] {{ background: #B91C1C; border: 2px solid {"#FACC15" if hc else "#F87171"}; min-height: 64px; }}
.stApp button[kind^="primary"] p {{ color: #fff; font-size: 1.1rem; }}
button:focus-visible, input:focus-visible, textarea:focus-visible {{ outline: 3px solid #f59e0b !important; outline-offset: 2px; }}
.hero {{ border-bottom: 3px solid #C59B27; padding-bottom: .8rem; margin-bottom: 1rem; }}
.hero h1 {{ font-size: 1.9rem; font-weight: 800; margin: 0; padding: 0; }}
.hero p {{ margin: .2rem 0 .8rem; }}
.numbers {{ display: flex; gap: .6rem; flex-wrap: wrap; }}
.numbers a {{ flex: 1; min-width: 8rem; text-align: center; border: 2px solid {line}; border-radius: 12px; padding: .5rem; color: {fg} !important; text-decoration: none; background: {surface}; }}
.numbers b {{ display: block; font-size: 2rem; line-height: 1.3; direction: ltr; }}
.visual-alert {{ background: #fef2f2; color: #7f1d1d; border: 3px solid #dc2626; border-radius: 12px; padding: .75rem 1rem; font-weight: 800; margin-bottom: .8rem; }}
.step-box, .math-rtl {{ background: {surface}; border: 1px solid {line}; border-radius: 10px; padding: .7rem .9rem; margin-bottom: .5rem; }}
.math-rtl {{ direction: ltr; text-align: center; }}
{motion}
</style>
""", unsafe_allow_html=True)


metrics = service.get_system_metrics()
reports = service.list_reports()
trials = service.list_accessibility_trials()
ver_suite = service.formal_verification_report()

with st.sidebar:
    st.markdown("### 🛡️ EGYPT EMERGENCY-GUARD")
    st.caption("الإصدار v1.3 — إتاحة شاملة لذوي الإعاقة")
    page = st.radio(
        "التنقل",
        [
            "تقديم بلاغ طوارئ",
            "غرفة العمليات والموقع المباشر",
            "محرك منطق التبرير – كيف توصل النظام إلى قراره؟",
            "نظام الاستغاثة الشامل",
            "الجاهزية والامتثال وسجل التدقيق",
        ],
    )
    st.divider()
    st.markdown("#### ♿ ملف إتاحة ذوي الإعاقة")
    st.selectbox("نمط سريع", list(ACCESS_PRESETS), key="access_preset", on_change=apply_preset)
    st.toggle("تباين فائق (مكفوفون / ضعف بصر)", key="high_contrast")
    st.toggle("تكبير الخط والأزرار", key="large_text")
    st.toggle("تقليل الحركة والوميض", key="reduced_motion")
    st.toggle("قراءة صوتية تلقائية", key="voice_enabled")
    st.toggle("تنبيه مرئي واهتزازي (صم / سمع)", key="visual_alert")
    st.toggle("إرسال استغاثة سريع (ضغطة واحدة)", key="one_tap_mode")

    if st.button("🔊 قراءة ملخص الصفحة", use_container_width=True):
        speak_and_vibrate(f"أنت في قسم {page}. النمط الحالي: {st.session_state.access_preset}.")
    st.divider()
    if st.button("⚡ سيناريو تحكيم حي v1.3", use_container_width=True):
        created = service.seed_jury_conflict_scenario()
        flash(f"تم تسجيل {created['id']} مع مشاركة موقع مباشرة.")
    if st.button("📥 تحميل 3 بلاغات تجريبية", use_container_width=True):
        service.seed_demo_reports()
        st.rerun()
    with st.popover("🗑️ مسح البلاغات المحفوظة", use_container_width=True):
        st.write("سيتم حذف كل البلاغات ولا يمكن التراجع.")
        if st.button("تأكيد المسح"):
            service.reset_reports()
            flash("تم مسح البلاغات.")

st.markdown("""
<div class="hero">
  <h1>منظومة الطوارئ المصرية</h1>
  <p>منصة بحثية تجريبية <b>غير متصلة بخدمات الطوارئ الفعلية</b>. في الحالات الحقيقية اتصل:</p>
  <div class="numbers">
    <a href="tel:123"><b>123</b>الإسعاف</a>
    <a href="tel:180"><b>180</b>المطافئ</a>
    <a href="tel:122"><b>122</b>الشرطة</a>
  </div>
</div>
""", unsafe_allow_html=True)

if "_flash" in st.session_state:
    message = st.session_state.pop("_flash")
    st.success(message)
    speak_and_vibrate(message)

if st.session_state.visual_alert:
    st.markdown('<div class="visual-alert">🚨 تنبيه مرئي واهتزازي مُفعّل — لا يعتمد النظام على الصوت فقط (مناسب للصم وضعاف السمع).</div>', unsafe_allow_html=True)

if page == "تقديم بلاغ طوارئ":
    render_geolocation_widget()
    location_note = st.empty()

    if st.session_state.one_tap_mode:
        st.markdown("### استغاثة بضغطة واحدة")
        quick = [
            ("🔥 حريق", "حريق", "إخلاء ميسر فوري", {"smoke": True}, "استغاثة سريعة بضغطة واحدة."),
            ("🚑 حالة طبية", "حالة طبية طارئة", "مساعدة إسعافية ميسرة", {"injuries": True}, "استغاثة طبية سريعة بضغطة واحدة."),
            ("🆘 إخلاء ميسر", "انهيار مبنى", st.session_state.mobility_aid, {"hazard_confirmed": True}, "طلب إخلاء ميسر لذوي الإعاقة."),
        ]
        for col, (label, kind, need, flags, text) in zip(st.columns(3), quick):
            if col.button(label, type="primary", use_container_width=True):
                if st.session_state.geo_source == "auto_pending":
                    st.error("حدد موقعك أولًا: اضغط «التقاط موقعي الآن» أو اختر نقطة من القائمة أدناه.")
                    continue
                created = service.submit_report({
                    "type": kind, "location": "الموقع المباشر الحالي",
                    "lat": float(st.session_state.geo_lat), "lon": float(st.session_state.geo_lon),
                    "geo_accuracy_m": st.session_state.geo_accuracy, "geo_source": st.session_state.geo_source,
                    "live_sharing": True, "communication_channels": st.session_state.selected_channels,
                    "assistive_needs": st.session_state.get("f_needs") or need,
                    "people_inside": True, "description": text, **flags,
                    "accessibility_profile": {
                        "preset": st.session_state.access_preset, "mobility_aid": st.session_state.mobility_aid,
                        "high_contrast": st.session_state.high_contrast, "voice_enabled": st.session_state.voice_enabled,
                        "visual_alert": st.session_state.visual_alert,
                    },
                }, actor="إرسال سريع (ذوو الإعاقة)")
                flash(f"تم حفظ الاستغاثة التجريبية {created['id']}.")

    geo_mode = st.radio(
        "آلية تحديد الموقع",
        ["تحديد تلقائي / مشاركة مباشرة (موصى به)", "تعديل يدوي لخط الطول والعرض"],
        horizontal=True,
    )
    auto_live_share = geo_mode.startswith("تحديد تلقائي")
    allow_manual_coords = not auto_live_share

    landmark_choice = st.selectbox(
        "اختيار الموقع على الخريطة / نقطة مرجعية (بديل اختياري)",
        ["استخدام الموقع التلقائي / المباشر"] + list(CAIRO_LANDMARKS.keys()),
    )
    if landmark_choice != "استخدام الموقع التلقائي / المباشر":
        l_lat, l_lon = CAIRO_LANDMARKS[landmark_choice]
        st.session_state.geo_lat, st.session_state.geo_lon = l_lat, l_lon
        st.session_state.geo_accuracy = None
        st.session_state.geo_source = "map_pin"
        st.session_state.geo_status = "تم التحديد من الخريطة المرجعية"

    location_note.caption(
        f"{st.session_state.geo_status} | الإحداثيات: {st.session_state.geo_lat:.5f}, {st.session_state.geo_lon:.5f}"
        if st.session_state.geo_source != "auto_pending" else "لم يُحدد الموقع بعد."
    )

    st.markdown("### وسائل التواصل الميسرة (يمكن الجمع بين أكثر من وسيلة دون اشتراط تحديد نوع الإعاقة)")
    selected_channels = st.multiselect(
        "اختر وسيلة التواصل المناسبة لك (يمكن تغييرها في أي وقت)",
        options=list(CHANNEL_PROTOCOLS.keys()),
        key="selected_channels",
    )

    st.selectbox(
        "وسيلة الحركة أو متطلب الإخلاء الميداني (اختياري)",
        ["لا يوجد", "كرسي متحرك / يحتاج مصعدًا أو منحدرًا", "عصا بيضاء / مرافق صوتي", "مرافق تواصل", "كرسي متحرك + مرافق معتمد"],
        key="mobility_aid",
    )

    q_cols = st.columns(4)
    phrases = [
        "أحتاج مساعدة كتابية فورية",
        "أحتاج مترجم لغة إشارة مصرية",
        "يوجد مصاب ولا أستطيع التحدث",
        "الممر مسدود وأحتاج إخلاءً ميسرًا",
    ]
    for i, ph in enumerate(phrases):
        if q_cols[i].button(f"💬 {ph}", key=f"qp_{i}", use_container_width=True):
            st.session_state.f_desc = ph

    st.markdown("### إرفاق صورة أو فيديو للحادث (حد أقصى 25 ميجابايت للملف)")
    uploaded_media = st.file_uploader(
        "ارفع صورة أو مقطع فيديو داعم (PNG, JPG, WEBP, MP4, MOV, WEBM)",
        type=["png", "jpg", "jpeg", "webp", "mp4", "mov", "webm"],
        key=f"upload_{st.session_state.get('upload_n', 0)}",
        accept_multiple_files=True,
    )

    with st.form("emergency_form", clear_on_submit=False):
        c1, c2 = st.columns(2)
        with c1:
            inc_type = st.selectbox("نوع الطوارئ", ["حريق", "حالة طبية طارئة", "حادث طريق", "انهيار مبنى", "تسرب غاز", "سيول / كوارث طبيعية", "حادث صناعي"], key="f_type")
            location = st.text_input("العنوان / وصف الموقع", value="" if landmark_choice == "استخدام الموقع التلقائي / المباشر" else landmark_choice, key=f"f_loc_{landmark_choice}")
            reporter = st.text_input("اسم المبلغ (اختياري)", key="f_reporter")
        with c2:
            needs = st.text_input("متطلبات الإخلاء أو المساعدة (مثال: مترجم إشارة، ممر خالٍ)", key="f_needs")
            desc = st.text_area("وصف الحادث", height=95, key="f_desc")
        g1, g2, g3, g4 = st.columns(4)
        lat = g1.number_input("خط العرض (Latitude)", value=float(st.session_state.geo_lat), format="%.6f", disabled=not allow_manual_coords)
        lon = g2.number_input("خط الطول (Longitude)", value=float(st.session_state.geo_lon), format="%.6f", disabled=not allow_manual_coords)
        live_share = g3.checkbox("مشاركة الموقع المباشر", value=auto_live_share)
        live_mins = g4.selectbox("مدة المشاركة (دقيقة)", [15, 30, 60, 120], index=1)

        st.markdown("**الأدلة والقراءات المرجعية (لأغراض الاختبار والتبرير)**")
        x1, x2, x3 = st.columns(3)
        smoke = x1.checkbox("بلاغ: رصد دخان", key="f_smoke")
        smoke_sensor = x1.checkbox("حساس الدخان: قراءة مرتفعة", key="f_smoke_sensor")
        heat = x2.checkbox("بلاغ: ارتفاع حرارة", key="f_heat")
        heat_sensor = x2.checkbox("حساس الحرارة: ارتفاع غير معتاد", key="f_heat_sensor")
        people = x3.checkbox("أشخاص بالداخل", key="f_people")
        injuries = x3.checkbox("إصابات", key="f_injuries")
        hazard = x3.checkbox("مؤشر خطر آخر", key="f_hazard")

        consent = st.checkbox("أوافق على معالجة بيانات البلاغ والموقع المباشر لأغراض الاستجابة والتوثيق البحثي.", value=False)

        if st.form_submit_button("📤 إرسال البلاغ", use_container_width=True):
            if not consent:
                st.warning("يرجى تأكيد الموافقة على معالجة بيانات البلاغ قبل الإرسال.")
            else:
                saved_attachments = []
                upload_err = ""
                for uf in uploaded_media or []:
                    try:
                        saved_attachments.append(service.save_attachment_bytes(uf.name, uf.getvalue(), uf.type or ""))
                    except ValueError as exc:
                        upload_err = str(exc)
                        break
                if upload_err:
                    st.error(upload_err)
                else:
                    effective_lat = float(st.session_state.geo_lat) if not allow_manual_coords else float(lat)
                    effective_lon = float(st.session_state.geo_lon) if not allow_manual_coords else float(lon)
                    created = service.submit_report({
                        "type": inc_type,
                        "location": location,
                        "lat": effective_lat,
                        "lon": effective_lon,
                        "geo_accuracy_m": st.session_state.geo_accuracy,
                        "geo_timestamp": st.session_state.geo_timestamp,
                        "geo_source": st.session_state.geo_source if not allow_manual_coords else "manual",
                        "live_sharing": live_share,
                        "live_duration_minutes": live_mins,
                        "communication_channels": selected_channels,
                        "attachments": saved_attachments,
                        "accessibility_profile": {
                            "preset": st.session_state.access_preset,
                            "mobility_aid": st.session_state.mobility_aid,
                            "high_contrast": st.session_state.high_contrast,
                            "voice_enabled": st.session_state.voice_enabled,
                            "visual_alert": st.session_state.visual_alert,
                        },
                        "reporter": reporter,
                        "assistive_needs": needs,
                        "description": desc,
                        "smoke": smoke,
                        "smoke_sensor": smoke_sensor,
                        "heat": heat,
                        "heat_sensor": heat_sensor,
                        "people_inside": people,
                        "injuries": injuries,
                        "hazard_confirmed": hazard,
                    })
                    st.session_state["_clear_form"] = True
                    flash(f"تم حفظ البلاغ {created['id']} — الأولوية: {created['analysis']['priority']}")

elif page == "غرفة العمليات والموقع المباشر":
    labels = [("إجمالي البلاغات", "total_reports"), ("أولوية أولى", "priority_1_count"), ("حالات تعارض", "conflict_count"),
              ("مشاركة مباشرة", "live_sharing_count"), ("التحقق الصوري", "formal_verification_passed")]
    for col, (label, key) in zip(st.columns(5), labels):
        col.metric(label, metrics[key])
    st.subheader("تصفية البلاغات والخريطة التفاعلية")
    f1, f2, f3 = st.columns(3)
    type_filter = f1.selectbox("نوع الطوارئ", ["الكل"] + sorted({r["type"] for r in reports}))
    live_filter = f2.selectbox("حالة الموقع", ["الكل", "مباشر فقط", "ثابت فقط"])
    search_q = f3.text_input("بحث برقم البلاغ أو الموقع", placeholder="مثال: EG-1001 أو المطرية")

    filtered = []
    for r in reports:
        if type_filter != "الكل" and r["type"] != type_filter:
            continue
        if live_filter == "مباشر فقط" and not r.get("live_sharing"):
            continue
        if live_filter == "ثابت فقط" and r.get("live_sharing"):
            continue
        if search_q.strip():
            hay = f"{r['id']} {r.get('location', '')} {r.get('description', '')}".lower()
            if search_q.strip().lower() not in hay:
                continue
        filtered.append(r)

    map_rows = build_map_records(filtered)
    if map_rows:
        df_map = pd.DataFrame(map_rows)
        st.map(df_map[["lat", "lon"]])
        st.dataframe(df_map, use_container_width=True, hide_index=True)
    else:
        st.info("لا توجد بلاغات مطابقة للترشيح الحالي.")

    st.subheader("لوحة البلاغات ومشاركة الموقع المباشر والمرفقات")
    for r in filtered:
        an = r.get("analysis", {})
        ver = an.get("verification", {})
        chs = "، ".join(r.get("communication_channels") or [r.get("contact_method", "")])
        live_badge = "🟢 مباشر" if r.get("live_sharing") else "⚪ ثابت"
        acc_prof = r.get("accessibility_profile") or {}
        acc_badge = f"♿ {acc_prof.get('preset')}" if acc_prof.get("preset") else ""
        with st.expander(f"{r['id']} | {live_badge} | {acc_badge} | {r['type']} | {an.get('priority', '')} | وسائل: {chs}"):
            st.write(
                f"**الموقع:** {r['location']} — `({r['lat']}, {r['lon']})` | **المصدر:** `{r.get('geo_source', 'manual')}` | "
                f"**الدقة:** {r.get('geo_accuracy_m') or '—'}م | **انتهاء المشاركة:** {r.get('live_expires_at') or '—'}"
            )
            if acc_prof:
                st.info(f"ملف الإتاحة: {acc_prof.get('preset', 'قياسي')} | وسيلة الحركة: {acc_prof.get('mobility_aid', 'لا يوجد')}")
            st.write(f"**التوصية التشغيلية:** {an.get('recommendation', '')}")
            if ver.get("contradictions"):
                for c in ver["contradictions"]:
                    st.warning(c)

            atts = r.get("attachments") or []
            if atts:
                st.markdown("**المرفقات:**")
                for a in atts:
                    p = Path(a.get("stored_path", ""))
                    st.caption(f"📎 {a.get('name')} ({a.get('kind')}, {a.get('size_bytes', 0)} بايت)")
                    if p.exists() and a.get("kind") == "image":
                        st.image(str(p), caption=a.get("name"), width=340)
                    elif p.exists() and a.get("kind") == "video":
                        st.video(str(p))

            st.markdown("**تحديث الموقع المباشر:**")
            lc1, lc2, lc3 = st.columns(3)
            n_lat = lc1.number_input("خط عرض جديد", value=float(r["lat"] or 30.0444), format="%.6f", key=f"llat_{r['id']}")
            n_lon = lc2.number_input("خط طول جديد", value=float(r["lon"] or 31.2357), format="%.6f", key=f"llon_{r['id']}")
            n_acc = lc3.number_input("الدقة (متر)", value=max(1.0, float(r.get("geo_accuracy_m") or 12.0)), min_value=1.0, key=f"lacc_{r['id']}")
            b1, b2 = st.columns(2)
            if b1.button("📡 بث تحديث موقع مباشر", key=f"lbtn_{r['id']}", use_container_width=True):
                service.push_live_location_ping(r["id"], n_lat, n_lon, n_acc, duration_minutes=30)
                flash("تم تسجيل تحديث الموقع المباشر.")
            if b2.button("⏹️ إيقاف المشاركة المباشرة", key=f"sbtn_{r['id']}", use_container_width=True):
                service.stop_live_location_sharing(r["id"])
                flash("تم إيقاف المشاركة المباشرة.")

            pings = service.list_location_pings(r["id"])
            if pings:
                st.dataframe(pd.DataFrame(pings)[["recorded_at", "lat", "lon", "accuracy_m", "source", "note"]], use_container_width=True, hide_index=True)

            opts = ["لم تتم المراجعة البشرية بعد", "تمت المراجعة – يلزم استكمال المعلومات", "تم اعتماد توصية للمراجعة من الجهة المختصة", "تم إغلاق البلاغ التجريبي"]
            idx = opts.index(r["decision"]) if r["decision"] in opts else 0
            dec = st.selectbox("القرار", opts, index=idx, key=f"d_{r['id']}")
            if st.button("حفظ القرار", key=f"b_{r['id']}"):
                service.review_report(r["id"], dec)
                flash("تم حفظ القرار وتسجيله.")

elif page == "محرك منطق التبرير – كيف توصل النظام إلى قراره؟":
    st.info("ملاحظة منهجية: منطق التبرير ينظم العلاقة الاستدلالية بين الأدلة والقضايا ولا يثبت بمفرده سلامة الحساسات أو صدق المصدر.")
    st.markdown('<div class="math-rtl"><code>t₁: A , t₂: B | App: (s·t₁): F | Sum: ((s·t₁)+(r·t₂)): F | Pos: pos_(s·t₁): ((s·t₁): F) | Neg: neg_e₀: ¬(e₀: F)</code></div>', unsafe_allow_html=True)

    if reports:
        selected_id = st.selectbox("اختر بلاغًا لفحص مسار التبرير الكامل", [r["id"] for r in reports])
        rep = next(r for r in reports if r["id"] == selected_id)
        an = rep.get("analysis", {})
        ver = an.get("verification", {})
        tbl = pd.DataFrame([
            {"العنصر": "القضية", "ما تعرضه الشاشة": an.get("proposition", "")},
            {"العنصر": "المبررات", "ما الأدلة التي تسندها؟": "، ".join(x.get("claim", "") for x in an.get("evidence_items", [])) or "لا توجد أدلة مسجلة"},
            {"العنصر": "القواعد", "ما قواعد الاستدلال المستخدمة؟": "، ".join(sorted({s["rule"] for s in ver.get("steps", [])})) or "—"},
            {"العنصر": "مسار الاشتقاق", "كيف انتقل المحرك من الأدلة إلى النتيجة؟": " → ".join(s["formula"] for s in ver.get("steps", [])) or "—"},
            {"العنصر": "حدود النتيجة", "ما المعلومات الناقصة أو المتعارضة؟": " | ".join(an.get("limitations", []))},
            {"العنصر": "التوصية", "ما الإجراء المقترح ولماذا؟": an.get("recommendation", "")},
        ])
        st.dataframe(tbl, use_container_width=True, hide_index=True)
        for s in ver.get("steps", []):
            st.markdown(f'<div class="step-box"><strong>خطوة {s["step"]} — {s["rule"]}:</strong> <code>{s["formula"]}</code></div>', unsafe_allow_html=True)

    st.subheader("مصفوفة وظائف منطق التبرير (التطبيق، الجمع، التضمين الداخلي، الاستبطان الإيجابي والسلبي)")
    introspection_rows = [
        {"الوظيفة المنطقية": "قاعدة التطبيق (Application)", "الصيغة / الرمز": "(s·t): F", "الوظيفة في النظام": "نقل التبرير عبر قاعدة استدلالية من دليل إلى نتيجة."},
        {"الوظيفة المنطقية": "قاعدة الجمع (Sum)", "الصيغة / الرمز": "(t₁ + t₂): F", "الوظيفة في النظام": "دمج الأدلة المتعددة مع حفظ مصادرها دون حذف."},
        {"الوظيفة المنطقية": "قاعدة التضمين الداخلي (Internalization)", "الصيغة / الرمز": "!c: A", "الوظيفة في النظام": "تحويل القضايا المبرهنة/البروتوكولات المعتمدة إلى مبررات داخلية."},
        {"الوظيفة المنطقية": "الاستبطان الإيجابي (Positive Introspection)", "الصيغة / الرمز": "pos_t: (t: A)", "الوظيفة في النظام": "إثبات وجود مبرر داخلي للقضية المبررة (خاصية J4)."},
        {"الوظيفة المنطقية": "الاستبطان السلبي (Negative Introspection)", "الصيغة / الرمز": "neg_t: ¬(t: A)", "الوظيفة في النظام": "إبراز غياب المبرر الكافي أو رصد التعارض المنطقي (خاصية J5)."},
    ]
    st.dataframe(pd.DataFrame(introspection_rows), use_container_width=True, hide_index=True)
    st.subheader("اختبارات القواعد والخصائص الصورية المستقلة")
    for chk in ver_suite["checks"]:
        icon = "✅" if chk["passed"] else "⚠️"
        st.markdown(f'<div class="step-box">{icon} <strong>{chk["test"]}</strong> — {chk["detail"]}</div>', unsafe_allow_html=True)

elif page == "نظام الاستغاثة الشامل":
    st.subheader("وسائل الاستغاثة الميسرة (Universal Accessible Emergency System)")
    st.caption("اختيار وسيلة التواصل لا يقيّد المواطن بتصنيف طبي ولا يغيّر مستوى أولوية البلاغ.")
    rows = [
        {"الوسيلة": ch, "الفئة المستهدفة": info["group"], "الإرشاد التفاعلي": info["guidance"], "متطلب الإخلاء والميدان": info["field_note"]}
        for ch, info in CHANNEL_PROTOCOLS.items()
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.subheader("تسجيل جلسة اختبار إتاحة")
    with st.form("trial_form", clear_on_submit=True):
        c1, c2, c3 = st.columns(3)
        grp = c1.selectbox("فئة المستخدم", ["إعاقة بصرية", "إعاقة سمعية", "إعاقة حركية", "صعوبات كلام وتواصل", "إعاقة مزدوجة"])
        tool = c2.text_input("الأداة المساعدة", placeholder="NVDA / لغة إشارة / مفاتيح خارجية")
        sec = c3.number_input("زمن الإتمام (ثانية)", min_value=1.0, value=38.0)
        t1, t2 = st.columns(2)
        done = t1.checkbox("تم إتمام المهمة", value=True)
        score = t2.slider("درجة التوافق (0–100)", 0, 100, 90)
        notes = st.text_input("ملاحظات")
        if st.form_submit_button("حفظ الجلسة"):
            service.log_accessibility_trial({
                "disability_group": grp, "assistive_tool": tool,
                "task_completed": done, "completion_seconds": sec,
                "wcag_score": score, "notes": notes,
            })
            flash("تم الحفظ.")
    if trials:
        st.dataframe(pd.DataFrame(trials), use_container_width=True, hide_index=True)

elif page == "الجاهزية والامتثال وسجل التدقيق":
    st.subheader("بطاقة الامتثال لشروط التطبيقات الذكية المعتمدة")
    compliance_rows = [
        {"البند": "قابلية التفسير والشفافية (Explainability)", "الحالة": "مكتمل", "التفصيل": "مسار اشتقاق J4-Lite + كشف التعارض + حدود النتائج"},
        {"البند": "الإتاحة الشاملة (WCAG 2.1 AA / RTL)", "الحالة": "مكتمل", "التفصيل": "أنماط ذوي الإعاقة، تباين فائق، اهتزاز/نطق، إرسال بضغطة واحدة"},
        {"البند": "الخصوصية والموافقة والحد الأدنى للبيانات", "الحالة": "مكتمل", "التفصيل": "إقرار موافقة قبل الإرسال + إيقاف مشاركة الموقع المباشر في أي وقت"},
        {"البند": "سلامة المدخلات والمرفقات", "الحالة": "مكتمل", "التفصيل": "فحص امتدادات الصور/الفيديو وحد أقصى 25 ميجابايت + تعقيم أسماء الملفات"},
        {"البند": "التتبع والتدقيق وقابلية التصدير", "الحالة": "مكتمل", "التفصيل": "سجل تدقيق SQLite + تصدير Markdown/JSON + واجهة FastAPI (/health, /metrics)"},
    ]
    st.dataframe(pd.DataFrame(compliance_rows), use_container_width=True, hide_index=True)

    st.subheader("مصادر البيانات المرجعية")
    st.dataframe(pd.DataFrame(service.authorized_sources()), use_container_width=True, hide_index=True)

    c1, c2 = st.columns(2)
    c1.download_button("⬇️ تقرير التحكيم (Markdown)", data=service.export_jury_brief_markdown().encode("utf-8"), file_name="egypt_emergency_guard_v1_3_brief.md", mime="text/markdown", use_container_width=True)
    c2.download_button("⬇️ الحزمة الكاملة (JSON)", data=service.export_jury_bundle_json().encode("utf-8"), file_name="egypt_emergency_guard_v1_3_bundle.json", mime="application/json", use_container_width=True)

    st.subheader("سجل التدقيق")
    logs = service.list_audit_logs(limit=100)
    if logs:
        st.dataframe(pd.DataFrame(logs), use_container_width=True, hide_index=True)
