# ══════════════════════════════════════════════════════════════
#  Makefile — Simulador NRU: Informe LaTeX
# ══════════════════════════════════════════════════════════════
FILE = informe_nru

.PHONY: all pdf clean distclean open help

# Objetivo por defecto
all: pdf

# Compilar PDF (doble pasada para índice correcto)
pdf:
	@echo "Compilando $(FILE).tex → $(FILE).pdf ..."
	@pdflatex -interaction=nonstopmode $(FILE).tex > /dev/null
	@pdflatex -interaction=nonstopmode $(FILE).tex > /dev/null
	@echo "✓ PDF generado: $(FILE).pdf"

# Abrir el PDF generado
open: pdf
	xdg-open $(FILE).pdf

# Limpiar archivos auxiliares (mantiene el PDF)
clean:
	rm -f $(FILE).aux $(FILE).log $(FILE).toc \
	      $(FILE).out $(FILE).lot $(FILE).lof \
	      $(FILE).fls $(FILE).fdb_latexmk

# Limpiar TODO incluyendo el PDF
distclean: clean
	rm -f $(FILE).pdf

# Ayuda
help:
	@echo "Uso:"
	@echo "  make         → compila el PDF"
	@echo "  make open    → compila y abre el PDF"
	@echo "  make clean   → elimina archivos auxiliares"
	@echo "  make distclean → elimina todo (incluye PDF)"
