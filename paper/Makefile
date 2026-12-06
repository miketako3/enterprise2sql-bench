.PHONY: paper paper-anon figures tables check clean

BUILD_DIR ?= build
PYTHON ?= python3

paper: figures tables
	@mkdir -p $(BUILD_DIR)
	@if command -v latexmk >/dev/null 2>&1; then \
		latexmk -pdf -interaction=nonstopmode -output-directory=$(BUILD_DIR) \
			-pdflatex='pdflatex -jobname=%A %O "\def\anonymizeflag{0}\input{%S}"' main.tex && \
		cp $(BUILD_DIR)/main.pdf $(BUILD_DIR)/enterprise2sql_bench.pdf; \
	elif command -v pdflatex >/dev/null 2>&1; then \
		pdflatex -jobname=main -interaction=nonstopmode -output-directory=$(BUILD_DIR) "\def\anonymizeflag{0}\input{main.tex}" && \
		BIBINPUTS=.: BSTINPUTS=.: bibtex $(BUILD_DIR)/main && \
		pdflatex -jobname=main -interaction=nonstopmode -output-directory=$(BUILD_DIR) "\def\anonymizeflag{0}\input{main.tex}" && \
		pdflatex -jobname=main -interaction=nonstopmode -output-directory=$(BUILD_DIR) "\def\anonymizeflag{0}\input{main.tex}" && \
		cp $(BUILD_DIR)/main.pdf $(BUILD_DIR)/enterprise2sql_bench.pdf; \
	else \
		echo "ERROR: Neither latexmk nor pdflatex is installed. Run 'make check' for static LaTeX validation." >&2; \
		exit 1; \
	fi

paper-anon: figures tables
	@mkdir -p $(BUILD_DIR)
	@if command -v latexmk >/dev/null 2>&1; then \
		latexmk -pdf -interaction=nonstopmode -output-directory=$(BUILD_DIR) \
			-pdflatex='pdflatex -jobname=%A %O "\def\anonymizeflag{1}\input{%S}"' main.tex && \
		cp $(BUILD_DIR)/main.pdf $(BUILD_DIR)/enterprise2sql_bench_anonymous.pdf; \
	elif command -v pdflatex >/dev/null 2>&1; then \
		pdflatex -jobname=main -interaction=nonstopmode -output-directory=$(BUILD_DIR) "\def\anonymizeflag{1}\input{main.tex}" && \
		BIBINPUTS=.: BSTINPUTS=.: bibtex $(BUILD_DIR)/main && \
		pdflatex -jobname=main -interaction=nonstopmode -output-directory=$(BUILD_DIR) "\def\anonymizeflag{1}\input{main.tex}" && \
		pdflatex -jobname=main -interaction=nonstopmode -output-directory=$(BUILD_DIR) "\def\anonymizeflag{1}\input{main.tex}" && \
		cp $(BUILD_DIR)/main.pdf $(BUILD_DIR)/enterprise2sql_bench_anonymous.pdf; \
	else \
		echo "ERROR: Neither latexmk nor pdflatex is installed. Run 'make check' for static LaTeX validation." >&2; \
		exit 1; \
	fi

figures:
	$(PYTHON) generate_figures.py

tables:
	@mkdir -p tables
	$(PYTHON) -m enterprise2sql.cli report ../data/eval_v2_1_4way.json \
		--format latex --label tab:v21_ablation --output tables/v21_4way.tex
	$(PYTHON) -m enterprise2sql.cli report ../data/eval_v3_1_adaptive_axiom2.json \
		--format latex --label tab:main_results --output tables/main_results.tex

check:
	$(PYTHON) check_latex.py

clean:
	rm -rf $(BUILD_DIR)
