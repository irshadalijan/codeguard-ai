# CodeGuard-Bench v0.1 methodology

The evaluation is independent of Halo. It scores raw model responses against approved records, with an inference-provider interface and a stored-prediction provider. Store one JSONL row per requested record, such as `{"id":"example-id","response":"{\"status\":\"no_findings\",\"findings\":[]}"}`. Preserve the raw response string. A repeated prediction ID fails input validation. Unknown IDs are counted and excluded from metrics.

## Scoring

| Metric | Rule |
| --- | --- |
| Finding precision, recall and F1 | Maximum-cardinality one-to-one matching requires category, identical file path, and at least one overlapping evidence line. A prediction must fall inside a supplied snippet. Same-category candidates are ordered by exact range first, then overlap and location. Unmatched predictions are false positives and unmatched gold findings are false negatives. F1 uses `2TP / (2TP + FP + FN)`. |
| Repeated or extra findings | The first prediction with a given category and exact path/range is eligible for matching. Further occurrences and all unmatched extra findings count as false positives. Unsupported evidence is counted separately and cannot match. |
| Clean false-positive rate | Clean rows with a schema-valid `findings` prediction divided by all gold `no_findings` rows. Read alongside structured validity and missing-output counts. |
| Vulnerability-category accuracy | Exact equality between sets of predicted and expected finding categories on gold `findings` rows, regardless of location. |
| Evidence and severity accuracy | Exact path and inclusive line range, and exact severity, reported separately among matched findings. A CWE is optional metadata and does not affect matching. |
| Structured validity | A single strict JSON object satisfying the answer schema. Extra text, malformed JSON, unknown fields, contradictory statuses and missing responses fail. A syntactically valid path outside the supplied snippets is scored as unsupported evidence separately. |
| Insufficient-context performance | Binary precision, recall and F1 for `insufficient_context`. A gold abstention missed for any reason counts as a false negative. An abstention on another label counts as a false positive. The status confusion table separates missing and invalid outputs. Missing-item text is subject to human audit, with no automatic text similarity score. |
| Family consistency | Among families containing all three gold statuses, a family passes if every row has the correct status and a one-to-one finding match without extras. The denominator is families, regardless of size. |

Invalid or missing predictions have no findings and miss any gold findings. The JSON report includes raw counts and metric numerators and denominators, per-category and per-status slices, and null values for zero denominators. The family bootstrap samples whole fixture families with replacement and reports seeded percentile intervals for finding F1, clean false-positive rate, insufficient-context F1 and family consistency. It requires at least two families, and reports the number of defined bootstrap replicates per metric.

## Strict evidence grounding

The existing `metrics` section retains lenient finding scores. Each slice adds a separate `grounding` section. Strict matching uses the same category, file and supported-range rules, then admits an edge only if inclusive line precision is at least **0.60**, recall at least **0.80**, and intersection-over-union at least **0.50**. Run maximum-cardinality matching independently on the strict graph, with the same deterministic exact-range, overlap and source-location ordering. Each prediction and gold finding contributes at most one match. Every unmatched or repeated prediction is a strict false positive, and every unmatched gold finding is a strict false negative. Freeze these settings before model inference.

Span metrics sum the line intersection from the lenient one-to-one alignment and use all predicted and gold span lengths as denominators. Precision is intersection over predicted lines, recall is intersection over gold lines, and IoU is intersection over their union. Unsupported and duplicate spans add predicted lines without adding overlap. Missing and invalid responses leave gold lines in the denominator. `unsupported_evidence` counts predictions outside supplied snippets. This penalizes broad ranges without requiring exact boundary spelling.

A grounded case succeeds only with the correct status and no unmatched strict findings in either direction. Clean failure rate counts a finding, invalid or missing output, or an unnecessary abstention on a clean case. Report this rate, answerable abstention, structured validity, grounded case success and strict recall alongside F1. A lower lenient false-positive rate alone cannot establish an improvement if coverage, grounding or correct abstention deteriorates. The family bootstrap also covers strict grounded F1 and clean failure rate.

## Planned comparisons

- **A:** Original Gemma with a reasonable baseline prompt.
- **B:** Original Gemma with a strong task prompt selected on development data.
- **C:** CodeGuard-Gemma with B’s frozen task prompt and comparable decoding and context limits.

Primary comparison C versus B isolates the post-training change under comparable inference. Compare B versus A to estimate the prompt effect. Choose metrics, prompts, and run configuration using development data. Freeze the selection, checkpoint and decoding settings before opening the private blind set. Keep the public synthetic pilot separate from the independent final benchmark. The evaluator dry run tests mock input handling and supplies no model quality measurements.

The [development comparison run sheet](planning/evaluation-comparison-run-sheet.md) pins the v0.2.18 roster, candidate prompt digests, matched settings, and selection order.

## Planned shortcut ablations

On development only, run context-only, code-only and full-context views with the same case IDs, decoding budget and provenance. Score all three against the original full-input labels and track changes in abstention and grounding. Context-only accuracy is a leakage diagnostic. Code-only abstention can be appropriate when the condition lives in a second source, so report those dependency slices separately. Use paired family resampling for comparisons. Static `diagnose` output identifies candidate phrases, repeated contexts and answer openings, correlated file or symbol names, code-length cues, and cross-family clones. These ablation experiments have not been run.

## Phase 2A development gating

Run the main development comparison on complete, human-approved families from the frozen development split. Hold the record roster fixed across views and models. The `infer-mock` command exercises the orchestration path and the three planned views. Its outputs carry mock identity. User-supplied stored responses still support evaluator development. Reports from that route are unverified as model-performance evidence. `evaluate-measured` requires a sealed model run with actual provenance, dataset and split digests, and the verified request roster. Provider errors stay in the denominator. The v0.2.18 rehearsal covered 33 development records in 11 families across all six categories, using both prompts and all three views. No model comparison has been measured. [Inference workflow](inference-orchestration.md) · [CPU-only rehearsal](../reports/cpu-mock-evaluation-v0.2.18.md)

The assessor calibration seed uses existing human-reviewed development labels. It stays separate from the independent final benchmark and cannot supply automatic truth for qualification. Main training export can include a scoped deterministic family. Measured development inference still uses the frozen human-reviewed roster. [Assessment and calibration policy](automated-verification.md)
