# Datos preparados para el dashboard

Los datos de entrada del dashboard son `data/accidentes_combinados_calendario.csv`, `data/paneles_informacion_combinados.csv` y el calendario completo. Para que Dash no cargue columnas repetidas por persona/fase, se prepararon tablas compactas y normalizadas en esta carpeta. Las fuentes originales y los derivados existentes se conservaron sin cambios.

## Tablas

| Archivo | Granularidad | Filas | Uso |
|---|---|---:|---|
| `accidentes.csv` | Una fila por expediente-año agrupado | 238.533 | Mapa agregado, series temporales y filtros propios del accidente. 15 columnas. |
| `personas.csv` | Una fila por registro de persona/rol del archivo fuente | 608.637 | Distribuciones de vehículo, rol, edad, sexo, lesividad y resultados registrados. 11 columnas. |
| `paneles.csv` | Una fila por ubicación | 83 | Tabla disponible para consultas; no se dibuja en el mapa actual. |
| `fases_paneles.csv` | Una fila por fase/mensaje alternativo | 110 | Mostrar el texto, símbolos y topología configurados para cada fase. |
| `calendario.csv` | Una fila por fecha del calendario | 5.477 | Denominador diario para comparar tipo de día, incluyendo fechas sin accidentes. |
| `imd_tramos.csv` | Un aforo anual por vía, tramo y sentido | 5.698 | IMD oficial 2019–2020 (vehículos/día); no tiene geometría ni unión automática con accidentes. |
| `tramos_zbe.csv` | Un segmento OSM nominal de 100 m | 162.581 | Recuento histórico asignado y solapes geométricos con ZBEDEP Distrito Centro y Plaza Elíptica. |
| `accidentes_tramos_osm.csv` | Un accidente geocodificado asignado a un segmento vial (hasta 30 m) | 150.616 | Agregar recuentos en las calzadas con filtros del dashboard y comparar rutas históricas. No contiene expediente fuente ni coordenadas exactas. |
| `restricciones_zbe.csv` | Una regla-resumen por zona y etiqueta | 7 | Resumen informativo de restricciones; no decide permisos individuales. |

## Relaciones

- `accidentes.accidente_id` → `personas.accidente_id` (un accidente puede tener varios registros de persona).
- `paneles.panel_id` → `fases_paneles.panel_id` (una ubicación puede tener varias fases).
- `calendario.fecha` → `accidentes.fecha`. El calendario tiene un hueco: 2016-02-29; su ámbito local debe confirmarse antes de presentar sus categorías como festivos oficiales de Madrid.
- `accidentes.accidente_id` → `accidentes_tramos_osm.accidente_id` (cero o una asignación espacial dentro de 30 m); `tramo_id` corresponde a un tramo de `tramos_zbe.csv` y al orden de la caché geométrica OSM.
- En paneles, `panel_id` corresponde a `nombre`/`VMS_ID`, que es la clave compartida por ubicaciones y detalles. `id_ubicacion` conserva el identificador numérico original.
- `accidente_id` es un SHA-256 determinista del esquema, año y expediente: permite relacionar las tablas derivadas y se mantiene al regenerar el mismo expediente. No es un anonimizado; cambia si cambia la clave fuente y no debe usarse como prueba de que un expediente carece de sensibilidad.

## Canonicalización y límites

- Se combinan pares de nombres equivalentes entre esquemas, como `FECHA`/`fecha`, `Nº PARTE`/`num_expediente`, y las variantes de localización, distrito y tipo de accidente. La columna `esquema` indica `hasta_2018` o `desde_2019`.
- `personas.tipo_vehiculo` se normaliza con el mapa explícito `MAPEO_TIPO_VEHICULO` para las equivalencias listadas entre formatos; los vacíos permanecen nulos y los valores no mapeados solo reciben ajuste de capitalización. Consulta `context/data_dictionary.md`.
- No se inventó una equivalencia semántica completa entre periodos. En particular, categorías antiguas y modernas de `tipo_persona` o `lesividad` siguen distinguidas por `esquema`.
- Los atributos del accidente fueron consistentes dentro de cada expediente-año en los campos comprobados; se registraron cero conflictos en fecha, hora/franja, localización, número, distrito, tipo de accidente, meteorología moderna, coordenadas y calendario.
- Las fechas se parsearon con día primero; no hubo fechas no parseables. Los campos de calendario quedan vacíos cuando la fuente no tiene cobertura.
- `personas.csv` conserva cada fila fuente de la entidad persona/rol; no deduplica personas físicas entre accidentes.
- La capa compacta no incluye algunos campos históricos específicos sin equivalente moderno directo (por ejemplo, indicadores separados CPFA/CPSV y variantes del recuento de víctimas), ni la columna de archivo de origen. Siguen disponibles en `accidentes_combinados.csv` y `accidentes_combinados_calendario.csv`; si el dashboard necesita esas dimensiones, hay que diseñar su armonización antes de añadirlas.
- No se exporta el número de expediente fuente. Los CSV usan UTF-8 con BOM y coma como separador.
- `metadatos.json` registra hashes de fuentes, conteos y validaciones. Para reproducir las tablas base: `python src/preparar_datos_dashboard.py`; para añadir IMD/ZBE: `python src/incorporar_trafico_y_zbe.py` (requiere `shapely>=2.0`).

## Uso recomendado en Dash

Cargar `accidentes.csv` para el resumen temporal y filtros; unir `accidentes_tramos_osm.csv` para agregar los incidentes a la red vial; usar `personas.csv` para gráficos de perfiles y lesividad; unir `calendario.csv` por fecha para comparar días. El mapa actual colorea segmentos viales, no dibuja puntos por expediente. Los recuentos y alternativas de ruta no miden riesgo por volumen de tráfico.

## Ejecutar el dashboard

Desde la raíz del proyecto en PowerShell, crea el entorno e instala las dependencias una sola vez:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dashboard.txt
```

Prepara la asignación espacial a la red vial (se puede regenerar cuando cambien los datos o la red OSM):

```powershell
.venv\Scripts\python.exe src\preparar_accidente_tramo.py
```

Después arranca la aplicación:

```powershell
.venv\Scripts\python.exe src/dashboard_app.py
```

Después abre `http://127.0.0.1:8050`. En el primer arranque la aplicación crea `dashboard.duckdb` desde los CSV preparados; cuando el metadato cambia, reconstruye las tablas. El mapa base usa teselas de OpenStreetMap y necesita conexión a internet. Los tramos y sus recuentos provienen del extracto de Geofabrik/OpenStreetMap, noviembre de 2026.

La pestaña ciudadana compara recuentos históricos de tramos para el mismo día de semana/tipo de día, hora y clima opcional. La red local tiene sentidos y límites OSM donde están disponibles; los tiempos son aproximados y no modelan tráfico en vivo, giros restringidos ni cierres. Una alternativa con menos registros brutos no se puede presentar como más segura porque falta un denominador de exposición y la IMD no tiene geometría para esta unión.

Dependencias reproducibles: `requirements-dashboard.txt`.

## Cambios de interfaz y rutas exploratorias (2026-12-10)

- La vista municipal representa recuentos en líneas de calzada OSM y ya no incluye puntos de infraestructura auxiliar. La tabla de ubicaciones sigue en el modelo, pero no se dibuja en esta vista.
- Las barras muestran números y resaltan el máximo. El control de vehículos permite ocultar Turismo temporalmente para comparar las categorías menores.
- El promedio diario sigue incluyendo días sin accidentes y divide por cantidad de días clasificados. No está ajustado por tráfico: los datos de IMD carecen de geometría para esta unión.
- La pestaña de rutas permite seleccionar dos puntos sobre el mapa Leaflet (primer clic origen, segundo destino), fecha, hora y clima opcional. El mapa inicia encuadrado al cuadrado que cubren las coordenadas válidas de los accidentes asignados a la red. La ruta principal se dibuja en verde oscuro y compara recuentos con observaciones del mismo día de semana/tipo de día y hora. No llama “más segura” a una alternativa de menor recuento.
- `accidentes_tramos_osm.csv` es una tabla técnica derivada; regenerarla con `src/preparar_accidente_tramo.py` cuando cambien los accidentes o la red OSM. La relación se basa en proximidad hasta 30 m. El archivo no incluye la coordenada exacta ni el expediente fuente.


## IMD y restricciones ambientales incorporadas (2026-11-24)

- `imd_tramos.csv` contiene 2.175 filas de 2019 y 3.523 de 2020. El campo `imd_vehiculos_dia` es el valor anual de vehículos/día de las hojas oficiales municipales; no tiene nulos. Conserva 24 valores cero y 61 claves exactas repetidas por año/vía/tramo/sentido, sin deduplicar. Los XLSX no incluyen coordenadas; la correspondencia espacial y las tasas de accidentes por IMD quedan pendientes. Los ZIP oficiales se archivan, pero sus campos de medida no se mezclan con las hojas anuales porque representan otros periodos/magnitudes.
- `tramos_zbe.csv` intersecta la red local OSM de tramos nominales de 100 m con las geometrías municipales ZBEDEP: al menos el 10% del segmento debe solaparse. Hay 1.522 segmentos que intersectan viarios restringidos de Distrito Centro y 183 de Plaza Elíptica; otros indicadores representan perímetros y ordenación de tráfico, no deben confundirse con viarios de acceso prohibido.
- La capa general de Madrid ZBE devolvió 44 registros restringidos y 3 no restringidos para vehículos A, pero sin geometría. Por eso los indicadores correspondientes son nulos/desconocidos para toda la red; nulo no significa permitido.
- `restricciones_zbe.csv` resume el marco consultado a 2026-11-24. El acceso depende de excepciones, condiciones del vehículo/persona, vigencia y señalización; no usarlo como navegador legal ni para certificar rutas. Fuentes, fechas, hashes y solapes están en `metadatos.json` y `data/fuentes_externas/README.md`.

## Aforos permanentes incorporados (2026-12-10)

- Los archivos locales bajo `data/fuentes_externas/aforos_permanentes/` contienen lecturas diarias por estación, sentido y 12 franjas horarias. Los dos CSV de ubicación están en `2018/18-noviembre.csv` y `2018/18-diciembre.csv`; el script los detecta y no los trata como lecturas.
- Ejecutar `python src/preparar_aforos_permanentes.py` genera `aforos_estacion_dia.csv` y `accidentes_estacion_100m.csv`, además de `aforos_permanentes_metadatos.json` y la actualización de `metadatos.json`. No altera los CSV fuente.
- Los aforos abarcan 2018–2025; 2018 tiene 304 días y se excluye del indicador comparativo. En 2019–2025 hay 2.557 días y 59 estaciones con lecturas; 60 estaciones tienen coordenadas. Dos filas estación-día de toda la serie tienen cobertura horaria incompleta; el cálculo las excluye.
- Cada accidente geocodificado 2019–2025 se asigna a la estación de aforo disponible más próxima si está a ≤100 m. La tabla resultante contiene 3.593 accidentes (2,62% de los 137.295 accidentes geocodificados del periodo) y cada accidente se asigna como máximo una vez.
- El dashboard añade `Accidentes próximos a estaciones según el tráfico contado`: accidentes cercanos por 100.000 pasos detectados, agrupados por tipo de día. Su denominador es el tráfico observado en esas estaciones-día. La cobertura es local y escasa; el indicador no es riesgo de toda Madrid, no cuenta vehículos únicos y no demuestra causalidad. El gráfico usa el filtro de años; no hereda filtros de distrito, tipo de accidente, vehículo o clima.
- Para 2019–2025 la tasa observada fue 0,0702 accidentes por 100.000 pasos en laborables, 0,0734 en festivos, 0,0814 en domingos y 0,0839 en sábados. En la misma subpoblación, los promedios brutos por día fueron 1,477 en laborables, 0,980 en festivos, 1,192 en domingos y 1,389 en sábados. Cambia el orden descriptivo al dividir por pasos observados; no prueba un efecto ni se debe extrapolar a calles sin estación.
- La IMD anual 2019–2020 sigue disponible en `imd_tramos.csv`, pero no se usa en los gráficos por carecer de geometría/clave espacial suficiente. El nuevo gráfico usa los aforos permanentes con ubicación, sin modificar la anterior tabla IMD.

## Ajustes de visualización y selección de ruta (2026-12-10)

- Las etiquetas numéricas de barras usan tamaño reducido y los ejes dejan margen para el máximo. El gráfico de vehículos tiene una ventana vertical con scroll; las categorías restantes siguen disponibles y ordenadas por recuento.
- En el filtro temporal las marcas verticales bajan bajo el carril del slider. En el mapa municipal los rangos son 1, 2–5, 6–20, 21–35 y >35 accidentes; el último rango se dibuja negro y el resto en azules.
- El mapa ciudadano usa OpenStreetMap/Leaflet y se encuadra en la extensión cuadrada de coordenadas válidas de accidentes enlazados a la red. Se elige origen y destino con dos clics; un tercer clic empieza una nueva selección. El recorrido principal se pinta verde oscuro.
- La API de Google Routes puede estimar tiempos con tráfico si se configura una clave y facturación del servicio; no está integrada. La ruta del proyecto sigue usando la red local OSM y velocidades aproximadas, sin tráfico actual.
