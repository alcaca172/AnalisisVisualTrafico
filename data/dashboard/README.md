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
- En una versión anterior, el dashboard mostró `Accidentes próximos a estaciones según el tráfico contado`, por tipo de día. Ese gráfico se retiró al rediseñar las vistas horarias; su resultado histórico está en INS-017, con límites espaciales y de interpretación.
- En aquella versión, las tasas observadas 2019–2025 fueron 0,0702 en laborables, 0,0734 en festivos, 0,0814 en domingos y 0,0839 en sábados por 100.000 pasos. Cambió el orden frente a la media bruta diaria, sin demostrar efecto ni ser extrapolable a calles sin estación.
- La IMD anual 2019–2020 sigue disponible en `imd_tramos.csv`, pero no se usa en los gráficos por carecer de geometría/clave espacial suficiente. El nuevo gráfico usa los aforos permanentes con ubicación, sin modificar la anterior tabla IMD.

## Alcance anterior de la interfaz (sustituido por la actualización inferior del 2026-12-10)

- El filtro global, el mapa principal y la ruta ciudadana se limitan a 2019–2025. No se borran los años anteriores ni 2026 de los archivos fuente; este corte responde a la cobertura de coordenadas/aforos y al alcance solicitado para la vista.
- Se conserva la ubicación del panel de filtros y del mapa. El filtro anual, el mapa y las vistas locales/ruta usan 2019–2025.
- La línea de evolución muestra siempre 2010–2025 y no cambia con los filtros. Los recuentos se agrupan por accidente.
- Junto a la línea se presenta un resumen general fijo: máximo de tipo de accidente y vehículo para 2010–2025; meteorología solo para los registros disponibles de 2019–2025. No responde a filtros ni está limitado a las estaciones.
- En el estado anterior a DEC-036, los gráficos locales de tipo, vehículo y clima eran recuentos y existía un gráfico de pasos separado. La configuración vigente y sus denominadores se describen en “Actualización de tasas por intensidad” más abajo.
- El mapa día de semana × hora se conserva a ancho completo y cuenta accidentes registrados, no exposición horaria.
- Sin filtros, la línea anual muestra: 2010 8.960; 2011 9.084; 2012 9.091; 2013 9.131; 2014 9.564; 2015 9.711; 2016 10.189; 2017 10.409; 2018 10.678; 2019 21.934; 2020 14.172; 2021 17.952; 2022 20.212; 2023 20.672; 2024 20.698; 2025 21.688.

## Ajustes de visualización y selección de ruta (2026-12-10)

- Las etiquetas numéricas de barras usan tamaño reducido y los ejes dejan margen para el máximo. El gráfico de vehículos tiene una ventana vertical con scroll; las categorías restantes siguen disponibles y ordenadas por recuento.
- En el filtro temporal las marcas verticales bajan bajo el carril del slider. En el mapa municipal los rangos son 1, 2–5, 6–20, 21–35 y >35 accidentes; el último rango se dibuja negro y el resto en azules.
- El mapa ciudadano usa OpenStreetMap/Leaflet y se encuadra en la extensión cuadrada de coordenadas válidas de accidentes enlazados a la red. Se elige origen y destino con dos clics; un tercer clic empieza una nueva selección. El recorrido principal se pinta verde oscuro.
- La API de Google Routes puede estimar tiempos con tráfico si se configura una clave y facturación del servicio; no está integrada. La ruta del proyecto sigue usando la red local OSM y velocidades aproximadas, sin tráfico actual.


## Actualización de tasas por intensidad (2026-12-10)

> Actualización de interfaz del 2026-12-12: las dos matrices horarias presentan ahora el cociente como porcentaje descriptivo (`accidentes / pasos × 100`) para la misma hora y grupo temporal, en lugar de escalarlo por 100.000. Véase la sección “Porcentajes horarios y estaciones visibles” al final; las notas de tasas por 100.000 que siguen describen versiones anteriores.

- Se retiró de la interfaz el gráfico independiente «Accidentes cercanos por pasos detectados» y su callback.
- Los gráficos locales de tipo de accidente y vehículo muestran accidentes asignados a ≤100 m de una estación por cada 100.000 pasos totales. Numerador y denominador corresponden al rango de años seleccionado; estas gráficas solo responden a ese filtro, ya que los aforos no permiten reproducir los filtros de distrito, tipo de accidente, vehículo o clima.
- El denominador suma pasos en todas las estaciones-día con cobertura horaria completa: 4.914.914.337 pasos para 2019–2025. En ese periodo, los 3.593 accidentes cercanos representan 0,0731 por 100.000 pasos. Es un indicador descriptivo local con cobertura espacial limitada, no una tasa de riesgo para toda Madrid.
- En vehículos, el numerador cuenta expedientes que incluyen cada categoría y las categorías pueden solaparse. Como el aforo no identifica clases vehiculares, la división usa pasos totales; no es una tasa por turismo, motocicleta ni otra clase.
- La gráfica meteorológica conserva recuentos locales, sin ajuste por intensidad. El aforo no contiene clima y el clima del accidente solo describe registros con accidente; por tanto, no permite formar exposición de tráfico bajo cada condición, incluyendo periodos sin accidentes.
- La línea anual 2010–2025 conserva los puntos y el valor en el hover, pero ya no presenta cifras sobre los puntos.
- Estas indicaciones sustituyen el diseño descrito en la sección anterior sobre alcance y los registros visuales históricos DEC-034/035; véase DEC-036 e INS-020.


## Estado previo de la interfaz: alcance temporal, leyenda y calendario (sustituido por DEC-038)

- Se retiraron las tres gráficas locales de tipo de accidente, vehículo y meteorología. La tarjeta «Categorías más frecuentes» conserva solo el tipo de accidente y el vehículo más implicados, calculados con accidentes únicos para todo el periodo disponible 2010–2026. La fuente llega hasta 2026-08-31; 2026 es parcial. Categorías de vehículos pueden solaparse porque un accidente puede incluir más de una clase.
- El filtro general y el mapa permiten 2019–2026; 2026 aporta 14.388 accidentes registrados, de los que 14.273 aparecen enlazados a un tramo vial en `accidentes_tramos_osm.csv`. Las coordenadas del mapa siguen limitadas al esquema moderno.
- La leyenda del mapa usa cinco grupos obtenidos mediante k-means unidimensional óptimo, ponderado por el número de tramos con cada recuento y ajustado sobre el recuento total por tramo 2019–2026. Los límites fijos resultantes son 1–3, 4–9, 10–20, 21–44 y 45–153 accidentes. Los tonos aumentan de azul claro a azul marino. Los intervalos son datos-aprendidos y estables entre filtros; representan recuentos, no riesgo.
- La matriz «Día de la semana y hora» muestra recuentos de accidentes únicos 2010–2026 (hasta 2026-08-31), sin normalización por exposición. La celda de mayor recuento observada es viernes 14:00, con 3.166 accidentes; el cambio de esquema de 2019 y el último año parcial requieren cautela.
- Se añade una segunda matriz por categoría de calendario (laborable, festivo, sábado, domingo), con accidentes promedio por fecha clasificada y hora. Usa fechas 2013-01-01–2026-08-31, incluye los días sin accidentes en el denominador, y excluye 2016-02-29 por ausencia en el calendario. En el periodo cubierto hay 3.398 fechas laborables, 195 festivas, 690 sábados y 707 domingos. Es una comparación de frecuencia por fecha, no una tasa por tráfico; no hay clasificación del calendario para 2010–2012.
- DEC-037 e INS-021 registran la justificación, resultados y límites de estos cambios; sustituyen el diseño descrito en la actualización DEC-036 para la interfaz actual.


## Ajuste horario por intensidad y filtros (2026-12-10)

- Se sustituyeron las matrices temporales descriptivas por dos tasas locales: accidentes a ≤100 m de una estación por 100.000 pasos detectados para día de semana × hora y tipo de día × hora. Solo aplican el filtro de años; los filtros de distrito, tipo, vehículo, clima y calendario no afectan estas tasas porque no tienen un denominador equivalente. El rango seleccionado se limita a su intersección con 2019–2025; una selección solo de 2026 devuelve una nota de falta de aforo.
- `src/preparar_aforos_exposicion_horaria.py` genera `aforos_exposicion_horaria.csv`, resumen por año, día ISO, categoría de calendario y hora. Usa lecturas originales y solo estación-fecha con las 12 horas completas en todos los sentidos. El resultado tiene 2.112 celdas, 3.620.688 estación-horas completas y 4.914.914.337 pasos (igual al agregado diario 2019–2025).
- La estructura oficial indica HOR1–HOR12 en dos bloques por sentido: FSEN con sufijo `-` para 1:00–12:00 y sufijo `=` para 13:00–24:00. El gráfico coloca 00:00 junto a la hora de aforo 24 como convención de cierre del día; las demás horas se alinean por su número. Véase [estructura oficial del conjunto de aforos](https://datos.madrid.es/FWProjects/egob/Catalogo/Transporte/ficheros/Estructura_DS_AforosPermanentes.pdf).
- El numerador se enlaza por `accidente_id` con `accidentes_estacion_100m.csv`, que asigna como máximo una estación a cada accidente y solo conserva estación-días completos. El hover muestra accidentes cercanos, pasos, estación-horas completas y tasa. La cobertura sigue siendo minoritaria (3.593 accidentes; 2,62% de los geocodificados 2019–2025), por lo que no es una tasa para toda Madrid.

## Porcentajes horarios y estaciones visibles (2026-12-12)

- Las matrices “Accidentes por día de semana y hora” y “Accidentes por tipo de día y hora” expresan `accidentes cercanos / pasos detectados en las mismas horas × 100`. El hover presenta ambos recuentos y el porcentaje, sin factor de 100.000.
- Es una proporción descriptiva de eventos registrados frente a pasos de sensores; no es la probabilidad ni el porcentaje de vehículos que se accidentan. Un accidente puede involucrar varios vehículos y los sensores cuentan pasos, no vehículos únicos.
- El cálculo solo cubre la intersección del selector con 2019–2025, usa accidentes a ≤100 m de estaciones y omite otros filtros porque los aforos no se pueden filtrar de forma equivalente. La cobertura es 3.593 de 137.295 accidentes geocodificados (2,62%).
- El mapa muestra en rosa las estaciones que tienen datos válidos dentro de la cobertura 2019–2025. Al hacer clic en una clase de la leyenda, `toggleothers` intenta aislar esa clase en un clic; doble clic alterna su visibilidad.
- Las etiquetas del selector de años son horizontales y de 9 px, debajo de la barra.

## Ajustes de interfaz y métricas filtradas (2026-12-12)

- Se retiraron los marcadores de estaciones del mapa por saturación visual. El hover de las vías identifica el nombre de `nombre_via` en el tramo OSM asociado al accidente; si OSM no trae nombre, indica “Nombre no disponible”. Es una calle asociada por proximidad geométrica, no necesariamente la dirección textual original del parte.
- Se eliminó la matriz por tipo de día porque duplicaba el patrón que se quería explorar. La matriz día de semana × hora pasó al espacio que ocupaba «Categorías más frecuentes», junto a la evolución anual. Sobre ella se muestran los totales de accidentes cercanos y pasos del periodo solapado con aforos; cada celda mantiene su propio numerador y denominador.
- Bajo el número de accidentes filtrados se muestran el tipo más frecuente y vehículo más implicado, calculados con los mismos filtros y solo para los años elegidos (el selector empieza en 2019). El recuento de vehículo es número de accidentes con al menos un registro de esa categoría; no número de vehículos ni categorías excluyentes.
- El control «Ver estaciones y zonas de análisis (100 m)» está apagado por defecto. Al activarlo muestra las estaciones con aforos completos 2019–2025 y círculos de radio 100 m. Ese radio replica el umbral analítico de asignación de accidentes a la estación disponible más próxima; no es una especificación del alcance del detector. El umbral es una decisión analítica pendiente de prueba de sensibilidad.

## Ajustes de mapa y enrutamiento (2026-12-12)

- La capa opcional de estaciones usa rojo para los puntos y un relleno rojo muy transparente para el radio analítico.
- Las clases del mapa siguen siendo K-means unidimensional óptimo; ahora se calcula K entre 1 y 8 por silhouette medio ponderado sobre `log1p(recuento)` y se muestra `K óptimo` en la leyenda. El cálculo se vuelve a hacer con cada selección de filtros; sus límites cambian con la selección.
- Para el rango 2019–2025 sin filtros categóricos, la selección automática actual devuelve K=6; otros filtros pueden cambiar ese número.
- El constructor de la red vial local conecta todos los vértices de las geometrías OSM, no solo los extremos de cada tramo nominal de 100 m. El ajuste local evalúa hasta 24 nodos cercanos por extremo y elige el par conectado de menor desplazamiento, dentro de 300 m.
- La red genera un caché derivado en `.cache/routing_network_v1.pkl`, ignorado por Git y validado por tamaño/fecha de las fuentes OSM. Tras construirlo una vez, la carga local de rutas baja de ~60 s a unos segundos en la prueba de desarrollo; si cambian las fuentes, se reconstruye.
- Si se configura `OPENROUTESERVICE_API_KEY` en el entorno del servidor, el dashboard usa la API Directions de OpenRouteService (perfil `driving-car`) para la ruta principal y las alternativas disponibles; mantiene el resumen de accidentes históricos al asociar la geometría devuelta con tramos OSM locales. La clave permanece en el servidor. Sin clave, usa la red local mejorada; si la API falla, también intenta la red local y señala el fallback.
- ORS requiere una clave personal y está sujeto a límites del servicio; ninguna fuente garantiza una ruta entre puntos sin conexión vial o fuera de su área de red. Las duraciones son orientativas y no representan tráfico en vivo ni restricciones ZBE.
- Configuración PowerShell: `$env:OPENROUTESERVICE_API_KEY="<tu clave>"` antes de iniciar `python src/dashboard_app.py`. No pegar ni guardar la clave en archivos versionados.
- La leyenda del mapa ahora vuelve a calcular k-means 1D (cinco grupos o tantos como valores distintos positivos haya) sobre los recuentos por tramo después de aplicar los filtros actuales. Sus cortes cambian al cambiar los filtros; p. ej., rango temporal 2019–2025 produce 1–3, 4–8, 9–18, 19–39 y 40–144, mientras 2019–2026 produce 1–3, 4–9, 10–20, 21–44 y 45–153.
- Se retiraron las tres tarjetas KPI y el texto de recuento fijo del panel de categorías. El número de accidentes que cumple los filtros actuales aparece al pie del panel de filtros.
- Véanse DEC-038 e INS-022; sustituyen para las matrices horarias las visualizaciones no ajustadas descritas en DEC-037/INS-021.
