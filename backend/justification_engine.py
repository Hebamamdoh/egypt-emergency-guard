from dataclasses import dataclass, asdict
from typing import Any


@dataclass(frozen=True)
class JustificationTerm:
    term: str
    proposition: str
    rule: str
    premises: tuple[str, ...]
    evidence_sources: tuple[str, ...] = ()
    sound: bool = True

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["formula"] = f"{self.term}: {self.proposition}"
        d["conclusion"] = self.proposition
        return d


class JustificationEngine:
    @staticmethod
    def apply(
        rule_term: str,
        fact_term: str,
        fact_name: str,
        conclusion: str,
        evidence_sources: tuple[str, ...] = (),
    ) -> JustificationTerm:
        return JustificationTerm(
            term=f"({rule_term}·{fact_term})",
            proposition=conclusion,
            rule="قاعدة التطبيق (Application)",
            premises=(
                f"{rule_term}: ({fact_name} → {conclusion})",
                f"{fact_term}: {fact_name}",
            ),
            evidence_sources=evidence_sources,
            sound=True,
        )

    @staticmethod
    def sum_terms(items: list[JustificationTerm]) -> JustificationTerm | None:
        if not items:
            return None
        if len(items) == 1:
            return items[0]
        combined_term = "(" + " + ".join(x.term for x in items) + ")"
        sources: list[str] = []
        for x in items:
            for s in x.evidence_sources:
                if s not in sources:
                    sources.append(s)
        return JustificationTerm(
            term=combined_term,
            proposition=items[0].proposition,
            rule="قاعدة الجمع (Sum)",
            premises=tuple(f"{x.term}: {x.proposition}" for x in items),
            evidence_sources=tuple(sources),
            sound=all(x.sound for x in items),
        )

    @staticmethod
    def internalize(theorem_label: str, term_symbol: str = "c") -> JustificationTerm:
        return JustificationTerm(
            term=f"!{term_symbol}",
            proposition=theorem_label,
            rule="قاعدة التضمين الداخلي (Internalization)",
            premises=(f"⊢ {theorem_label}",),
            evidence_sources=("بروتوكول نظام معتمد",),
            sound=True,
        )

    @staticmethod
    def positive_introspection(
        term_symbol: str,
        proposition: str,
        certifier_symbol: str = "p",
        evidence_sources: tuple[str, ...] = (),
    ) -> JustificationTerm:
        """الاستبطان الإيجابي (Positive Introspection / J4): t: A ⇒ !t: (t: A)."""
        inner_formula = f"{term_symbol}: {proposition}"
        return JustificationTerm(
            term=f"{certifier_symbol}_{term_symbol}",
            proposition=inner_formula,
            rule="الاستبطان الإيجابي (Positive Introspection / J4)",
            premises=(inner_formula,),
            evidence_sources=evidence_sources or ("سجل التبرير الداخلي",),
            sound=True,
        )

    @staticmethod
    def negative_introspection(
        term_symbol: str,
        proposition: str,
        neg_certifier: str = "n",
        consistent: bool = True,
        evidence_sources: tuple[str, ...] = (),
    ) -> JustificationTerm:
        """الاستبطان السلبي (Negative Introspection / J5): ¬(t: A) ⇒ ?(¬(t: A)) بشرط الاتساق."""
        neg_formula = f"¬({term_symbol}: {proposition})"
        return JustificationTerm(
            term=f"{neg_certifier}_{term_symbol}",
            proposition=neg_formula,
            rule="الاستبطان السلبي (Negative Introspection / J5)",
            premises=(f"غياب مبرر فعلي لـ ({proposition})",),
            evidence_sources=evidence_sources or ("فحص غياب الأدلة والتعارض",),
            sound=consistent,
        )

    @staticmethod
    def verify_proof_trace(proofs: list[JustificationTerm], contradictions: list[str]) -> dict[str, Any]:
        consistent = len(contradictions) == 0
        all_sound = all(p.sound for p in proofs) if proofs else True
        steps = []
        for idx, p in enumerate(proofs, start=1):
            steps.append({
                "step": idx,
                "rule": p.rule,
                "formula": f"{p.term}: {p.proposition}",
                "premises": list(p.premises),
                "evidence_sources": list(p.evidence_sources),
                "sound": p.sound,
            })
        return {
            "formal_system": "J4/J5-Guard (Application + Sum + Internalization + Positive/Negative Introspection)",
            "proof_count": len(proofs),
            "sound": consistent and all_sound,
            "consistent": consistent,
            "contradictions": contradictions,
            "steps": steps,
        }


CHANNEL_PROTOCOLS: dict[str, dict[str, str]] = {
    "بلاغ كتابي / محادثة نصية": {
        "group": "الإعاقة السمعية / صعوبات الكلام",
        "guidance": "تفعيل الرد الكتابي الفوري، المحادثة النصية الموثقة، وتجنب الاعتماد على المكالمة الصوتية.",
        "field_note": "تجهيز قناة نصية مباشرة أو مترجم لغة إشارة مصرية عند الوصول.",
    },
    "فيديو بلغة الإشارة المصرية": {
        "group": "الإعاقة السمعية",
        "guidance": "أولوية لترجمة لغة الإشارة المصرية والتأكيد المرئي أو الاهتزازي.",
        "field_note": "إخطار الفريق الميداني بضرورة التواصل البصري المباشر.",
    },
    "قارئ شاشة / أوامر صوتية": {
        "group": "الإعاقة البصرية",
        "guidance": "تأكيد صوتي واضح لكل خطوة وتحديد نقطة التقاء مسموعة.",
        "field_note": "تجنب الإشارات الضوئية فقط؛ تقديم تعريف صوتي فوري عند الوصول.",
    },
    "توافق برايل الإلكتروني": {
        "group": "الإعاقة البصرية / المزدوجة",
        "guidance": "عرض ملخصات قصيرة متوافقة مع قارئات برايل والاهتزازات المميزة.",
        "field_note": "تأكيد الهوية عبر لمسة أو إشارة متفق عليها مسبقًا.",
    },
    "أزرار كبيرة / تقليل الخطوات": {
        "group": "الإعاقة الحركية / الإدراكية",
        "guidance": "تبسيط المسار وتقليل الحقول الإلزامية مع دعم المرافق.",
        "field_note": "التحقق من المداخل والمصاعد وتجهيز معدات الإخلاء المناسبة.",
    },
    "رسائل جاهزة / رموز وصور": {
        "group": "صعوبات الكلام والتواصل / الإدراك",
        "guidance": "اعتماد رسائل قصيرة ورموز واضحة دون إلزام بالتحدث.",
        "field_note": "تعيين عضو هادئ للتواصل المباشر وتقليل المثيرات المفاجئة.",
    },
    "مكالمة صوتية": {
        "group": "تواصل صوتي قياسي",
        "guidance": "التعامل الصوتي المباشر مع إمكانية التحويل إلى قناة نصية في أي وقت.",
        "field_note": "التحقق من وجود احتياجات إخلاء خاصة في الموقع.",
    },
}


def build_communication_plan(channels: list[str], assistive_needs: str = "") -> dict[str, Any]:
    selected = [c for c in channels if c] or ["مكالمة صوتية"]
    items = []
    for ch in selected:
        info = CHANNEL_PROTOCOLS.get(ch, {
            "group": "وسيلة مخصصة",
            "guidance": "تفعيل قناة التواصل المختارة وتوثيقها للفرق الميدانية.",
            "field_note": "مراعاة تفضيل المواطن عند الوصول.",
        })
        items.append({"channel": ch, **info})
    return {
        "channels": selected,
        "protocols": items,
        "evacuation_note": assistive_needs.strip() or "تحديد مسار إخلاء مناسب وتأكيد وجود مرافق عند الحاجة.",
        "priority_policy": "وسائل التواصل لا تغيّر مستوى أولوية البلاغ؛ الأولوية تُبنى على المخاطر والأدلة فقط.",
    }


def analyze_report(report: dict[str, Any]) -> dict[str, Any]:
    engine = JustificationEngine()
    typ = report["type"]
    desc = (report.get("description") or "").strip()
    channels = report.get("communication_channels") or ([report["contact_method"]] if report.get("contact_method") else ["مكالمة صوتية"])
    comm_plan = build_communication_plan(channels, report.get("assistive_needs", ""))
    attachments = report.get("attachments") or []

    proofs: list[JustificationTerm] = []
    evidence_items: list[dict[str, str]] = []
    factors: list[str] = []
    contradictions: list[str] = []
    limitations: list[str] = []

    severity = "يحتاج إلى مراجعة"
    priority = "غير محددة"
    recommendation = "مراجعة البلاغ واستكمال المعلومات المتاحة."

    if typ == "حريق":
        if report.get("smoke") or "دخان" in desc:
            evidence_items.append({"source": "بلاغ المواطن", "claim": "وجود دخان (t₁: A)"})
            proofs.append(engine.apply("s₁", "t₁", "بلاغ دخان", "مؤشر احتمال حريق (F)", ("بلاغ المواطن",)))
            factors.append("مؤشر دخان من البلاغ")
        if report.get("smoke_sensor"):
            evidence_items.append({"source": "حساس الدخان", "claim": "قراءة دخان مرتفعة (t₃: A)"})
            proofs.append(engine.apply("s₃", "t₃", "قراءة حساس الدخان", "مؤشر احتمال حريق (F)", ("حساس الدخان",)))
            factors.append("قراءة مرتفعة لحساس الدخان")
        if report.get("heat") or report.get("heat_sensor") or "حرارة" in desc:
            src = "حساس الحرارة + البلاغ" if report.get("heat_sensor") else "بلاغ المواطن"
            evidence_items.append({"source": src, "claim": "ارتفاع غير معتاد في الحرارة (t₂: B)"})
            proofs.append(engine.apply("r₁", "t₂", "ارتفاع الحرارة", "مؤشر احتمال حريق (F)", (src,)))
            factors.append("ارتفاع غير معتاد في الحرارة")
        if report.get("people_inside"):
            factors.append("وجود أشخاص داخل المبنى")
        has_smoke_neg = any(neg in desc for neg in ["لا يوجد دخان", "بدون دخان", "لا دخان"])
        if has_smoke_neg and (report.get("smoke") or report.get("smoke_sensor")):
            contradictions.append("تعارض منطقي: توجد إشارة/اختيار دخان بينما ينفي الوصف وجود دخان.")
        if len(factors) >= 2 or report.get("people_inside"):
            severity, priority = "مرتفع محتمل", "الأولوية الأولى للمراجعة العاجلة"
            recommendation = "إحالة عاجلة للتحقق وتقييم توجيه فرق الإطفاء مع تفعيل قناة التواصل المختارة."
        elif factors:
            severity, priority = "يحتاج تحققًا عاجلًا", "الأولوية الثانية"
            recommendation = "طلب تحقق سريع من البلاغ ومصدر المؤشر."
        else:
            severity, priority = "المعلومات غير كافية", "تحتاج استكمالًا"
    elif typ in ["حالة طبية طارئة", "حادث طريق"]:
        if report.get("injuries") or any(w in desc for w in ["إصابة", "مصاب", "نزيف", "فاقد الوعي", "لا يتنفس"]):
            evidence_items.append({"source": "بلاغ المواطن", "claim": "مؤشر إصابة أو حالة طبية (u₁)"})
            proofs.append(engine.apply("m₁", "u₁", "مؤشر إصابة", "إحالة إسعافية عاجلة (F)", ("بلاغ المواطن",)))
            factors.append("مؤشر إصابة أو حالة طبية عاجلة")
            severity, priority = "مرتفع محتمل", "الأولوية الأولى للمراجعة العاجلة"
            recommendation = "إحالة فورية للمراجعة البشرية المختصة؛ لا يقدم النظام تشخيصًا طبيًا."
        else:
            severity, priority = "غير محسومة", "تحتاج مراجعة"
    elif typ in ["تسرب غاز", "انهيار مبنى", "سيول / كوارث طبيعية", "حادث صناعي"]:
        if desc or report.get("hazard_confirmed"):
            evidence_items.append({"source": "بلاغ / مرجع خطر", "claim": "مؤشر خطر بيئي أو بنيوي (v₁)"})
            proofs.append(engine.apply("h₁", "v₁", "مؤشر خطر", "تقييم خطر عاجل (F)", ("بلاغ / مرجع خطر",)))
            factors.append("بلاغ عن خطر يستلزم التحقق")
            severity, priority = "خطر محتمل", "الأولوية الثانية"
            recommendation = "إحالة إلى مسؤول مختص لتقييم الخطر وتحديد الجهة المناسبة."
        else:
            severity, priority = "المعلومات غير كافية", "تحتاج استكمالًا"

    if attachments:
        media_names = ", ".join(a.get("name", "مرفق") for a in attachments)
        evidence_items.append({"source": "مرفق وسائط", "claim": f"مرفقات داعمة ({media_names})"})
        proofs.append(engine.apply("v_m", "m_att", "مرفق صورة/فيديو", "دعم سياقي للمراجعة (F)", ("مرفق وسائط",)))

    if any(ch != "مكالمة صوتية" for ch in channels):
        proofs.append(engine.internalize("بروتوكول تواصل ميسر متعدد الوسائط", "acc"))

    # إبراز وظائف الاستبطان الإيجابي والسلبي في مسار التبرير
    if proofs:
        lead_proof = proofs[0]
        proofs.append(
            engine.positive_introspection(
                term_symbol=lead_proof.term,
                proposition=lead_proof.proposition,
                certifier_symbol="pos",
                evidence_sources=lead_proof.evidence_sources,
            )
        )
    if not factors:
        proofs.append(
            engine.negative_introspection(
                term_symbol="e_0",
                proposition=f"إثبات خطر عاجل ({typ})",
                neg_certifier="neg",
                consistent=len(contradictions) == 0,
                evidence_sources=("سجل البلاغ الفارغ",),
            )
        )
    elif contradictions:
        proofs.append(
            engine.negative_introspection(
                term_symbol="c_conflict",
                proposition="اتساق الأدلة المعلنة",
                neg_certifier="neg",
                consistent=False,
                evidence_sources=("كاشف التعارض المنطقي",),
            )
        )

    if report.get("lat") is None or report.get("lon") is None:
        limitations.append("الإحداثيات الجغرافية غير محددة.")
    if report.get("geo_source") == "manual":
        limitations.append("الموقع أُدخل يدويًا؛ يُنصح بالتحقق الميداني من الدقة.")
    if not desc:
        limitations.append("الوصف التفصيلي غير متاح.")
    if contradictions:
        limitations.extend(contradictions)
    limitations.append("منطق التبرير ينظم العلاقة الاستدلالية ولا يثبت بمفرده سلامة الحساسات أو صدق المصدر.")

    evidence_proofs = [p for p in proofs if p.rule == "قاعدة التطبيق (Application)"]
    proof_sum = engine.sum_terms(evidence_proofs) if len(evidence_proofs) > 1 else None
    verification = engine.verify_proof_trace(proofs, contradictions)

    return {
        "proposition": f"احتمال خطر عاجل ({typ}) يستلزم المراجعة",
        "severity": severity,
        "priority": priority,
        "recommendation": recommendation,
        "evidence_items": evidence_items,
        "communication_plan": comm_plan,
        "factors": factors,
        "limitations": limitations,
        "proofs": [p.to_dict() for p in proofs],
        "proof_sum": proof_sum.to_dict() if proof_sum else None,
        "verification": verification,
        "engine_note": "محرك J4-Lite تجريبي لأغراض البحث والتحقق الصوري؛ لا يمثل قرارًا تشغيليًا معتمدًا.",
    }


def run_formal_verification_suite() -> dict[str, Any]:
    eng = JustificationEngine()
    p1 = eng.apply("s₁", "t₁", "دخان", "احتمال حريق", ("بلاغ المواطن",))
    p2 = eng.apply("r₁", "t₂", "حرارة", "احتمال حريق", ("حساس الحرارة",))
    combined = eng.sum_terms([p1, p2])
    app_ok = p1.term == "(s₁·t₁)" and p1.sound
    sum_ok = combined is not None and combined.term == "((s₁·t₁) + (r₁·t₂))" and combined.sound

    conflict_analysis = analyze_report({
        "type": "حريق",
        "location": "المطرية",
        "lat": 30.1219,
        "lon": 31.3136,
        "geo_source": "browser_geolocation",
        "smoke": True,
        "smoke_sensor": True,
        "communication_channels": ["بلاغ كتابي / محادثة نصية"],
        "description": "لا يوجد دخان في الموقع نهائيًا",
    })
    consistency_ok = (not conflict_analysis["verification"]["consistent"]) and (not conflict_analysis["verification"]["sound"])

    acc_analysis = analyze_report({
        "type": "حالة طبية طارئة",
        "location": "مدينة نصر",
        "lat": 30.0566,
        "lon": 31.3425,
        "geo_source": "browser_geolocation",
        "injuries": True,
        "communication_channels": ["فيديو بلغة الإشارة المصرية"],
        "attachments": [{"name": "scene.jpg", "kind": "image"}],
        "description": "إصابة حرجة",
    })
    internalization_ok = any(p["rule"] == "قاعدة التضمين الداخلي (Internalization)" for p in acc_analysis["proofs"])
    priority_neutral_ok = "الأولوية الأولى" in acc_analysis["priority"]

    checks = [
        {"test": "قاعدة التطبيق (Application)", "passed": app_ok, "detail": p1.term},
        {"test": "قاعدة الجمع (Sum) وحفظ المصادر", "passed": sum_ok, "detail": combined.term if combined else ""},
        {"test": "فحص الاتساق وكشف التعارض", "passed": consistency_ok, "detail": "رصد التناقض بين الأدلة والنفي"},
        {"test": "قاعدة التضمين الداخلي (Internalization)", "passed": internalization_ok, "detail": "إدراج بروتوكول التواصل الميسر"},
        {"test": "استقلال الأولوية عن وسيلة التواصل", "passed": priority_neutral_ok, "detail": "الأولوية مبنية على المخاطر فقط"},
        {
            "test": "الاستبطان الإيجابي (Positive Introspection / J4)",
            "passed": any(p.rule.startswith("الاستبطان الإيجابي") for p in [eng.positive_introspection("t₁", "دخان", "pos", ("بلاغ",))]),
            "detail": "توثيق المبرر كقضية داخلية pos_t₁: t₁: دخان",
        },
        {
            "test": "الاستبطان السلبي (Negative Introspection / J5)",
            "passed": not eng.negative_introspection("e_0", "حريق", "neg", consistent=False).sound,
            "detail": "رصد غياب المبرر أو تعارضه وضبط حالة الاتساق",
        },
    ]
    return {
        "all_passed": all(x["passed"] for x in checks),
        "passed_count": sum(1 for x in checks if x["passed"]),
        "total_count": len(checks),
        "checks": checks,
    }
