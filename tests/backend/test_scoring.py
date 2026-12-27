import pytest

from app.models.enums import ControlStatus as S, EvidenceBasis as B, RiskLevel
from app.services.scoring import ScoredControl, ScoringConfig, calculate, classify

W = {"mfa": 25, "encryption": 25, "backup": 20, "ir": 15, "access": 15}
CFG = ScoringConfig()


def run(cfg=CFG, basis=B.corroborated, **st):
    return calculate([ScoredControl(k, k, w, st.get(k, S.implemented), basis) for k, w in W.items()], cfg, 10, 10)


@pytest.mark.parametrize("st,risk,level", [
    ({}, 0, "low"),
    ({k: S.not_implemented for k in W}, 100, "high"),
    ({"mfa": S.not_implemented}, 25, "low"),
    ({"mfa": S.not_implemented, "ir": S.not_implemented}, 40, "medium"),
    ({"mfa": S.not_implemented, "encryption": S.not_implemented, "ir": S.not_implemented}, 65, "high"),
    ({"mfa": S.partially_implemented}, 13, "low"),  # 12.5 rounds up
])
def test_weighted_score(st, risk, level):
    d = run(**st)
    assert (d["risk_score"], d["risk_level"]) == (risk, level) and d["compliance_score"] == 100 - risk


@pytest.mark.parametrize("risk,level", [(0, "low"), (30, "low"), (31, "medium"), (60, "medium"), (61, "high"), (100, "high")])
def test_threshold_boundaries(risk, level):
    assert classify(risk, CFG) == RiskLevel(level)


def test_not_applicable_is_excluded_and_weights_are_renormalized():
    d = run(mfa=S.not_applicable, encryption=S.not_applicable, backup=S.not_implemented)
    assert d["risk_score"] == 40  # 20 of the remaining 50
    assert next(c for c in d["controls"] if c["key"] == "backup")["effective_weight"] == 40
    assert next(c for c in d["controls"] if c["key"] == "mfa")["credit"] is None


def test_everything_not_applicable_gives_no_score():
    d = run(**{k: S.not_applicable for k in W})
    assert d["risk_score"] is None and d["risk_level"] is None


def test_unverified_risk_is_kept_apart_from_confirmed_risk():
    gap, unproven = run(mfa=S.not_implemented), run(mfa=S.insufficient_evidence)
    assert (gap["confirmed_risk"], gap["unverified_risk"]) == (25, 0)
    assert (unproven["confirmed_risk"], unproven["unverified_risk"]) == (0, 25)
    assert any("could not be verified" in x for x in unproven["explanation"])


def test_configuration_changes_the_result():
    cfg = ScoringConfig(low_max=10, medium_max=20, partial_credit=0.2, insufficient_credit=0.1)
    assert run(cfg, mfa=S.partially_implemented)["risk_score"] == 20
    assert run(cfg, mfa=S.partially_implemented)["risk_level"] == "medium"
    assert run(cfg, mfa=S.insufficient_evidence)["unverified_risk"] == 23


def test_zero_weight_controls_never_move_the_score():
    d = calculate([ScoredControl("a", "a", 100, S.implemented), ScoredControl("b", "b", 0, S.not_implemented)], CFG, 1, 2)
    assert d["risk_score"] == 0 and d["completeness"] == 50


def test_evidence_confidence_follows_the_evidence():
    assert run(basis=B.corroborated)["evidence_confidence"] == 100
    assert run(basis=B.questionnaire_only)["evidence_confidence"] == 40
    assert run(basis=B.none)["evidence_confidence"] == 0


def test_same_input_same_score():
    assert run(mfa=S.partially_implemented) == run(mfa=S.partially_implemented)
