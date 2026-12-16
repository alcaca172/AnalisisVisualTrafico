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

Los cinco chips del dashboard corresponden a estas preguntas naturales. Las respuestas son agregadas y descriptivas; pueden variar si cambian los datos:

1. **¿Cuántos accidentes registrados hubo por año desde 2019?**  
   Desglose anual 2019–2026: suma de 151.716 expedientes, con máximo en 2019 (21.934).
2. **¿Cuál es el reparto de personas implicadas por tipo de vehículo y lesividad desde 2019?**  
   Cruce entre las tablas `accidentes` y `personas`; cuenta registros de personas, no accidentes.
3. **¿Cuáles son los 10 distritos con más accidentes registrados desde 2019?**  
   Ranking espacial por distrito, contando accidentes registrados.
4. **¿Cómo se reparten los accidentes según el estado meteorológico y si el día es laborable o festivo?**  
   Cruce entre `accidentes` y `calendario`; la clasificación depende de las fechas disponibles en el calendario.
5. **¿Cuáles son los tipos de accidente más frecuentes desde 2019?**  
   Distribución de accidentes registrados por `tipo_accidente`.

Las cifras representan registros del conjunto de datos y no tasas de riesgo ni relaciones causales.
