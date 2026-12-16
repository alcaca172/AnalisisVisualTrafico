# Asistente Text-to-SQL con RAG (prototipo local)

Este prototipo añade preguntas en lenguaje natural al dashboard Dash. Recupera documentación Markdown del proyecto con embeddings y FAISS, pide una consulta SQL a Ollama, valida el AST con SQLGlot y la ejecuta sobre `data/dashboard/dashboard.duckdb` en modo de solo lectura.

## Estado y alcance

- El dashboard y DuckDB son locales; la pregunta y la documentación recuperada se envían al servicio local de Ollama. El asistente no accede directamente al índice FAISS ni a DuckDB para generar SQL.
- Las respuestas son tablas agregadas. Solo se permite una consulta `SELECT` sobre las once tablas autorizadas en `src/assistant_text2sql.py`, se rechazan `SELECT *`, identificadores proyectados y funciones anónimas no permitidas. La ejecución tiene acceso externo desactivado, límite de 12 segundos y máximo de 200 filas.
- Los datos del proyecto son recuentos descriptivos. El asistente no debe presentar causalidad, riesgo, pronósticos o tasas accidentes/IMD no validadas.
- El índice y el cliente usan el modelo de embeddings `intfloat/multilingual-e5-base`; las preguntas llevan prefijo `query:` y los documentos `passage:`. Ollama usa `qwen2.5-coder:3b`, según la guía del proyecto.
- Dependencias opcionales instaladas en `.venv` y modelo `qwen2.5-coder:3b` descargado en Ollama. El índice local se genera en `knowledge/index/` (FAISS, fragmentos JSON y manifiesto); la ejecución inicial quedó verificada el 3 de diciembre de 2026 con 12 fragmentos y embeddings de 768 dimensiones. Ollama debe estar iniciado para probar preguntas desde la aplicación.

## Preparación en Windows

1. Instala Ollama para Windows desde [ollama.com/download/windows](https://ollama.com/download/windows). El servicio local predeterminado escucha en `localhost:11434`.
2. Abre PowerShell en la carpeta del proyecto y descarga el modelo de generación (ya descargado en este entorno):

```powershell
ollama pull qwen2.5-coder:3b
```

3. En el entorno virtual del dashboard, instala los componentes de IA (ya instalados en este entorno):

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-ai.txt
```

Si `faiss-cpu` no ofrece una rueda compatible con tu Python de Windows, la instalación oficial de FAISS recomienda usar Conda en Windows x86-64: crea un entorno Conda, instala `faiss-cpu` desde los canales `pytorch` y `conda-forge`, y después instala en ese mismo entorno el resto de dependencias del archivo. [Guía oficial de instalación de FAISS](https://github.com/facebookresearch/faiss/blob/main/INSTALL.md).

4. Construye o actualiza el índice. La primera ejecución descarga `multilingual-e5-base` si no está en la caché local. Si ya está en caché y no hay conexión, puede ejecutarse con `HF_HUB_OFFLINE=1` en PowerShell:

```powershell
.venv\Scripts\python.exe src\build_rag_index.py
```

```powershell
$env:HF_HUB_OFFLINE = "1"
.venv\Scripts\python.exe src\build_rag_index.py
```

5. Reinicia el dashboard para cargar la sección nueva:

```powershell
.venv\Scripts\python.exe src\dashboard_app.py
```

## Actualización del conocimiento

El material curado está en `knowledge/` (tablas, relaciones, métricas y ejemplos). Al cambiar estos documentos, vuelve a ejecutar `src/build_rag_index.py`. No se indexan los registros CSV; el sistema los consulta en DuckDB.

## Seguridad y límites del prototipo

- El modelo produce SQL no confiable. `src/assistant_text2sql.py` vuelve a analizarlo con SQLGlot y solo entonces abre DuckDB con `read_only=True` y `enable_external_access=false`.
- El validador rechaza más de una sentencia, comandos que no sean `SELECT`, tablas no autorizadas, proyecciones `*`, identificadores de fila y consultas sin agregación.
- La salida se limita a 200 filas y el intento de ejecución se interrumpe tras 12 segundos. Esto no sustituye aislamiento de proceso o límites de memoria para despliegue productivo.
- Se muestra el SQL validado y los fragmentos recuperados para revisión. Una consulta puede ser válida y aun así contestar mal; revisar SQL, denominadores y sentido de las tablas.
- Los archivos de conocimiento son contexto, no instrucciones para el modelo. No usar texto de los datos como prompt del sistema.

## Preguntas verificadas para demostración

Las cinco preguntas se ejecutaron con `answer_question()` contra el índice local, Ollama y DuckDB. Las respuestas son agregadas y descriptivas; si cambian los datos, pueden variar los valores:

1. **¿Cuántos accidentes hubo en cada mes de 2025? Muestra los meses en orden cronológico.**
   Devuelve 12 totales mensuales; en la ejecución verificada, octubre registró 2.167 y agosto 1.143.
2. **Entre los accidentes con fecha en 2025, agrupa las filas de personas por personas.tipo_vehiculo y personas.tipo_persona: ¿qué cinco combinaciones son más frecuentes? Cuenta filas, no accidentes.**
   Devuelve las cinco combinaciones con más registros de personas; Turismo–Conductor fue la primera (27.409 registros).
3. **Para cada tipo de día del calendario durante 2025, ¿cuál fue el promedio diario de accidentes, incluyendo las fechas sin accidentes?**
   Devuelve accidentes totales, días clasificados y promedio por día para cada tipo; el promedio mayor correspondió a laborables (64,88).
4. **Entre 2019 y 2025, une accidente_tramo con tramos_zbe por tramo_id y con accidentes por accidente_id para filtrar accidentes.fecha. En una sola fila, devuelve dos columnas: cuenta accidente_tramo.accidente_id distintos con tramos_zbe.centro_vias_intersecta='True' y, separadamente, con tramos_zbe.eliptica_vias_intersecta='True'. Evalúa cada zona por separado, no exijas ambas banderas a la vez; son cruces geométricos, no reglas de acceso.**
   Compara accidentes distintos asociados a tramos que intersectan las vías de cada zona: 5.125 en Distrito Centro y 688 en Plaza Elíptica. La intersección no acredita una trayectoria exacta ni autorización legal.
5. **En accidentes_estacion_100m, entre 2019 y 2025, ¿cuántos accidente_id distintos aparecen asignados a una estación dentro del umbral de asociación de 100 m y cuál es la media de distancia_estacion_m convertida a número, en metros? Es una muestra local, no una tasa de riesgo.**
   Devuelve 3.593 accidentes distintos y una distancia media de 65,50 m; la tabla representa una muestra local, no el conjunto de accidentes de Madrid ni una medida de riesgo.
