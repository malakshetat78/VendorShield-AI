"""Mock provider for local work. It is a keyword and rule matcher, not a language model.

It reads the real questionnaire answers and the real document text, so results change with the input, but every
result is labelled as simulated and nothing here should be presented as AI judgement.
"""
from __future__ import annotations

import re

from app.ai.base import (
    AIProvider, AnalysisOutput, AnalysisRequest, ControlInput, ControlOutput, DocumentInput, Evidence, FindingOutput,
    ProviderResult,
)
from app.ai.untrusted import looks_like_injection
from app.models.enums import ControlStatus as S, FindingType as F

KEYWORDS: dict[str, str] = {
    "mfa": r"multi[- ]?factor|\bmfa\b|two[- ]factor|\b2fa\b",
    "encryption": r"encrypt|\btls\b|\baes[- ]?\d*",
    "backup_recovery": r"back(ed)?[- ]?up|restor(e|ation)|recovery point|recovery time",
    "incident_response": r"incident (response|handling|management)|security incident",
    "access_review": r"access (review|recertif)|(review|recertif)\w*.{0,40}(access|permission|privilege|entitlement)|least privilege",
    "network_security": r"firewall|network segment|intrusion (detection|prevention)|\bids\b|\bips\b",
    "vulnerability_management": r"vulnerabilit|penetration test|patch(es|ing)?\b",
    "security_monitoring": r"\bsiem\b|security (event|monitoring)|log (retention|review|monitoring)|audit logs?",
    "security_awareness": r"awareness|phishing|security training",
    "business_continuity": r"business continuity|continuity plan|\bbcp\b",
    "third_party_risk": r"subprocessor|sub-processor|third[- ]part(y|ies)|supplier (review|risk|assessment)",
}
RELEVANT_TYPES: dict[str, set[str]] = {
    "mfa": {"access_control_policy", "security_policy"},
    "encryption": {"encryption_policy", "security_policy"},
    "backup_recovery": {"backup_policy"},
    "incident_response": {"incident_response_plan"},
    "access_review": {"access_control_policy"},
    "vulnerability_management": {"vulnerability_report"},
}
_NEGATIVE = re.compile(
    r"\b(not|never|no|without|lacks?|cannot)\b(?! (later|less|more) than)(?! exceed)|not yet|\bplanned\b|will be (introduced|implemented|enabled)|"
    r"under evaluation|out of scope", re.I)
_PARTIAL = re.compile(r"\bonly\b|\bsome\b|\bpartial(ly)?\b|\bmost\b|where (possible|feasible)|in progress|rolling out|\bexcept\b", re.I)
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n\s*\n|\s*•\s*")


def _sentences(page: str) -> list[str]:
    """Whole sentences only. Short lines without punctuation are headings and are not evidence."""
    text = re.sub(r"(?m)^([^\n]{1,60}[^\s.,;:!?-])\n(?=[A-Z0-9])", r"\1\n\n", page)
    out = (" ".join(x.split()) for x in _SENTENCE.split(text))
    return [x for x in out if 25 <= len(x) <= 500 and x[-1] in ".!?;"]


def _document_evidence(control: ControlInput, docs: tuple[DocumentInput, ...]) -> list[Evidence]:
    pattern = re.compile(KEYWORDS.get(control.key, re.escape(control.name)), re.I)
    found: list[Evidence] = []
    for doc in docs:
        for number, page in enumerate(doc.pages, 1):
            for text in _sentences(page):
                if not pattern.search(text) or looks_like_injection(text):
                    continue
                stance = "contradicts" if _NEGATIVE.search(text) else "partial" if _PARTIAL.search(text) else "supports"
                found.append(Evidence(source="document", document_id=doc.document_id, page=number, quote=text, stance=stance))
    order = {"contradicts": 0, "partial": 1, "supports": 2}
    return sorted(found, key=lambda e: order[e.stance])[:4]


def _self_reported(control: ControlInput) -> str:
    answers = [q.answer for q in control.questions]
    if answers and all(a == "not_applicable" for a in answers):
        return "not_applicable"
    known = [a for a in answers if a in ("yes", "no", "partially")]
    if not known:
        return "unanswered"
    if all(a == "yes" for a in known):
        return "yes"
    if all(a == "no" for a in known):
        return "no"
    return "partially"


class MockProvider(AIProvider):
    name = "mock"
    is_simulated = True
    model_id = "rule-based-simulator-v1"

    def analyze(self, request: AnalysisRequest) -> ProviderResult:
        controls = [self._control(c, request.documents) for c in request.controls]
        return ProviderResult(AnalysisOutput(controls=controls), self.model_id)

    def _control(self, c: ControlInput, docs: tuple[DocumentInput, ...]) -> ControlOutput:
        said = _self_reported(c)
        doc_ev = _document_evidence(c, docs)
        stances = {e.stance for e in doc_ev}
        shown = "contradicts" if "contradicts" in stances else "partial" if "partial" in stances else "supports" if stances else "none"
        stance = {"yes": "supports", "no": "contradicts"}.get(said, "partial")
        ev = [Evidence(source="questionnaire", quote=f"{q.text} Answer: {q.answer.replace('_', ' ')}."
                       + (f" Comment: {q.comment[:300]}" if q.comment else ""), stance=stance)
              for q in c.questions if q.answer != "unanswered"] + doc_ev
        n, findings = c.name, []

        def add(kind: F, title: str, desc: str, rec: str) -> None:
            findings.append(FindingOutput(finding_type=kind, title=title, description=desc, recommendation=rec))

        def documentation_finding() -> None:
            types = RELEVANT_TYPES.get(c.key, set())
            relevant = [d for d in docs if d.document_type in types]
            if relevant:
                add(F.insufficient_documentation, f"{n}: uploaded document does not cover it",
                    f"{relevant[0].filename} is the right kind of document, but no readable statement about {n.lower()} was found in it. "
                    "This does not show that the control is absent.",
                    f"Ask the vendor for a version that describes how {n.lower()} is applied, with scope and owner.")
            else:
                add(F.missing_evidence, f"{n}: no supporting document",
                    f"The vendor reports {n.lower()} in the questionnaire, but nothing uploaded so far supports it. "
                    "This is missing evidence, not a confirmed gap.",
                    f"Request a policy, configuration export or audit extract that shows {n.lower()} in operation.")

        if said == "not_applicable":
            if shown in ("supports", "partial"):
                status, why = S.insufficient_evidence, "The vendor marked this as not applicable, but a document describes it in use."
                add(F.inconsistency, f"{n}: marked not applicable, yet documented",
                    why, "Ask the vendor to confirm whether this control is in scope for the service.")
            else:
                status, why = S.not_applicable, "The vendor marked every question for this control as not applicable."
        elif said == "unanswered":
            status, why = S.insufficient_evidence, "The related questions were not answered."
            documentation_finding()
        elif said == "no":
            if shown == "supports":
                status, why = S.insufficient_evidence, "The questionnaire says this is not in place, while a document says it is."
                add(F.inconsistency, f"{n}: document claims more than the questionnaire", why,
                    "Ask the vendor which statement is current, and request proof of operation.")
            else:
                status, why = S.not_implemented, "The vendor states directly that this control is not in place."
                add(F.confirmed_gap, f"{n} is not in place", f"{why} {c.risk_text}", c.recommendation_text)
        elif said == "partially":
            status, why = S.partially_implemented, "The vendor's answers show that this control is only partly in place."
            add(F.confirmed_gap, f"{n} is only partly in place", f"{why} {c.risk_text}", c.recommendation_text)
            if shown == "none":
                documentation_finding()
        elif shown == "contradicts":
            status, why = S.insufficient_evidence, "The vendor answered yes, but a document states otherwise."
            add(F.inconsistency, f"{n}: questionnaire and document disagree",
                f"{why} The two sources cannot both be right, so the control is not credited until this is resolved.",
                "Raise the quoted passage with the vendor and ask for current proof.")
        elif shown == "partial":
            status, why = S.partially_implemented, "The vendor answered yes, but the document limits the scope of the control."
            add(F.inconsistency, f"{n}: document shows narrower coverage than claimed",
                f"{why} {c.risk_text}", c.recommendation_text)
        elif shown == "supports":
            status, why = S.implemented, "The questionnaire answer is supported by an uploaded document."
        else:
            status, why = S.insufficient_evidence, "The vendor answered yes, but no uploaded document supports it."
            documentation_finding()

        return ControlOutput(control_key=c.key, status=status, rationale=why, evidence=ev, findings=findings,
                             risk_explanation="" if status in (S.implemented, S.not_applicable) else c.risk_text)
