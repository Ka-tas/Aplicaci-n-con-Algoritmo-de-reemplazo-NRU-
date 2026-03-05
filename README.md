# Informe LaTeX — Simulador NRU (Administración de Memoria)

Informe académico sobre el algoritmo **NRU (Not Recently Used)** de reemplazo
de páginas, con capturas de la aplicación de simulación ejecutada en Ubuntu
sobre VirtualBox con 4 GB de RAM.

---

## Estructura del repositorio

```
nru_informe_latex/
├── informe_nru.tex          ← Documento principal (LaTeX)
├── imagenes/
│   ├── INSTRUCCIONES.md     ← Lista de las 26 capturas requeridas
│   ├── .gitkeep
│   └── [01_vista_general.png, 02_ram_inicial.png, ...]  ← TUS CAPTURAS
├── compile.sh               ← Script de compilación (Linux/Ubuntu)
├── Makefile                 ← Alternativa con make
├── .gitignore
└── README.md
```

---

## Cómo compilar el informe

### Requisitos

```bash
# Ubuntu / Debian
sudo apt-get install texlive-full texlive-lang-spanish

# O instalación mínima (más rápida)
sudo apt-get install texlive-latex-extra texlive-lang-spanish \
                     texlive-fonts-recommended
```

### Compilar

```bash
# Opción 1 — script (recomendado)
chmod +x compile.sh
./compile.sh

# Opción 2 — make
make

# Opción 3 — manual (ejecutar 2 veces para el índice)
pdflatex informe_nru.tex
pdflatex informe_nru.tex
```

### Limpiar archivos temporales

```bash
make clean
# o: rm -f *.aux *.log *.toc *.out
```

---

## Cómo agregar las capturas

1. Toma las capturas del simulador NRU en Ubuntu (ver `imagenes/INSTRUCCIONES.md`)
2. Guarda cada imagen como PNG en la carpeta `imagenes/` con el nombre exacto
3. Recompila el informe con `./compile.sh` o `make`

El informe muestra **recuadros azules de placeholder** donde va cada captura.
Al agregar la imagen con el nombre correcto, el recuadro se reemplaza
automáticamente por la captura.

### Reemplazar un placeholder en el .tex

Cada placeholder tiene esta forma en el `.tex`:
```latex
\captura{01_vista_general}
  {descripción de qué capturar}
  {pie de figura}
```

Una vez que tengas la imagen, cámbialo por:
```latex
\begin{figure}[H]
  \centering
  \includegraphics[width=0.92\textwidth]{imagenes/01_vista_general}
  \caption{Vista general de la aplicación al inicio}
  \label{fig:01_vista_general}
\end{figure}
```

---

## Contenido del informe

| Sección | Contenido |
|---------|-----------|
| Resumen | Descripción general de la aplicación |
| 1. Introducción | Objetivos y entorno de ejecución |
| 2. Marco Teórico | Memoria virtual, tabla de paginación (bits P,A,M,R,C), MMU, TLB, NRU |
| 3. Descripción App | Arquitectura, asignación real de RAM, `/proc/meminfo` |
| 4. Interfaz Gráfica | RAM real, marcos, tabla de paginación, MMU, estadísticas |
| 5. Demostración NRU | 5 escenarios: fallos, reemplazo, hit, clock reset, página sucia |
| 6. Análisis | Hit rate, clases NRU, impacto del clock |
| 7. Conclusiones | 6 conclusiones académicas |
| Apéndice A | Guía completa de las 26 capturas |
| Apéndice B | Instrucciones de compilación |

---

## Repositorio del simulador

El código fuente de la aplicación está en:
**[nru-simulator](https://github.com/[USUARIO]/nru-simulator)**

---

## Tecnologías

![LaTeX](https://img.shields.io/badge/LaTeX-008080?style=flat&logo=latex&logoColor=white)
![Python](https://img.shields.io/badge/Python-3776AB?style=flat&logo=python&logoColor=white)
![Ubuntu](https://img.shields.io/badge/Ubuntu-E95420?style=flat&logo=ubuntu&logoColor=white)
![VirtualBox](https://img.shields.io/badge/VirtualBox-183A61?style=flat&logo=virtualbox&logoColor=white)
