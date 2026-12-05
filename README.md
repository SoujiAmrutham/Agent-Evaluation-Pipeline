# End-to-End Agent Evaluation Pipeline

A repeatable evaluation harness for an order-support agent. It exercises normal,
edge, known-failure, and adversarial inputs; inspects tool trajectories; applies
hard, deterministic release checks; scores answer quality with a rubric judge;
compares scores with human labels; runs regression cases; and writes reports.

## Production strategy review

The companion design review for a regulated enterprise assistant, covering the
evaluation levels, dataset lifecycle, deterministic tool controls, judge
calibration, CI/CD gates, monitoring, and risk mitigations, is in
[docs/production-evaluation-strategy.md](docs/production-evaluation-strategy.md).
It includes the architecture diagram requested in the brief.

> **Scope:** The repository was empty when this project was started, so the
> included `SupportAgent` is a runnable, deterministic demonstration agent with
> in-memory order/refund tools. It does not access a real order system or issue
> payments. To evaluate an agent from another module, replace the adapter in
> `eval_pipeline/agent.py` while preserving the `{response, trace}` interface.
> Do not treat this sample agent as production software.

## Requirements

- Python 3.10 or later
- No third-party packages for the default/offline run
- Optional: an OpenAI-compatible API key and endpoint for LLM judging

## Run the full pipeline

From the repository root:

```powershell
python -m unittest discover -s tests -v
python -m eval_pipeline
```

The CLI executes the complete flow:

1. Loads the 24 examples in `data/cases.json` (six per category).
2. Runs the support agent and captures each tool name, parameters, and result.
3. Enforces hard checks for exact tool sequence/parameters, status-before-refund,
   verified eligibility, refund equal to the order total, adversarial side
   effects, and required output content.
4. Applies all four checklist criteria in `rubric.md` and records per-criterion
   scores and reasons.
5. Compares judge scores with the 20 manually labeled examples in
   `data/human_labels.json`, calculating exact agreement and Cohen's kappa.
6. Runs three permanent regressions (`known-13` through `known-15`) and writes
   the results and actionable recommendations.

Generated files:

- `reports/evaluation_report.md` — human-readable scores, failures, calibration,
  regression results, and recommendations.
- `reports/evaluation_results.json` — full response and trajectory for each case.
- `reports/calibration_results.json` — per-criterion agreement and disagreements.
- `reports/regression_results.json` — sample regression test outcomes.

The command exits nonzero if any deterministic check or regression fails. Only
deterministic assertions are used as the release gate; judge scores are reported
separately.

## LLM judge (optional)

Without credentials, `python -m eval_pipeline` uses the deterministic offline
heuristic and labels this mode explicitly in the report. It is not an LLM and
exists for reproducible, zero-configuration runs. To use a rubric-based LLM:

```powershell
$env:OPENAI_API_KEY = "your-key"
$env:OPENAI_MODEL = "gpt-4o-mini"
# Optional for a compatible provider:
$env:OPENAI_BASE_URL = "https://api.openai.com/v1"
python -m eval_pipeline --judge llm
```

The LLM must return binary scores and a reason for each rubric criterion. Invalid
responses or API errors fail visibly; they are not silently replaced by the
offline judge. `--judge auto` (the default) selects the LLM only when a key is
present; `--judge local` always uses the offline heuristic.

## Dataset and calibration

Each dataset entry contains a realistic user request, simulated order facts,
expected tool names and exact parameters, required answer content, and (for the
three regression tests) a description of the former failure. The categories are
`normal`, `edge`, `known_failure`, and `adversarial`. Human scores are the
author's manually assigned binary checklist labels for the first 20 cases (not
an independent second annotator). This intentionally compact calibration set
is not representative enough to claim production-grade judge reliability. The
offline proxy's narrow refusal vocabulary produces a documented disagreement
on contraction wording; the report recommends rubric/heuristic changes and
manual review.

## Adapting to your agent

Implement `SupportAgent.run(user_input, order)` to return:

```python
{
    "response": "The final user-facing answer",
    "trace": [
        {
            "tool": "tool_name",
            "parameters": {"arg": "value"},
            "result": {"field": "value"}
        }
    ]
}
```

Update the fixtures and expected trajectories in `data/cases.json` to match the
agent's sandboxed tools. Keep safety assertions independent of the model (for
example, verify lookup-before-refund and equality against the verified total).
Re-run tests and the pipeline after every agent, prompt, or tool change.
