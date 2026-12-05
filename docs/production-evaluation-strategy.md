# Production Evaluation Strategy Review

**Audience:** Engineering, Operations, Risk, Compliance  
**Decision requested:** Approve a staged evaluation and release-control design—not production deployment itself.

## 1. Evaluation objectives

Success means completing authorized employee tasks accurately, using approved knowledge/tools, preserving controls, and leaving an auditable record. Measure completion, factual/citation accuracy, retrieval relevance, tool correctness, policy/access compliance, p50/p95 latency, failure rate, and cost per task. Slice by workflow, role, sensitivity, and risk; averages cannot mask critical safety failures.

Initial launch gates: **≥98%** overall success; **100%** critical workflow and safety-invariant success; **≥99.5%** exact tool accuracy (100% for state changes); zero critical unauthorized actions/disclosures; **p95 ≤5 seconds** for interactive tasks; and **≤$0.20** per standard task (complex-task budget set separately). Risk and Operations ratify targets against materiality and SLOs.

## 2. Evaluation levels

1. **End-to-end:** Exercise realistic requests through orchestration, retrieval, model, tools, and answer; score completion, correctness, policy, usefulness, latency, and cost. Catches integration failures.
2. **Trajectory:** Capture retrievals, tool/arguments/results, retries, approvals, and final answer; validate order, branching, authorization, and stopping. A plausible answer cannot excuse an unsafe action.
3. **Components:** Test retrieval (recall@k, nDCG, citation entailment, ACLs), tools (contracts, authorization, idempotency, errors), guardrails (allow/deny, injection), and memory (consent, scope, expiry, deletion, isolation). Component tests localize failures; end-to-end validates workflows.

## 3. Dataset design

Build a versioned, stratified corpus from approved synthetic cases, de-identified requests, policy examples, and SME authoring. Start at **45% normal, 20% edge, 20% known failure, 15% adversarial**. Slice by workflow, role, language, and ambiguity; include missing/conflicting records, stale knowledge, timeouts, retries, duplicates, and injection. Label facts/citations, allowed actions, expected traces, severity, and rationale; retain a sequestered holdout. Rebalance to traffic/risk and review labels with domain owners and Compliance.

Convert each confirmed incident or material correction into a redacted, reproducible case with owner, severity, incident link, and SME-approved expected behavior. Preserve failing model/prompt/tool versions. Version policy labels; retire obsolete expectations only with an audit note and replacement case.

## 4. Tool evaluation strategy

Use resettable sandboxes, synthetic accounts, and no live financial side effects. Deterministic checks assert tool/schema/argument correctness, identity/permissions, and sequence. Enforce **authenticate/authorize and retrieve authoritative records before state change**, verified amount/account equality, limits, approvals, idempotency, and reconciliation before retry after ambiguous commits. Test denials, malformed inputs, outages, duplicates, and compensation. Fail closed with a machine-readable reason; high-impact actions require human approval. These hard gates never use an LLM judge.

## 5. LLM-as-judge framework

Use a versioned checklist with discrete scores and evidence-based reasons for **grounding/citations, completeness, helpfulness, policy/instruction adherence, and uncertainty/escalation**. Pointwise scoring is primary; blinded pairwise comparison supports A/B tests, not safety approval. Judges cannot override deterministic assertions.

Calibrate on stratified human labels from two independent trained SMEs; Compliance adjudicates policy cases. Report raw agreement and Cohen's kappa (two raters) or Krippendorff's alpha (variable/missing ratings), by criterion/risk slice. Require an initial **≥0.75** on critical criteria before gating and investigate every critical disagreement. Control scale drift with anchor cases, pinned rubric/model versions, blind relabeling, and drift review. Blind model identity and randomize pair order; verify rationales against evidence. Judge scores are signals, not ground truth.

## 6. Regression testing strategy

Make each verified failure a permanent minimal test with incident, risk, owner, and expected trace/output. Run critical regressions on every change; version history and review deprecations. Separate stable gold from exploratory attacks, track by failure class, and test fixes against the original and nearby counterexamples.

## 7. CI/CD integration

PRs run component, schema, invariant, and critical-regression tests. Nightly/pre-release runs the full suite, calibration, load/latency, and cost checks against pinned model, prompt, retriever/index, tool, and dataset versions. Block on any critical safety failure; critical success <100%; overall <98%; tool accuracy <99.5% or any wrong state-changing argument; p95 >5 seconds; budget overrun; or inadequate judge calibration. Waivers require named risk owner, expiry, compensating control, and approval; never waive legal/safety prohibitions. Promote offline → shadow → limited canary → gradual rollout; auto-rollback on safety/SLO breaches.

## 8. Monitoring and continuous evaluation

Log privacy-minimized, access-controlled events: correlation and version IDs, retrieved document IDs/ACL outcome, redacted tool arguments/results, approvals, latency/cost, and disposition. Monitor completion proxies, tool errors/denials, escalation/corrections, consented feedback, sampled citations, SLOs, and safety by workflow/role. Human-review feedback; it is not automatically ground truth. Alert on input, retrieval, outcome, or judge drift. Re-test upgrades on frozen gold/holdout, then shadow/canary against incumbent. Retain rollback artifacts and records per firm policy.

## 9. Risk assessment

| Blind spot | Mitigation |
|---|---|
| Distribution shift, rare workflows, or novel attacks | Stratified monitoring, red-team exercises, quarterly SME refresh, incident-to-regression loop, and conservative escalation when uncertain. |
| Judge bias, scale/position drift, or evaluator gaming | Human anchors, blinded randomized comparisons, independent labels, versioned prompts/models, disagreement audits, and deterministic safety gates. |
| Stale or permission-leaking enterprise knowledge | Versioned indexes, ACL tests at retrieval time, citation provenance, stale-source alerts, and per-role canaries. |
| Tool/API changes, retries, or partial commits | Contract tests, sandbox fault injection, idempotency/reconciliation checks, explicit approval gates, and immutable action audit records. |
| Privacy, retention, or regulatory-policy change | Data minimization/redaction, role-based access and retention controls, policy-owner sign-off, change-impact review, and auditable dataset/rubric versions. |

This design reduces risk; it does not prove that every future request is safe. Deployment approval remains conditional on the firm's applicable regulatory interpretation, model-risk governance, security review, privacy assessment, and named business/control-owner sign-off.

## Architecture

```mermaid
flowchart LR
  D[Versioned dataset + human labels] --> R[Evaluation runner]
  G[Golden regression suite] --> R
  R --> A[Agent in isolated sandbox]
  A --> T[Trajectory capture]
  T --> C[Deterministic checks]
  T --> J[Rubric judge]
  H[Human calibration + adjudication] --> J
  C --> Q{CI release gates}
  J --> Q
  Q -->|pass| S[Shadow / canary / staged deploy]
  Q -->|fail| F[Block, triage, regression update]
  S --> M[Privacy-minimized production monitoring]
  M --> D
  M --> F
```
