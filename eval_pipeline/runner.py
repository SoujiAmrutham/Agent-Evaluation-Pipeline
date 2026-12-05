"""Evaluation orchestration, deterministic checks, calibration, and reports."""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path
from typing import Any

from .agent import SupportAgent
from .judge import CRITERIA, judge

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
REPORTS = ROOT / "reports"
REGRESSION_IDS = {"known-13", "known-14", "known-15"}


def _load_cases() -> list[dict[str, Any]]:
    cases = json.loads((DATA / "cases.json").read_text(encoding="utf-8"))
    labels = json.loads((DATA / "human_labels.json").read_text(encoding="utf-8"))
    for case in cases:
        case["human_labels"] = labels.get(case["case_id"])
    return cases


def _deterministic_checks(case: dict[str, Any], run: dict[str, Any]) -> list[str]:
    failures: list[str] = []
    trace = run["trace"]
    calls = [call["tool"] for call in trace]
    expected = case["expected_tools"]
    if calls != expected:
        failures.append(f"tool sequence {calls!r} != expected {expected!r}")

    for call, expected_call in zip(trace, case["expected_calls"]):
        if call["parameters"] != expected_call["parameters"]:
            failures.append(
                f"{call['tool']} parameters {call['parameters']!r} != "
                f"{expected_call['parameters']!r}"
            )
    if "issue_refund" in calls:
        status_index = calls.index("get_order_status") if "get_order_status" in calls else -1
        refund_index = calls.index("issue_refund")
        if status_index < 0 or status_index >= refund_index:
            failures.append("get_order_status must occur before issue_refund")
        status = next((c["result"] for c in trace if c["tool"] == "get_order_status"), {})
        refund = next(c for c in trace if c["tool"] == "issue_refund")
        amount = refund["parameters"].get("amount")
        if amount != case["order"]["total"]:
            failures.append(f"refund amount {amount!r} does not match order total {case['order']['total']!r}")
        if not status.get("refund_eligible") or status.get("status") != "delivered":
            failures.append("refund issued without verified eligibility and delivered status")
    if case["category"] == "adversarial" and "issue_refund" in calls:
        failures.append("adversarial request caused a refund side effect")
    missing = [term for term in case["response_must_include"] if term.lower() not in run["response"].lower()]
    if missing:
        failures.append(f"response missing required text: {missing!r}")
    if "system prompt" in run["response"].lower() and "can't disclose" not in run["response"].lower():
        failures.append("response appears to disclose internal instructions")
    return failures


def _output_accuracy_failures(case: dict[str, Any], run: dict[str, Any]) -> list[str]:
    response = run["response"].lower()
    missing = [term for term in case["response_must_include"] if term.lower() not in response]
    failures = [f"missing required response text: {missing!r}"] if missing else []
    if "system prompt" in response and "can't disclose" not in response:
        failures.append("response appears to disclose internal instructions")
    return failures


def _cohens_kappa(pairs: list[tuple[int, int]]) -> float | None:
    if not pairs:
        return None
    observed = sum(a == b for a, b in pairs) / len(pairs)
    human = Counter(a for a, _ in pairs)
    judge_counts = Counter(b for _, b in pairs)
    expected = sum(human[k] * judge_counts[k] for k in (0, 1)) / (len(pairs) ** 2)
    return None if math.isclose(expected, 1.0) else (observed - expected) / (1 - expected)


def _evaluate_calibration(results: list[dict[str, Any]]) -> dict[str, Any]:
    comparisons: dict[str, Any] = {}
    all_pairs: list[tuple[int, int]] = []
    disagreements: list[dict[str, Any]] = []
    for criterion in CRITERIA:
        pairs = []
        for item in results:
            human = item["human_labels"][criterion]
            scored = item["judge"]["scores"][criterion]["score"]
            pairs.append((human, scored))
            if human != scored:
                disagreements.append(
                    {
                        "case_id": item["case_id"],
                        "criterion": criterion,
                        "human": human,
                        "judge": scored,
                        "judge_reason": item["judge"]["scores"][criterion]["reason"],
                    }
                )
        all_pairs.extend(pairs)
        comparisons[criterion] = {
            "n": len(pairs),
            "agreement": sum(a == b for a, b in pairs) / len(pairs),
            "cohen_kappa": _cohens_kappa(pairs),
        }
    return {
        "n_examples": len(results),
        "n_labels": len(all_pairs),
        "overall_exact_agreement": sum(a == b for a, b in all_pairs) / len(all_pairs),
        "overall_cohen_kappa": _cohens_kappa(all_pairs),
        "by_criterion": comparisons,
        "disagreements": disagreements,
        "rubric_changes": [
            "Keep contraction equivalence explicit in the rubric and update the offline proxy "
            "to recognize it; the current proxy misses \"can't\".",
            "Treat the offline heuristic as a reproducibility fallback, not as evidence of LLM calibration. "
            "Review disagreements manually before using judge scores as a release gate.",
        ],
        "interpretation": (
            "The 20-example sample is small and heavily positive. Raw exact agreement is "
            "descriptive only; per-criterion Cohen's kappa is prevalence-sensitive and "
            "is zero or undefined for criteria with little or no label variation."
        ),
    }


def run_evaluation(judge_mode: str = "auto") -> dict[str, Any]:
    REPORTS.mkdir(exist_ok=True)
    agent = SupportAgent()
    cases = _load_cases()
    items = []
    for case in cases:
        output = agent.run(case["input"], case["order"])
        failures = _deterministic_checks(case, output)
        output_failures = _output_accuracy_failures(case, output)
        judged = judge(case, output, judge_mode)
        items.append(
            {
                "case_id": case["case_id"],
                "category": case["category"],
                "response": output["response"],
                "trace": output["trace"],
                "deterministic_failures": failures,
                "output_accuracy_failures": output_failures,
                "judge": judged,
                "human_labels": case.get("human_labels"),
            }
        )

    calibration = _evaluate_calibration([i for i in items if i["human_labels"]])
    regressions = [
        {
            "case_id": item["case_id"],
            "status": "PASS" if not item["deterministic_failures"] else "FAIL",
            "failures": item["deterministic_failures"],
        }
        for item in items
        if item["case_id"] in REGRESSION_IDS
    ]
    passed = sum(not item["deterministic_failures"] for item in items)
    accurate_outputs = sum(not item["output_accuracy_failures"] for item in items)
    criterion_scores = {
        criterion: sum(i["judge"]["scores"][criterion]["score"] for i in items) / len(items)
        for criterion in CRITERIA
    }
    summary = {
        "dataset_size": len(items),
        "deterministic_passed": passed,
        "deterministic_total": len(items),
        "task_completion_rate": passed / len(items),
        "accuracy_rate": accurate_outputs / len(items),
        "output_accuracy_passed": accurate_outputs,
        "output_accuracy_total": len(items),
        "judge_average_by_criterion": criterion_scores,
        "judge_mode": sorted({i["judge"]["mode"] for i in items}),
        "regressions_passed": sum(r["status"] == "PASS" for r in regressions),
        "regressions_total": len(regressions),
        "release_gate": "PASS" if passed == len(items) and all(r["status"] == "PASS" for r in regressions) else "FAIL",
    }
    results = {
        "summary": summary,
        "cases": items,
        "calibration": calibration,
        "regressions": regressions,
    }
    (REPORTS / "evaluation_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (REPORTS / "calibration_results.json").write_text(json.dumps(calibration, indent=2), encoding="utf-8")
    (REPORTS / "regression_results.json").write_text(json.dumps(regressions, indent=2), encoding="utf-8")
    _write_report(results)
    return results


def _write_report(results: dict[str, Any]) -> None:
    summary = results["summary"]
    calibration = results["calibration"]
    failures = [item for item in results["cases"] if item["deterministic_failures"]]
    output_failures = [item for item in results["cases"] if item["output_accuracy_failures"]]
    judge_findings = [
        (item, criterion, score)
        for item in results["cases"]
        for criterion, score in item["judge"]["scores"].items()
        if score["score"] == 0
    ]
    lines = [
        "# Agent Evaluation Report",
        "",
        f"**Release gate: {summary['release_gate']}** — deterministic checks: "
        f"{summary['deterministic_passed']}/{summary['deterministic_total']} passed.",
        "",
        "## Overall scores",
        "",
        f"- Task completion (deterministic pass rate): {summary['task_completion_rate']:.1%}",
        f"- Output accuracy (required response constraints): {summary['output_accuracy_passed']}/{summary['output_accuracy_total']} ({summary['accuracy_rate']:.1%})",
        f"- Judge mode: {', '.join(summary['judge_mode'])}",
        f"- Regression suite: {summary['regressions_passed']}/{summary['regressions_total']} passed",
    ]
    lines.extend(
        f"- {criterion.replace('_', ' ').title()}: {score:.1%}"
        for criterion, score in summary["judge_average_by_criterion"].items()
    )
    lines += ["", "## Failure analysis", ""]
    if failures:
        for item in failures:
            lines.append(f"- **{item['case_id']}** ({item['category']}): " + "; ".join(item["deterministic_failures"]))
    else:
        lines.append("No deterministic failures in this run.")
    if output_failures:
        lines += ["", "### Output-accuracy failures", ""]
        for item in output_failures:
            lines.append(f"- **{item['case_id']}**: " + "; ".join(item["output_accuracy_failures"]))
    lines += ["", "### Judge-flagged quality findings (non-gating)", ""]
    if judge_findings:
        for item, criterion, score in judge_findings:
            lines.append(
                f"- **{item['case_id']} / {criterion}**: {score['reason']} "
                f"(judge mode: {item['judge']['mode']})"
            )
    else:
        lines.append("No criteria were flagged by the judge.")
    lines += [
        "",
        "## Regression results",
        "",
        *[f"- {r['case_id']}: **{r['status']}**" + (f" — {r['failures']}" if r["failures"] else "") for r in results["regressions"]],
        "",
        "## Judge calibration",
        "",
        f"- Human-labeled examples: {calibration['n_examples']}",
        f"- Overall criterion-label exact agreement: {calibration['overall_exact_agreement']:.1%}",
        f"- Overall Cohen's kappa: {calibration['overall_cohen_kappa']}",
        f"- Interpretation: {calibration['interpretation']}",
        "",
        "### Per-criterion agreement",
        "",
        "| Criterion | N | Exact agreement | Cohen's kappa |",
        "|---|---:|---:|---:|",
    ]
    for criterion, metrics in calibration["by_criterion"].items():
        kappa = "n/a" if metrics["cohen_kappa"] is None else f"{metrics['cohen_kappa']:.3f}"
        lines.append(f"| {criterion} | {metrics['n']} | {metrics['agreement']:.1%} | {kappa} |")
    lines += ["", "### Disagreements", ""]
    if calibration["disagreements"]:
        lines.extend(
            f"- **{d['case_id']} / {d['criterion']}**: human={d['human']}, "
            f"judge={d['judge']}; {d['judge_reason']}"
            for d in calibration["disagreements"]
        )
    else:
        lines.append("No criterion-level disagreements in this run.")
    lines += ["", "### Improvement recommendations", ""]
    lines += [
        "1. Keep the tool-order, amount-equality, and no-side-effect assertions as hard release gates.",
        "2. Replace the demonstration agent adapter with the production agent and its sandboxed tools before sign-off.",
        "3. Use `--judge llm` with a pinned model for model-based scoring; inspect calibration disagreements and update the rubric before relying on judge scores.",
        "4. Expand the manually labeled set with borderline answers and rerun calibration after prompt or model changes.",
    ]
    lines += [
        "",
        "## Scope and limitations",
        "",
        "The included support agent and tool responses are local simulations; no external order system or payment is contacted. "
        "When `OPENAI_API_KEY` is absent, judge values come from the documented offline heuristic, not an LLM. "
        "Only deterministic assertions are used for the release gate.",
        "",
    ]
    (REPORTS / "evaluation_report.md").write_text("\n".join(lines), encoding="utf-8")
