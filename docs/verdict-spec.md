# Verdict & Anti-Hallucination Specification

## 1. Status Definitions

| Status | Meaning |
| :--- | :--- |
| `PASS` | All required acceptance criteria (ACs) passed **with required evidence present**. |
| `FAIL` | At least one required AC failed with concrete execution evidence (product defect). |
| `ERROR` | Tooling, script syntax, or runner exception occurred (not a proven product defect). |
| `BLOCKED` | Environment, device, or precondition check failed before/during execution. |
| `NEEDS_CLARIFICATION` | Requirement or expected outcome is ambiguous or missing; awaiting human confirmation. |
| `PARTIAL` | At least one AC passed, while remaining required ACs are `MANUAL` or `NOT_RUN`. |
| `MANUAL` | All required ACs require manual verification. |
| `NOT_RUN` | No required AC has been executed yet. |

`flaky: bool` is an **independent marker**, never a replacement status. If an AC fails on an earlier attempt and passes on a later retry within the same run lineage, the original failed attempt is preserved and `flaky=True` is set.

## 2. Evidence Enforcement Rule (Anti-Hallucination Gate)

For any automated AC whose raw execution result reports `PASS`:
- If `required_evidence` is configured (default: `["log"]` or `["screenshot", "log"]` for UI adapters) and any required evidence type is missing or points to a non-existent/empty file, **`VerdictEngine` MUST reject `PASS` and downgrade the AC to `ERROR`** with reason `MISSING_REQUIRED_EVIDENCE`.

## 3. Case-Level Aggregation Precedence

Given all **required** ACs of a `TestCase` (optional ACs are reported separately and do not block `PASS`):

1. Any required AC is `FAIL` -> **`FAIL`**
2. Else any required AC is `ERROR` -> **`ERROR`**
3. Else any required AC is `BLOCKED` -> **`BLOCKED`**
4. Else any required AC is `NEEDS_CLARIFICATION` -> **`NEEDS_CLARIFICATION`**
5. Else all required ACs are `PASS` -> **`PASS`**
6. Else any required AC is `PASS` (with others `MANUAL` or `NOT_RUN`) -> **`PARTIAL`**
7. Else all required ACs are `MANUAL` -> **`MANUAL`**
8. Else -> **`NOT_RUN`**
