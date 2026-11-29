# Private CodeGuard-Bench handoff rehearsal

On 2026-11-29, three dummy records exercised the local benchmark handoff. The rehearsal used an isolated input packet, a reviewer copy with the expected answers, and a separate checksum receipt. The dummy records are outside the training, development, and final benchmark rosters. [Private benchmark protocol](../docs/blind-benchmark-design.md)

| Check | Result |
| --- | --- |
| Pilot overlap | The three clean dummy records passed `codeguard check-holdout` against eight published pilot snapshots and both v0.2.18 export splits at threshold `0.82`. Five separate controls were rejected for reused record ID, family ID, source-project ID, exact content under fresh IDs, and a cloned snippet within a different multi-file record. |
| Checksum freeze | The normalized reviewer JSONL, ordered ID roster, freeze manifest, and custodian receipt were set to owner-read-only. The freeze manifest records the gold and roster digests, plus the prompt and input packet digests. The custodian receipt validated the freeze. A schema-valid edited copy of the gold file failed its checksum check. |
| Input-only handoff | The mock process started in a separate packet directory containing only `requests.jsonl` and `release.json`. It verified the request digest and ordered IDs before generation. All three requests had the expected system and user turns. The user payload exposed only language, framework, application context, and code excerpts with file coordinates. The gold labels, category, project and family IDs, and review metadata stayed with the reviewer. |
| Reviewer scoring | The reviewer verified the returned prediction hash and joined all three outputs to the retained labels by opaque ID. There were zero missing or unknown IDs. The evaluator recognized all three fixed mock responses as invalid, as expected. |

The packet separation and file permissions were checked under one local account. The real benchmark still requires separate access for authors, adjudicators, and the inference operator, along with independent human label review and authorization to release the input-only packet. The rehearsal exercised mock inference and the evaluator, with no final benchmark examples or model measurements.

The local evidence is in the ignored `benchmarks/private/handoff-rehearsal-2026-11-29` directory. `verification.json` records the outcomes, `overlap-checks/clean.json` records all comparison digests, and `custodian/freeze-receipt.json` records the frozen reviewer hashes. The v0.2.11 snapshot, paired split, and Halo smoke-test archive retained their recorded checksums.
