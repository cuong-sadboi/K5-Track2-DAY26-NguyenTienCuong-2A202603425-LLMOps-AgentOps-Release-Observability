"""Test riêng cho các trường hợp biên của digest (CP2), gate (CP3) và release (CP4).

Chạy: pytest -q tests/test_my_gate_release.py
"""

import json

import pytest

from lab.bundle import compute_digest
from lab.gate import QUALITY_CHECKS, decide
from lab.release import AUDIT_FIELDS, decide_and_record

BUNDLE = {"name": "x", "model": "logix-mini", "params": {"temperature": 0.2, "max_tokens": 256},
          "prompt": "Trả về JSON", "tools": [{"name": "lookup_order", "parameters": {"order_id": "string"}}]}


# ---------- CP2: digest ----------
def test_digest_ignores_key_order_at_every_level():
    reordered = {"tools": [{"parameters": {"order_id": "string"}, "name": "lookup_order"}],
                 "prompt": "Trả về JSON", "params": {"max_tokens": 256, "temperature": 0.2}, "model": "logix-mini"}
    assert compute_digest(reordered) == compute_digest(BUNDLE)


def test_digest_ignores_descriptive_fields():
    assert compute_digest({**BUNDLE, "commit_message": "khác", "name": "y"}) == compute_digest(BUNDLE)


@pytest.mark.parametrize("path, value", [
    (("model",), "logix-pro"),
    (("prompt",), "Trả về JSON hợp lệ"),
    (("params", "max_tokens"), 40),
    (("tools", 0, "parameters"), {"orderId": "string"}),
])
def test_digest_changes_with_any_pinned_field(path, value):
    other = json.loads(json.dumps(BUNDLE))
    target = other
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    assert compute_digest(other) != compute_digest(BUNDLE)


# ---------- CP3: gate ----------
def test_gate_inconclusive_when_metric_missing_or_none(policy, metrics):
    base = metrics()
    del base["cost_per_item_usd"]
    assert decide(base, metrics(), policy)["decision"] == "INCONCLUSIVE"
    assert decide(metrics(), metrics(score=None), policy)["decision"] == "INCONCLUSIVE"


def test_gate_inconclusive_on_low_judge_coverage_of_baseline(policy, metrics):
    g = decide(metrics(judge_coverage=0.7), metrics(), policy)
    assert g["decision"] == "INCONCLUSIVE"
    assert any("baseline" in r and "judge_coverage" in r for r in g["reasons"])


def test_gate_inconclusive_when_baseline_ratio_denominator_is_zero(policy, metrics):
    assert decide(metrics(p95_latency_ms=0.0), metrics(), policy)["decision"] == "INCONCLUSIVE"
    assert decide(metrics(cost_per_item_usd=0.0), metrics(), policy)["decision"] == "INCONCLUSIVE"


def test_gate_inconclusive_wins_over_fail(policy, metrics):
    g = decide(metrics(), metrics(n=5, tool_error_rate=0.5, json_valid_rate=0.1), policy)
    assert g["decision"] == "INCONCLUSIVE"


def test_gate_boundaries_count_as_enough_evidence_and_pass(policy, metrics):
    cand = metrics(n=policy["min_samples"], judge_coverage=policy["min_judge_coverage"],
                   score=0.8 - policy["relative"]["score_drop_max"])
    assert decide(metrics(), cand, policy)["decision"] == "PASS"


def test_gate_fails_small_drop_even_when_score_is_still_high(policy, metrics):
    g = decide(metrics(score=0.95), metrics(score=0.92), policy)
    assert g["decision"] == "FAIL"
    assert [c["name"] for c in g["checks"] if not c["ok"]] == ["score_drop"]


def test_gate_reports_every_failed_check(policy, metrics):
    cand = metrics(json_valid_rate=0.5, tool_error_rate=0.5, score=0.5, p95_latency_ms=5000.0,
                   cost_per_item_usd=0.001)
    g = decide(metrics(), cand, policy)
    assert g["decision"] == "FAIL"
    assert [c["name"] for c in g["checks"]] == list(QUALITY_CHECKS)
    assert not any(c["ok"] for c in g["checks"])
    assert len(g["reasons"]) == len(QUALITY_CHECKS)
    assert g["policy_version"] == policy["policy_version"]


# ---------- CP4: release ----------
class FakeRegistry:
    def __init__(self):
        self.labels = {"production": 1}
        self.versions = {1: {"version": 1, "digest": "sha256:aaaa"}}

    def register(self, bundle):
        for entry in self.versions.values():
            if entry["digest"] == bundle.digest:
                return entry
        version = max(self.versions) + 1
        self.versions[version] = {"version": version, "digest": bundle.digest}
        return self.versions[version]

    def set_label(self, version, label="production", reason=""):
        self.labels[label] = version
        return self.versions[version]

    def by_label(self, label="production"):
        return self.versions[self.labels[label]]


class FakeBundle:
    digest = "sha256:bbbb"
    data = {}
    path = None


def _release(tmp_path, policy, decision, override=None):
    reg = FakeRegistry()
    rec = decide_and_record(release_id="rel-mine", gate_result={"decision": decision}, candidate=FakeBundle(),
                            baseline_entry=reg.by_label(), registry=reg, audit_path=tmp_path / "audit.jsonl",
                            policy=policy, dataset_version="ds-x", evidence={"gate": "g.json"}, actor="me",
                            override=override)
    return reg, rec


def _audit_lines(tmp_path):
    path = tmp_path / "audit.jsonl"
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


def test_release_inconclusive_pauses_without_touching_production(tmp_path, policy):
    reg, rec = _release(tmp_path, policy, "INCONCLUSIVE")
    assert rec["action"] == "paused"
    assert reg.labels["production"] == 1 and rec["production_version_after"] == 1
    assert rec["candidate_version"] == 2  # vẫn được đăng ký


def test_release_valid_override_promotes_and_is_audited(tmp_path, policy):
    override = {"name": "emergency-promotion-v1", "reason": "Sales ép lên", "ticket": "INC-1"}
    reg, rec = _release(tmp_path, policy, "FAIL", override=override)
    assert rec["action"] == "override-promoted"
    assert reg.labels["production"] == 2 and rec["production_version_after"] == 2
    assert rec["override"] == override
    assert json.loads(_audit_lines(tmp_path)[0])["override"]["ticket"] == "INC-1"


@pytest.mark.parametrize("override", [
    {"name": "not-in-policy", "reason": "gấp", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "   ", "ticket": "INC-1"},
    {"name": "emergency-promotion-v1", "reason": "gấp"},
    {"name": "emergency-promotion-v1", "reason": None, "ticket": "INC-1"},
])
def test_release_invalid_override_has_no_side_effects(tmp_path, policy, override):
    reg = FakeRegistry()
    with pytest.raises(ValueError):
        decide_and_record(release_id="rel-bad", gate_result={"decision": "FAIL"}, candidate=FakeBundle(),
                          baseline_entry=reg.by_label(), registry=reg, audit_path=tmp_path / "audit.jsonl",
                          policy=policy, dataset_version="ds-x", evidence={}, actor="me", override=override)
    assert reg.labels["production"] == 1
    assert _audit_lines(tmp_path) == []


def test_release_audit_record_has_exact_fields(tmp_path, policy):
    _, rec = _release(tmp_path, policy, "PASS")
    assert list(rec) == list(AUDIT_FIELDS)
    assert rec["stage"] == "production" and rec["override"] is None
    assert rec["release_id"] == "rel-mine" and rec["policy_version"] == policy["policy_version"]
    assert rec["baseline_version"] == 1 and rec["baseline_digest"] == "sha256:aaaa"
    assert json.loads(_audit_lines(tmp_path)[0]) == rec
