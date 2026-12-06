.PHONY: help install test audit checksums reproduce reproduce-quick report paper paper-anon paper-check docker-build docker-test clean

PYTHON ?= python3
SEED ?= 42
ERB_REVISION ?= 69916e31c68aa5963c00248fd7f0bc12d04fd235
WORK_DIR ?= artifacts
DOCKER_IMAGE ?= enterprise2sql-bench:0.1.0

help:
	@echo "Enterprise2SQL-Bench Reproducibility & Verification Targets:"
	@echo "  make install          Install package and dev dependencies editable"
	@echo "  make test             Run full pytest suite"
	@echo "  make audit            Run integrity audit, zero-leak check, and SHA256SUMS verification"
	@echo "  make checksums        Verify SHA256SUMS for tracked data and assets"
	@echo "  make reproduce        Full deterministic rebuild (pinned HF 50,040-doc corpus + DWH + Audits 1-7 + figures)"
	@echo "  make reproduce-quick  Fast offline deterministic rebuild (15-table DWH + chaos docs + Audits 1-7 + figures)"
	@echo "  make report           Generate Markdown statistical report (95% Bootstrap CI + Exact McNemar)"
	@echo "  make paper            Build camera-ready PDF (paper/main.tex)"
	@echo "  make paper-anon       Build double-blind anonymous PDF for TMLR/DMLR review"
	@echo "  make paper-check      Run static LaTeX syntax, citation, and anonymity checks"
	@echo "  make docker-build     Build Python 3.11 reproducible container image"
	@echo "  make docker-test      Run pytest and quick reproduction inside container"
	@echo "  make clean            Remove generated artifacts/ directory"

install:
	$(PYTHON) -m pip install -e ".[dev]"

test:
	pytest -v

checksums:
	$(PYTHON) scripts/verify_checksums.py

audit: checksums
	e2s-bench audit
	@leaks=$$(find . -maxdepth 4 \( -iname "*private*" -o -iname "*ground_truth*" \)); \
	if [ -n "$$leaks" ]; then echo "ERROR: Forbidden private files detected: $$leaks" >&2; exit 1; fi
	@echo "Zero-leakage filesystem check: PASS"

reproduce:
	$(PYTHON) scripts/reproduce.py --mode full --seed $(SEED) --revision $(ERB_REVISION) --work-dir $(WORK_DIR)

reproduce-quick:
	$(PYTHON) scripts/reproduce.py --mode quick --seed $(SEED) --work-dir $(WORK_DIR)

report:
	e2s-bench report data/eval_v2_1_4way.json data/eval_v3_1_adaptive_axiom2.json --format markdown

ABS_PYTHON := $(if $(findstring /,$(PYTHON)),$(abspath $(PYTHON)),$(PYTHON))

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
	rm -rf $(WORK_DIR)
