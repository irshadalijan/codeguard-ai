# CodeGuard AI

CodeGuard AI is building **CodeGuard-Gemma**, a Gemma model for context-aware defensive review of TypeScript, Node.js, and NestJS code. The research hypothesis is that targeted SFT can improve grounded findings and reduce false positives by teaching the model to use surrounding controls and abstain when evidence is missing. **CodeGuard-Gemma has not been trained.**

Phase 1 provides a Python 3.12 dataset and evaluation toolkit, an unreviewed synthetic pilot, and **CodeGuard-Bench v0.1**. The intended training path remains Halo BF16 attention-only LoRA on `google/gemma-4-26B-A4B-it` with a frozen base, router, and experts. Competition training depends on the organizer’s requirements and a separate phase authorization. [Official competition terms](https://whitecircle.com/halo/competition/terms)

## Run locally

```bash
uv sync --locked
make lint test validate benchmark-dry-run
```

The benchmark dry run exercises evaluator behavior using mock inputs. The public pilot is for development and review, with a separate private holdout planned for final evaluation.

- [Local commands](docs/local-development.md)
- [Dataset contract](docs/dataset-specification.md) and [review guidance](docs/labeling-guidelines.md)
- [Benchmark methodology](docs/benchmark-methodology.md) and [reproducibility](docs/reproducibility.md)
- [Implementation report](reports/phase-1-implementation.md) and [pilot data audit](reports/pilot-dataset-report.md)
- [Roadmap](docs/planning/implementation-roadmap.md) and [decision log](docs/planning/decision-log.md)

Original project code and project-owned synthetic fixtures use Apache 2.0. See [LICENSE](LICENSE).
