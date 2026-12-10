# Proyecto de análisis exploratorio visual con copiloto IA

Kit docente reutilizable para un máster de Ciencia de Datos. El alumno introduce su CSV en `data/` (o lo adjunta al chat), rellena archivos de `context/` y conversa con una IA que consulta `AGENTS.md`.

## Inicio rápido
1. Completar los campos `[PENDIENTE]` de `context/` con información **real** del trabajo.
2. Colocar CSV en `data/` (no publicar datos sensibles) o adjuntarlo directamente en el chat.
3. Pedir: «Lee `AGENTS.md` y los archivos de contexto. Resume objetivo, estructura de datos y riesgos antes de explorar».
4. Pedir un perfilado inicial, validar las cifras y realizar un primer gráfico con Plotly.
5. Tras cada análisis, el copiloto sugerirá hasta tres exploraciones, **sin ejecutarlas**; el alumno elige.
6. Guardar notebooks, gráficos y hallazgos verificables; entregar resultados y registro de interacción si la asignatura lo solicita.

## Compatibilidad
- **Codex / otros agentes compatibles con `AGENTS.md`:** iniciar desde la raíz del repositorio.
- **Claude Code:** utilizar `CLAUDE.md` como punto de entrada.
- **GitHub Copilot:** usar `.github/copilot-instructions.md`.
- **Chat convencional con CSV:** adjuntar el dataset y pegar `AGENTS.md` más el contenido relevante de `context/`/`protocols/`. Subir un ZIP no garantiza que la IA lea automáticamente todos los archivos.

## Estructura
- `context/`: negocio/dominio, objetivos, fuentes y diccionario.
- `protocols/`: calidad, EDA, diseño visual, validación y modos IA.
- `findings/`: registro acumulativo de hipótesis, hallazgos y decisiones.
- `templates/`: plantillas de ficha y de informe final.
- `data/`, `notebooks/`, `src/`, `reports/`: artefactos del estudiante.
- `knowledge/` y `README_RAG.md`: prototipo local de preguntas Text-to-SQL con RAG, instalación y límites de seguridad.

## Importante
Este kit no contiene datos ni resultados. Las plantillas `[PENDIENTE]` **no son evidencia**. Revisar privacidad, licencias y condiciones de la herramienta elegida antes de subir datasets.
