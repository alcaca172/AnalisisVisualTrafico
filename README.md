# Observatorio de Accidentalidad Vial en Madrid (2010–2026)

Dashboard exploratorio desarrollado con **Dash** y **DuckDB** para consultar y visualizar registros de accidentes de tráfico de Madrid. Incluye un asistente conversacional local con **RAG + Text-to-SQL**, que responde preguntas agregadas en lenguaje natural sobre la base de datos.

## Vistas del dashboard

### Ayuntamiento

- Filtros reactivos para el periodo **2019–2026** y las categorías disponibles.
- Indicadores KPI y evolución anual fija **2010–2025**, independiente de los filtros. La gráfica anota el cambio de criterio policial/esquema en 2019 y el descenso de 2020 asociado al contexto de la pandemia de COVID-19; las anotaciones contextualizan la serie y no estiman efectos causales.
- Mapa vial basado en OpenStreetMap (OSM), con segmentos coloreados por recuento y clases calculadas mediante **k-means 1D ponderado**. La capa opcional de estaciones de aforo muestra **59 estaciones** y círculos de análisis de **100 m**.
- Matriz horaria normalizada como accidentes registrados por pasos detectados en estaciones. En el periodo analizado, el pico observado es **sábado a las 05:00**. Es una medida descriptiva local a las estaciones, no una probabilidad individual ni una tasa representativa de toda la ciudad.
- Sección **«Pregunta al dashboard»**: cinco chips de preguntas verificadas, entrada compacta, resumen automático de resultados y detalles técnicos plegados.

### Ciudadanía · rutas

Comparación histórica exploratoria entre la ruta más rápida y rutas alternativas según tipo de día, franja horaria y, opcionalmente, clima. Las rutas no son recomendaciones de seguridad ni navegación en tiempo real: comparan registros históricos y no modelan las condiciones actuales del tráfico.

## Estructura del proyecto

- `src/`: aplicación Dash, preparación de datos y componentes del asistente.
- `assets/dashboard/`: estilos y recursos de interfaz.
- `context/`: dominio, fuentes, diccionario y preguntas del proyecto.
- `findings/`: registro acumulativo de hallazgos, hipótesis y decisiones.
- `knowledge/`: documentación y ejemplos que alimentan el índice RAG.
- `protocols/`: protocolos de análisis, calidad, visualización y validación.
- `data/dashboard/`: base DuckDB y tablas procesadas requeridas por la aplicación.

## Preparar los datos procesados

Por el límite de tamaño de GitHub (**100 MB**), los archivos procesados `dashboard.duckdb`, `accidentes.csv`, `personas.csv` y `tramos_zbe.csv` no se distribuyen en el repositorio. Descárgalos desde [Google Drive](https://drive.google.com/drive/folders/1KHN6dsZDqiUx55wcIGQ9G4snmD6t8MRM?usp=sharing) y colócalos dentro de `data/dashboard/` antes de arrancar la aplicación.

## Instalación y ejecución en Windows

Desde PowerShell, en la carpeta raíz del proyecto:

1. Crea el entorno virtual:

   ```powershell
   python -m venv .venv
   ```

2. Instala las dependencias del dashboard:

   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements-dashboard.txt
   ```

3. Para habilitar el asistente RAG, instala sus dependencias opcionales:

   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements-ai.txt
   ```

4. [Instala Ollama para Windows](https://ollama.com/download/windows) e inicia el servicio. Después, descarga el modelo de generación y construye el índice local:

   ```powershell
   ollama pull qwen2.5-coder:3b
   .venv\Scripts\python.exe src\build_rag_index.py
   ```

   El índice utiliza `intfloat/multilingual-e5-base`; su primera construcción descarga el modelo de embeddings si no está en la caché.

5. Con los datos procesados preparados en `data/dashboard/` y Ollama iniciado, arranca el dashboard:

   ```powershell
   .venv\Scripts\python.exe src\dashboard_app.py
   ```

## Alcance e interpretación

Los recuentos describen accidentes registrados y no equivalen por sí solos a riesgo. La matriz accidente/pasos se limita a las zonas próximas a estaciones con datos; los pasos detectados no son vehículos únicos. La ruta más rápida no debe interpretarse como la más segura. Para más detalle sobre el asistente, preguntas y límites, consulta [README_RAG.md](./README_RAG.md).
