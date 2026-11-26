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

## Planned comparisons

- **A:** Original Gemma with a reasonable baseline prompt.
- **B:** Original Gemma with a strong task prompt selected on development data.
- **C:** CodeGuard-Gemma with B’s frozen task prompt and comparable decoding and context limits.

Primary comparison C versus B isolates the post-training change under comparable inference. Compare B versus A to estimate the prompt effect. Choose metrics, prompts, and run configuration using development data. Freeze the selection, checkpoint and decoding settings before opening the private blind set. Keep the public synthetic pilot separate from the independent final benchmark. The evaluator dry run tests mock input handling and supplies no model quality measurements.
