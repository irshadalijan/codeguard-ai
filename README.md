# CodeGuard AI

CodeGuard AI is building **CodeGuard-Gemma**, a Gemma model for context-aware defensive review of TypeScript, Node.js, and NestJS code. The research hypothesis is that targeted SFT can improve grounded findings and reduce false positives by teaching the model to use surrounding controls and abstain when evidence is missing. **CodeGuard-Gemma has not been trained.**

Phase 1.1 adds a code-grounded synthetic pilot, strict evidence-span scoring, artifact integrity checks, and a local human-review worksheet. Revised Phase 2A adds frozen split manifests, evidence-based complete-family qualification, selective review and resumable mock inference. The project owner approved the scoped Phase 2A sign-off for v0.2.11. The freeze covers 96 human-approved records across 32 families, with 72 train and 24 development records. The other 66 remain pending and outside the verified local export. Phase 2B is underway locally, starting with access-control and sensitive-data review. The Halo smoke test awaits organizer access and quota. CodeGuard-Bench will compare the tuned model against an original Gemma model with a strong development-selected prompt. The intended training path remains Halo BF16 attention-only LoRA on `google/gemma-4-26B-A4B-it` with a frozen base, router, and experts. [Phase 2A scoped sign-off](reports/phase-2a-signoff.md) · [Phase 2B expansion plan](docs/planning/phase-2-expansion-plan.md) · [Official competition terms](https://whitecircle.com/halo/competition/terms)

## Run locally

The Phase 2B pilot v0.2.18 export contains 162 human-approved records across 54 complete families. The frozen v0.2.11 export remains the input to the planned five-step smoke test. [Phase 2B sign-off](reports/phase-2b-signoff.md)

```bash
uv sync --locked
make lint test validate benchmark-dry-run
```

The benchmark dry run exercises evaluator behavior using mock inputs. The public pilot is for development and review, with a separate private holdout planned for final evaluation.

- [Local commands](docs/local-development.md)
- [Dataset contract](docs/dataset-specification.md) and [review guidance](docs/labeling-guidelines.md)
- [Fixture standards](docs/fixture-engineering-guidelines.md), [v0.1 quality audit](reports/pilot-quality-audit.md) and [v0.2 report](reports/pilot-v0.2-report.md)
- [Benchmark methodology](docs/benchmark-methodology.md), [private benchmark design](docs/blind-benchmark-design.md) and [reproducibility](docs/reproducibility.md)
- [Phase 1.1 review and commands](reports/phase-1.1-review.md)
- [Roadmap](docs/planning/implementation-roadmap.md) and [decision log](docs/planning/decision-log.md)

Original project code and project-owned synthetic fixtures use Apache 2.0. See [LICENSE](LICENSE).
