# CodeGuard AI

CodeGuard AI is building **CodeGuard-Gemma**, a Gemma model for context-aware defensive review of TypeScript, Node.js, and NestJS code. The research hypothesis is that targeted SFT can improve grounded findings and reduce false positives by teaching the model to use surrounding controls and abstain when evidence is missing. **CodeGuard-Gemma has not been trained.**

Phase 1.1 adds a code-grounded synthetic pilot, strict evidence-span scoring, artifact integrity checks, and a local human-review worksheet. Pilot v0.2.1 has 21 approved and 141 pending records. CodeGuard-Bench will compare the tuned model against an original Gemma model with a strong development-selected prompt. The intended training path remains Halo BF16 attention-only LoRA on `google/gemma-4-26B-A4B-it` with a frozen base, router, and experts. [Latest pilot review](reports/pilot-v0.2-human-review.md) · [Official competition terms](https://whitecircle.com/halo/competition/terms)

## Run locally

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
