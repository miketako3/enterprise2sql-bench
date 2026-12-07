.PHONY: help install test audit redteam checksums reproduce reproduce-quick report figures leaderboard paper paper-anon paper-check docker-build docker-test clean

PYTHON ?= python3
ABS_PYTHON := $(if $(findstring /,$(PYTHON)),$(abspath $(PYTHON)),$(PYTHON))
SEED ?= 42
ERB_REVISION ?= 69916e31c68aa5963c00248fd7f0bc12d04fd235
WORK_DIR ?= artifacts
DOCKER_IMAGE ?= enterprise2sql-bench:0.0.1

help:
	@echo "Enterprise2SQL-Bench v4.2 Reproducibility & Verification Targets:"
	@echo "  make install          Install package and dev dependencies editable"
	@echo "  make test             Run full pytest suite"
	@echo "  make audit            Run integrity audit, zero-leak check, paper check, and SHA256SUMS"
	@echo "  make redteam          Run all 5 automated Red-Team attackers against built DWH/FTS"
	@echo "  make checksums        Verify SHA256SUMS for tracked data, reports, and assets"
	@echo "  make reproduce        Full deterministic rebuild (pinned HF 50,000-doc corpus + DWH + audits)"
	@echo "  make reproduce-quick  Fast offline deterministic rebuild (5,000-doc haystack + DWH + audits)"
	@echo "  make report           Re-score archived v4.2 predictions & emit Markdown + LaTeX tables"
	@echo "  make figures          Regenerate publication PDF/PNG figures from v4.2 evaluation JSONs"
	@echo "  make leaderboard      Build LEADERBOARD.md and GitHub Pages site/data/leaderboard.json"
	@echo "  make paper            Build camera-ready PDF (paper/main.tex)"
	@echo "  make paper-anon       Build double-blind anonymous PDF for TMLR/DMLR review"
	@echo "  make paper-check      Run static LaTeX syntax, citation, cross-ref, and anonymity checks"
	@echo "  make docker-build     Build Python 3.11 reproducible container image"
	@echo "  make docker-test      Run pytest and quick reproduction inside container"
	@echo "  make clean            Remove generated artifacts/ directory"

install:
	$(PYTHON) -m pip install -e ".[dev]"

test:
	$(PYTHON) -m pytest -v

checksums:
	$(PYTHON) scripts/verify_checksums.py

audit: checksums paper-check
	$(PYTHON) -m enterprise2sql.cli audit
	@leaks=$$(find . \( -path './.git' -o -path './.venv' -o -path './venv' -o -path './.cache' \) -prune -o \( -iname "*private*" -o -iname "*ground_truth*" -o -iname "*sample30_truth*" -o -name ".env" -o -name ".env.*" \) -print); \
	if [ -n "$$leaks" ]; then echo "ERROR: Forbidden private/secret files detected: $$leaks" >&2; exit 1; fi
	@echo "Zero-leakage filesystem check: PASS"

redteam:
	$(PYTHON) -m enterprise2sql.cli redteam --work-dir $(WORK_DIR) --seed $(SEED)

reproduce:
	$(PYTHON) scripts/reproduce.py --mode full --seed $(SEED) --revision $(ERB_REVISION) --work-dir $(WORK_DIR)

reproduce-quick:
	$(PYTHON) scripts/reproduce.py --mode quick --seed $(SEED) --work-dir $(WORK_DIR)

report:
	@if [ ! -f $(WORK_DIR)/redwood_dwh.duckdb ]; then \
		$(PYTHON) -m enterprise2sql.cli build --quick --seed $(SEED) --work-dir $(WORK_DIR); \
	fi
	$(PYTHON) scripts/evaluate_v4_suite.py

figures:
	$(PYTHON) paper/generate_figures.py

leaderboard:
	$(PYTHON) scripts/build_leaderboard.py

paper:
	$(MAKE) -C paper PYTHON="$(ABS_PYTHON)" paper

paper-anon:
	$(MAKE) -C paper PYTHON="$(ABS_PYTHON)" paper-anon

paper-check:
	$(MAKE) -C paper PYTHON="$(ABS_PYTHON)" check

docker-build:
	docker build -t $(DOCKER_IMAGE) .

docker-test: docker-build
	docker run --rm $(DOCKER_IMAGE)

clean:
	rm -rf $(WORK_DIR) build
