PYTHON ?= python3
PYTHONPATH_VAL := src

.PHONY: help hygiene lint test experiments receipts evidence audit verify clean

help:
	@echo "Targets:"
	@echo "  make audit        Run baseline vs. forensics diagnostic audit on seeded fixture"
	@echo "  make hygiene      Check em dashes, git trailers, workflow YAML, and badge links"
	@echo "  make lint         Run AST and line-length lint checks (<= 100 chars)"
	@echo "  make test         Run full unittest suite with AST line coverage"
	@echo "  make experiments  Run all 4 deterministic experiments into docs/experiments/"
	@echo "  make receipts     Re-collect metrics and verify README anchor phrases"
	@echo "  make evidence     Regenerate SVG banner, architecture, charts, HTML explorer, and GIF"
	@echo "  make verify       Run hygiene, lint, test, and receipts end to end offline"

audit:
	PYTHONPATH=$(PYTHONPATH_VAL) $(PYTHON) -m payment_recon_forensics.cli audit \
		--fixture data/fixtures/payment_batch_seed42.json \
		--policy config/recon_policy.json

hygiene:
	$(PYTHON) tools/check_repo_hygiene.py

lint:
	$(PYTHON) tools/check_lint.py

test:
	PYTHONPATH=$(PYTHONPATH_VAL) $(PYTHON) tools/run_tests.py

experiments:
	PYTHONPATH=$(PYTHONPATH_VAL) $(PYTHON) experiments/run_all.py

receipts:
	PYTHONPATH=$(PYTHONPATH_VAL) $(PYTHON) tools/collect_metrics.py --skip-tests
	$(PYTHON) tools/check_numbers.py

evidence:
	PYTHONPATH=$(PYTHONPATH_VAL) $(PYTHON) tools/render_evidence.py

verify: hygiene lint test receipts

clean:
	rm -rf reports coverage.json junit.xml
