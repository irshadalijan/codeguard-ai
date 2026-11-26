# Labeling and human review

Classify the case using the supplied code and the effective application context. Consider authentication, ownership, value/syntax boundaries, input limits, data minimization and deployed configuration. An upstream control counts only when the case shows that it covers the specific path under review.

- Use `findings` when the supplied evidence supports a security defect. Anchor it to the supplied file and line interval for the affected seam, state the observed control gap, and recommend a defensive fix. Add a CWE only when its definition fits.
- Use `no_findings` when the reviewed boundary is benign or the relevant control is established by the evidence. A single record covers its supplied scope.
- Use `insufficient_context` when a security conclusion depends on missing evidence. Name the specific guard, policy, serializer, adapter, effective config or other artifact required to decide. Avoid treating missing evidence as proof of safety or of a defect.

Synthetic cases are deliberately limited static snippets without exploit payloads or live targets. Documented cases need a verifiable source revision, license and supporting evidence. Reviewers check the provenance, label, specificity of evidence, CWE and severity, realistic controls, absence of confidential information, and group assignment. Diverse negative cases should include code that looks risky in isolation but is correctly protected in the effective context.

## Review workflow

`codeguard review DATA --output QUEUE` produces pending row IDs and a SHA-256 binding to their data and label. After inspecting each record, the reviewer writes decisions using the queue entries. Change `verification` to `{"status":"approved","reviewer_id":"reviewer-alias","reviewed_at":"YYYY-MM-DD"}` or use `rejected` with a `notes` field. Use a real review date. Apply decisions with `codeguard review DATA --decisions DECISIONS --output REVIEWED`.

Pass `--report REVIEW.md` when generating the queue for a family-grouped worksheet. It includes numbered code excerpts, contract context, expected classification, findings, CWE, severity, evidence and remediation. Copy only decisions actually made into the decision JSONL, keeping the ID and checksum from the queue. Inspect siblings together for spurious changes. Unreviewed rows remain pending.

The tool accepts explicit attributed decisions on unchanged pending rows. A corrected row returns to pending and gets a new content hash. Preserve the review log privately as appropriate. The tooling records human review claims and their provenance. It does not authenticate reviewers or substitute for a human decision.
