#!/bin/bash
# ══════════════════════════════════════════════════════════════
#  compile.sh — Compilar el informe NRU a PDF
#  Ejecutar: chmod +x compile.sh && ./compile.sh
# ══════════════════════════════════════════════════════════════
set -e

FILE="informe_nru"

# Verificar que pdflatex esté instalado
if ! command -v pdflatex &>/dev/null; then
    echo "[ERROR] pdflatex no encontrado."
    echo "Instalar con: sudo apt-get install texlive-full"
    echo "  o mínimo:   sudo apt-get install texlive-latex-extra texlive-lang-spanish"
    exit 1
fi

echo "╔══════════════════════════════════════════════╗"
echo "║   Compilando informe NRU → PDF               ║"
echo "╚══════════════════════════════════════════════╝"
echo ""

# Primera pasada (genera .aux y .toc)
echo "[1/2] Primera compilación (índice y referencias)..."
pdflatex -interaction=nonstopmode "${FILE}.tex" > /dev/null

# Segunda pasada (aplica índice y referencias correctamente)
echo "[2/2] Segunda compilación (aplicando índice)..."
pdflatex -interaction=nonstopmode "${FILE}.tex" > /dev/null

# Limpiar archivos auxiliares
echo ""
echo "[3/3] Limpiando archivos temporales..."
rm -f "${FILE}.aux" "${FILE}.log" "${FILE}.toc" \
      "${FILE}.out" "${FILE}.lot" "${FILE}.lof"

echo ""
echo "══════════════════════════════════════════════"
echo "  ✓ PDF generado: ${FILE}.pdf"
echo ""
if [ -f "${FILE}.pdf" ]; then
    SIZE=$(du -h "${FILE}.pdf" | cut -f1)
    echo "  Tamaño: ${SIZE}"
fi
echo ""
echo "  Abrir con:  xdg-open ${FILE}.pdf"
echo "══════════════════════════════════════════════"
