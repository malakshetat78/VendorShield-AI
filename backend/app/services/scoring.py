"""Deterministic risk scoring. Pure functions: no database, no AI, same input gives the same score.

compliance = Σ(weight × credit) / Σ(weight of applicable controls) × 100
risk       = 100 − compliance
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from app.models.enums import ControlStatus as S, EvidenceBasis as B, RiskLevel


@dataclass(frozen=True)
class ScoringConfig:
    low_max: int = 30
    medium_max: int = 60
    partial_credit: float = 0.5
    insufficient_credit: float = 0.0

    def credit(self, status: S) -> float:
        return {S.implemented: 1.0, S.partially_implemented: self.partial_credit, S.not_implemented: 0.0,
                S.insufficient_evidence: self.insufficient_credit}[status]


@dataclass(frozen=True)
class ScoredControl:
    key: str
    name: str
    weight: float
    status: S
    basis: B = B.none


BASIS_STRENGTH = {B.corroborated: 1.0, B.document_only: 0.7, B.questionnaire_only: 0.4, B.conflicting: 0.2, B.none: 0.0}


def round_half_up(x: float) -> int:
    return math.floor(x + 0.5 + 1e-9)


def classify(risk: int, cfg: ScoringConfig) -> RiskLevel:
    return RiskLevel.low if risk <= cfg.low_max else RiskLevel.medium if risk <= cfg.medium_max else RiskLevel.high


def calculate(controls: list[ScoredControl], cfg: ScoringConfig, answered: int, total_questions: int) -> dict:
    scored = [c for c in controls if c.weight > 0]
    applicable = [c for c in scored if c.status != S.not_applicable]
    total = sum(c.weight for c in applicable)
    completeness = round_half_up(100 * answered / total_questions) if total_questions else 0
    detail: dict = {
        "config": {"low_max": cfg.low_max, "medium_max": cfg.medium_max, "partial_credit": cfg.partial_credit,
                   "insufficient_credit": cfg.insufficient_credit},
        "completeness": completeness, "answered": answered, "total_questions": total_questions,
        "applicable_weight": total, "risk_score": None, "compliance_score": None, "risk_level": None,
        "confirmed_risk": 0, "unverified_risk": 0, "evidence_confidence": None, "controls": [], "explanation": [],
    }
    confirmed = unverified = earned = strength = 0.0
    for c in controls:
        row = {"key": c.key, "name": c.name, "weight": c.weight, "status": c.status.value, "evidence_basis": c.basis.value,
               "effective_weight": 0.0, "credit": None, "points_earned": 0.0, "risk_points": 0.0}
        if c in applicable and total:
            share = 100 * c.weight / total
            credit = cfg.credit(c.status)
            lost = share * (1 - credit)
            row.update(effective_weight=round(share, 2), credit=credit, points_earned=round(share * credit, 2),
                       risk_points=round(lost, 2))
            earned += share * credit
            strength += share * BASIS_STRENGTH[c.basis]
            if c.status == S.insufficient_evidence:
                unverified += lost
            else:
                confirmed += lost
        detail["controls"].append(row)
    if not total:
        detail["explanation"] = ["No scored control applies to this vendor, so no risk score can be calculated."]
        return detail

    risk = round_half_up(100 - earned)
    level = classify(risk, cfg)
    unverified_i = min(risk, round_half_up(unverified))
    detail.update(risk_score=risk, compliance_score=100 - risk, risk_level=level.value,
                  confirmed_risk=risk - unverified_i, unverified_risk=unverified_i,
                  evidence_confidence=round_half_up(strength))
    lines = [f"Compliance is {100 - risk} out of 100, so risk is 100 - {100 - risk} = {risk}. "
             f"That is {level.value} risk (low up to {cfg.low_max}, medium up to {cfg.medium_max})."]
    if excluded := [c.name for c in scored if c.status == S.not_applicable]:
        lines.append(f"Not applicable and left out, with the other weights scaled up to 100%: {', '.join(excluded)}.")
    if detail["confirmed_risk"]:
        lines.append(f"{detail['confirmed_risk']} risk points come from controls known to be missing or partial.")
    if unverified_i:
        best = risk - unverified_i
        lines.append(f"{unverified_i} risk points come from controls that could not be verified. If the vendor proves all of "
                     f"them, risk drops to {best} ({classify(best, cfg).value}).")
    detail["explanation"] = lines
    return detail
