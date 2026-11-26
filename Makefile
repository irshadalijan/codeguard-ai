UV ?= uv
PILOT := datasets/fixtures/pilot-v0.1.jsonl

.PHONY: sync test lint validate benchmark-dry-run

sync:
	$(UV) sync --locked

test:
	$(UV) run --locked pytest

lint:
	$(UV) run --locked ruff check .
	$(UV) run --locked ruff format --check .

validate:
	$(UV) run --locked codeguard validate $(PILOT) --report datasets/processed/pilot-audit.json --rejects datasets/processed/rejections.jsonl

benchmark-dry-run:
	$(UV) run --locked codeguard evaluate $(PILOT) --dry-run
