"""Deterministic checks applied to every provider's output before anything is stored.

A model can hallucinate a quote, or be steered by text inside a document. These rules compare its claims with the
actual answers and actual document text, and only ever move a control towards "insufficient evidence".
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.ai.base import AnalysisOutput, AnalysisRequest, ControlInput, ControlOutput, Evidence, FindingOutput
from app.ai.untrusted import looks_like_injection, quote_in_text
from app.models.enums import ControlStatus as S, EvidenceBasis, FindingType as F


@dataclass
class CheckedControl:
    key: str
    status: S
    basis: EvidenceBasis
    rationale: str
    risk_explanation: str
    evidence: list[dict]
    findings: list[FindingOutput]


@dataclass
class CheckedAnalysis:
    controls: list[CheckedControl]
    warnings: list[str] = field(default_factory=list)


def evidence_basis(answers: list[str], doc: list[Evidence]) -> EvidenceBasis:
    said_yes, said_no = "yes" in answers or "partially" in answers, "no" in answers
    supports = any(e.stance in ("supports", "partial") for e in doc)
    contradicts = any(e.stance == "contradicts" for e in doc)
    answered = any(a != "unanswered" for a in answers)
    if not doc:
        return EvidenceBasis.questionnaire_only if answered else EvidenceBasis.none
    if not answered:
        return EvidenceBasis.document_only
    all_no = said_no and not said_yes
    if (said_yes and contradicts) or (all_no and supports) or (not said_yes and not said_no and supports):
        return EvidenceBasis.conflicting
    return EvidenceBasis.corroborated


def apply_guardrails(req: AnalysisRequest, out: AnalysisOutput) -> CheckedAnalysis:
    docs = {d.document_id: d for d in req.documents}
    by_key: dict[str, ControlOutput] = {}
    for c in out.controls:
        by_key.setdefault(c.control_key, c)
    checked, warnings = [], []
    dropped = 0
    for control in req.controls:
        item = by_key.get(control.key)
        if item is None:
            warnings.append(f"The provider returned nothing for {control.name}. It is recorded as insufficient evidence.")
            item = ControlOutput(control_key=control.key, status=S.insufficient_evidence,
                                 rationale="The analysis did not return a result for this control.")
        evidence, doc_ev = [], []
        for e in item.evidence:
            if e.source == "questionnaire":
                continue  # rebuilt below from the real answers
            d = docs.get(e.document_id or "")
            page = next((i for i, t in enumerate(d.pages, 1) if quote_in_text(e.quote, t)), None) if d else None
            if d is None or page is None or looks_like_injection(e.quote):
                dropped += 1
                continue
            doc_ev.append(e)
            evidence.append({"source": "document", "document_id": d.document_id, "filename": d.filename, "page": page,
                             "quote": e.quote[:500], "stance": e.stance})
        answers = [q.answer for q in control.questions]
        evidence = [{"source": "questionnaire", "quote": q.text, "answer": q.answer, "comment": q.comment[:500]}
                    for q in control.questions] + evidence
        status, note = _check_status(item.status, answers, doc_ev)
        findings = [_check_finding(f, answers, doc_ev) for f in item.findings]
        if status == S.insufficient_evidence and not findings:  # an unproven control must never pass silently
            findings.append(_replacement_finding(control, note or item.rationale))
        checked.append(CheckedControl(control.key, status, evidence_basis(answers, doc_ev),
                                      f"{item.rationale} {note}".strip(), item.risk_explanation, evidence, findings))
    if dropped:
        warnings.append(f"Quoted passages that could not be found in the uploaded documents were removed: {dropped}.")
    return CheckedAnalysis(checked, warnings)


def _stated_gap(answers: list[str], doc: list[Evidence]) -> bool:
    return "no" in answers or "partially" in answers or any(e.stance in ("contradicts", "partial") for e in doc)


def _check_status(status: S, answers: list[str], doc: list[Evidence]) -> tuple[S, str]:
    if status == S.implemented:
        if not any(e.stance == "supports" for e in doc):
            return S.insufficient_evidence, "Changed by a platform check: no verified document passage supports this control."
        if "no" in answers or "partially" in answers:
            return S.insufficient_evidence, "Changed by a platform check: the vendor's own answers do not say this is fully in place."
    if status in (S.not_implemented, S.partially_implemented) and not _stated_gap(answers, doc):
        return S.insufficient_evidence, "Changed by a platform check: no source states that this control is missing."
    if status == S.not_applicable and any(a != "not_applicable" for a in answers):
        return S.insufficient_evidence, "Changed by a platform check: the vendor did not mark this control as not applicable."
    return status, ""


def _check_finding(f: FindingOutput, answers: list[str], doc: list[Evidence]) -> FindingOutput:
    if f.finding_type == F.confirmed_gap and not _stated_gap(answers, doc):
        return f.model_copy(update={"finding_type": F.missing_evidence})
    if f.finding_type == F.inconsistency and not doc:
        return f.model_copy(update={"finding_type": F.missing_evidence})
    return f


def _replacement_finding(control: ControlInput, note: str) -> FindingOutput:
    return FindingOutput(finding_type=F.missing_evidence, title=f"{control.name}: evidence needs checking",
                         description=note, recommendation=control.recommendation_text)
