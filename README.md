# Highlights B5 · Baseball5

Panel local para armar los highlights de partidos de **Baseball5**. Es una copia
del panel de highlights de softball (que sigue aparte, sin cambios) con un
lector propio del marcador de Baseball5.

## Instalar (una sola vez)

En PowerShell:

```
git clone https://github.com/kfam2009/highlightB5 "$env:USERPROFILE\Videos\HighlightsB5"
```

Después, doble clic en `HighlightsB5\iniciar_panel.bat`. La primera vez prepara
Python (un par de minutos) y abre el panel en **http://127.0.0.1:8792**
(el de softball sigue en el 8790: se pueden usar los dos a la vez).

Los videos van en `Videos\Highlight B5 Videos` (se cambia en Configuración).

## Uso

1. Poné el video del partido en la carpeta, marcalo en **Juegos grabados** y
   **Analizar seleccionados** (perfil `wbsc_b5`).
2. El análisis lee el marcador y arma una jugada por cada cambio: carreras,
   outs, dobles plays y 3er out, agrupadas por **set** y media entrada.
   También deja la **Previa** (himnos y presentación) y el final de cada set y
   del partido con los festejos.
3. Aprobá, corregí con **🔎 Ver alrededor** si hace falta y **Exportar clips**
   o **Línea para Premiere**, igual que en softball.

## Cómo lee el marcador (gráfico WBSC)

- carreras: número negro sobre recuadro dorado (1 o 2 cifras)
- punto al lado de cada equipo: dorado = ganó un set
- OUTS: dos círculos, dorado = out hecho
- ▲ / ▼ y el número de la entrada

Cuando las carreras vuelven a 0-0 empieza otro set. El código está en
`highlight/b5/` (`board.py` lee el marcador, `events.py` arma las jugadas,
`analyze_b5.py` los clips).

Para actualizar: `actualizar.bat` (hace `git pull`).
