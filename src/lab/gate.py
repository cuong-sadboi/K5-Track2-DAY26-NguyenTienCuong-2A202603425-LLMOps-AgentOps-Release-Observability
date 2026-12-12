"""Eval gate: so candidate với baseline theo policy có version (slide §3).

Gate không trả lời "candidate có tốt không" mà trả lời "có đủ bằng chứng để cho candidate đi tiếp không".
Ba kết quả:
- PASS: đủ bằng chứng và mọi check đạt.
- FAIL: đủ bằng chứng nhưng ít nhất một check không đạt.
- INCONCLUSIVE: chưa đủ bằng chứng -> KHÔNG được coi là pass.
"""

DECISIONS = ("PASS", "FAIL", "INCONCLUSIVE")
REQUIRED_METRICS = ("n", "judge_coverage", "json_valid_rate", "score", "tool_error_rate",
                    "p95_latency_ms", "cost_per_item_usd")
QUALITY_CHECKS = ("json_valid_rate", "tool_error_rate", "score_drop", "p95_latency_ratio", "cost_ratio")
EPS = 1e-9


def check(name: str, value, op: str, threshold) -> dict:
    """Tiện ích có sẵn: so `value` với `threshold`. `op` là "<=" hoặc ">="; bằng ngưỡng được tính là đạt."""
    if op == "<=":
        ok = value <= threshold + EPS
    elif op == ">=":
        ok = value >= threshold - EPS
    else:
        raise ValueError(op)
    return {"name": name, "value": value, "op": op, "threshold": threshold, "ok": ok}


def decide(baseline: dict, candidate: dict, policy: dict) -> dict:
    """Quyết định PASS / FAIL / INCONCLUSIVE.

    Tham số:
        baseline, candidate: dict metric (phần `metrics` trong report của `evaluate`).
        policy: nội dung `release/policy.yaml`.

    Trả về dict:
        {
          "decision": "PASS" | "FAIL" | "INCONCLUSIVE",
          "policy_version": policy["policy_version"],
          "checks": [ <dict do check() tạo ra>, ... ],
          "reasons": [ <chuỗi giải thích cho từng vấn đề>, ... ],
        }

    Luật (test công khai và test ẩn kiểm tra đúng các luật này):
    1. Bằng chứng — kiểm cho CẢ baseline và candidate:
       - mọi key trong REQUIRED_METRICS phải có mặt và khác None;
       - n >= policy["min_samples"];
       - judge_coverage >= policy["min_judge_coverage"];
       - baseline p95_latency_ms > 0 và baseline cost_per_item_usd > 0 (để tính được tỉ lệ).
       Thiếu bất kỳ điều nào -> "INCONCLUSIVE" (ưu tiên hơn FAIL), `reasons` nêu rõ thiếu gì.
    2. Nếu đủ bằng chứng, tạo đúng 5 check theo tên trong QUALITY_CHECKS:
       - "json_valid_rate":   candidate.json_valid_rate  >= absolute.json_valid_rate_min
       - "tool_error_rate":   candidate.tool_error_rate  <= absolute.tool_error_rate_max
       - "score_drop":        baseline.score - candidate.score <= relative.score_drop_max
       - "p95_latency_ratio": candidate.p95 / baseline.p95 <= relative.p95_latency_ratio_max
       - "cost_ratio":        candidate.cost / baseline.cost <= relative.cost_ratio_max
       Phải tính ĐỦ cả 5 check (không dừng ở check hỏng đầu tiên).
    3. Có check không đạt -> "FAIL", mỗi check hỏng có một dòng trong `reasons`. Ngược lại -> "PASS".

    Lưu ý: "score_drop" so với baseline chứ không so với một ngưỡng tuyệt đối, để bắt được trường hợp
    "tụt vài điểm nhưng vẫn trên ngưỡng" (slide §3, eval gate trong thực tế).
    """
    policy_version = policy.get("policy_version")

    # 1. Bằng chứng: thiếu bất kỳ điều kiện nào -> INCONCLUSIVE, trả về ngay (ưu tiên hơn FAIL),
    #    không tính check nào để tránh so sánh với None hoặc chia cho 0.
    missing = _evidence_problems(baseline, candidate, policy)
    if missing:
        return {"decision": "INCONCLUSIVE", "policy_version": policy_version, "checks": [], "reasons": missing}

    # 2. Đủ bằng chứng: tính ĐỦ cả 5 check, không dừng ở check hỏng đầu tiên.
    absolute, relative = policy["absolute"], policy["relative"]
    checks = [
        check("json_valid_rate", candidate["json_valid_rate"], ">=", absolute["json_valid_rate_min"]),
        check("tool_error_rate", candidate["tool_error_rate"], "<=", absolute["tool_error_rate_max"]),
        check("score_drop", baseline["score"] - candidate["score"], "<=", relative["score_drop_max"]),
        check("p95_latency_ratio", candidate["p95_latency_ms"] / baseline["p95_latency_ms"], "<=",
              relative["p95_latency_ratio_max"]),
        check("cost_ratio", candidate["cost_per_item_usd"] / baseline["cost_per_item_usd"], "<=",
              relative["cost_ratio_max"]),
    ]

    # 3. Mỗi check hỏng đúng một dòng lý do.
    reasons = [f"{c['name']} = {_fmt(c['value'])} không đạt (cần {c['op']} {c['threshold']})"
               for c in checks if not c["ok"]]
    return {"decision": "FAIL" if reasons else "PASS", "policy_version": policy_version,
            "checks": checks, "reasons": reasons}


def _evidence_problems(baseline: dict, candidate: dict, policy: dict) -> list[str]:
    """Liệt kê mọi lý do khiến chưa đủ bằng chứng (rỗng = đủ bằng chứng)."""
    problems = []
    for label, metrics in (("baseline", baseline), ("candidate", candidate)):
        metrics = metrics or {}
        absent = [key for key in REQUIRED_METRICS if metrics.get(key) is None]
        if absent:
            problems.append(f"{label}: thiếu metric {', '.join(absent)}")
        n, coverage = metrics.get("n"), metrics.get("judge_coverage")
        if n is not None and n < policy["min_samples"]:
            problems.append(f"{label}: n = {n} < min_samples = {policy['min_samples']}")
        if coverage is not None and coverage < policy["min_judge_coverage"] - EPS:
            problems.append(f"{label}: judge_coverage = {_fmt(coverage)} < min_judge_coverage = "
                            f"{policy['min_judge_coverage']}")
    # Mẫu số của hai tỉ lệ p95/cost phải dương.
    for key in ("p95_latency_ms", "cost_per_item_usd"):
        value = (baseline or {}).get(key)
        if value is not None and value <= 0:
            problems.append(f"baseline: {key} = {value} phải > 0 để tính tỉ lệ")
    return problems


def _fmt(value) -> str:
    return f"{value:.4f}" if isinstance(value, float) else str(value)
