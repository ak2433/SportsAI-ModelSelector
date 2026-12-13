#!/usr/bin/env bash
# Compile a paper directory to PDF.
# Usage: compile_latex.sh <latex_dir> <tex_filename> <output_pdf>
set -u

if [[ $# -ne 3 ]]; then
  echo "Usage: compile_latex.sh <latex_dir> <tex_filename> <output_pdf>" >&2
  exit 2
fi

LATEX_DIR="$1"
TEX_FILE="$2"
OUT_PDF="$3"

if ! command -v pdflatex >/dev/null 2>&1; then
  echo "pdflatex is not installed, so the PDF cannot be compiled." >&2
  exit 127
fi

if [[ ! -f "$LATEX_DIR/$TEX_FILE" ]]; then
  echo "No TeX file at $LATEX_DIR/$TEX_FILE" >&2
  exit 1
fi

cd "$LATEX_DIR"
JOB="${TEX_FILE%.tex}"

run_pdflatex() {
  pdflatex -interaction=nonstopmode -halt-on-error "$TEX_FILE"
}

run_pdflatex || true

if [[ -f "$JOB.aux" ]] && grep -q '\\citation' "$JOB.aux" && command -v bibtex >/dev/null 2>&1; then
  bibtex "$JOB" || true
  run_pdflatex || true
fi

run_pdflatex || true

if [[ ! -f "$JOB.pdf" ]]; then
  echo "Compilation failed. See $LATEX_DIR/$JOB.log" >&2
  exit 1
fi

mkdir -p "$(dirname "$OUT_PDF")"
cp "$JOB.pdf" "$OUT_PDF"
echo "Wrote $OUT_PDF"
