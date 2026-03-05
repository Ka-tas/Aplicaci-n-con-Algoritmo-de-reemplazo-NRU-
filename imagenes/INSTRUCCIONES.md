# Carpeta `imagenes/` — Instrucciones para las capturas

Aquí debes guardar las **26 capturas de pantalla** del simulador NRU.

## Formato requerido
- **Formato:** PNG (`.png`)
- **Resolución:** mínimo 1280×720 px (captura directa de pantalla)
- **Nombre:** exactamente como aparece en la tabla (sin mayúsculas, con guiones bajos)

---

## Lista de capturas

| N.° | Nombre del archivo              | Qué capturar                                              |
|-----|---------------------------------|-----------------------------------------------------------|
| 01  | `01_vista_general.png`          | Pantalla completa al inicio, todas las secciones visibles |
| 02  | `02_ram_inicial.png`            | Barra RAM en reposo (~35%)                                |
| 03  | `03_ram_llenandose.png`         | Barra RAM al ~60% (4 marcos ocupados)                     |
| 04  | `04_ram_casi_llena.png`         | Barra RAM al 80-85% (7-8 marcos)                          |
| 05  | `05_marcos_vacios.png`          | Los 8 marcos mostrando "LIBRE"                            |
| 06  | `06_marcos_parciales.png`       | 4-5 marcos con distintos colores NRU                      |
| 07  | `07_marcos_llenos.png`          | Los 8 marcos completamente ocupados                       |
| 08  | `08_tabla_inicial.png`          | Tabla con todas las páginas P=0 (en disco)                |
| 09  | `09_tabla_con_datos.png`        | Tabla con páginas en distintas clases NRU                 |
| 10  | `10_tabla_sucia.png`            | Tabla con M=1 visible (icono 💾 en columna Sucio)         |
| 11  | `11_mmu_hit.png`                | Panel MMU mostrando HIT ✓                                 |
| 12  | `12_mmu_fallo.png`              | Panel MMU mostrando FALLO ✗                               |
| 13  | `13_tlb_llena.png`              | TLB con las 4 entradas válidas                            |
| 14  | `14_estadisticas_parciales.png` | Panel estadísticas con 10-15 accesos                      |
| 15  | `15_estadisticas_finales.png`   | Panel estadísticas con 40+ accesos                        |
| 16  | `16_primer_fallo.png`           | Log mostrando el primer FALLO de página                   |
| 17  | `17_marcos_llenandose.png`      | 4-5 marcos y log de fallos consecutivos                   |
| 18  | `18_antes_reemplazo.png`        | 8 marcos llenos antes del reemplazo NRU                   |
| 19  | `19_reemplazo_nru.png`          | Log mostrando el reemplazo NRU con clase de víctima       |
| 20  | `20_hit.png`                    | Log y estadísticas mostrando un PAGE HIT                  |
| 21  | `21_antes_clock.png`            | Marcos azules/rojos (R=1) antes del clock reset           |
| 22  | `22_despues_clock.png`          | Después del clock reset (bits R=0, clases bajan)          |
| 23  | `23_pagina_sucia.png`           | Tabla con M=1 y página en clase 1 o 3                     |
| 24  | `24_escritura_disco.png`        | Log con "[SUCIO→DISCO]" visible                           |
| 25  | `25_ram_llena_completa.png`     | Estado final: 8 marcos + RAM al 85%                       |
| 26  | `26_estadisticas_50acc.png`     | Estadísticas con 50+ accesos y hit rate final             |

---

## Cómo tomar las capturas en Ubuntu (VirtualBox)

```bash
# Captura de pantalla completa (se guarda en ~/Imágenes)
PrtScn

# Captura de ventana específica
Alt + PrtScn

# Captura con área de selección
Shift + PrtScn

# Desde la terminal con scrot (instalar si no está)
sudo apt install scrot
scrot -d 3 01_vista_general.png   # espera 3s antes de capturar
```

Luego mueve cada imagen a esta carpeta con el nombre correcto:
```bash
mv ~/Imágenes/captura.png ~/nru_informe_latex/imagenes/01_vista_general.png
```

---

## Cómo insertar las capturas en el LaTeX

Una vez que tengas la imagen guardada aquí, **en el archivo `informe_nru.tex`**
reemplaza el bloque `\captura{...}{...}{...}` por:

```latex
\begin{figure}[H]
  \centering
  \includegraphics[width=0.92\textwidth]{imagenes/01_vista_general}
  \caption{Vista general de la aplicación al inicio de la simulación}
  \label{fig:01_vista_general}
\end{figure}
```

> **Nota:** No incluyas la extensión `.png` en `\includegraphics` —
> LaTeX la detecta automáticamente.
