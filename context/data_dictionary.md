# Diccionario de datos
**Dataset:** Accidentes de tráfico de Madrid, descrito en el PDF como 2010-2026 (el título del documento indica 2009-2026). El archivo combinado real cubre 2010-01-01–2026-08-31; su granularidad y esquemas se inspeccionaron para el análisis de noviembre de 2026.
**Unidad de observación:** El combinado tiene filas asociadas a personas. Para estos análisis, un accidente se define operativamente como todas las filas que comparten la misma clave de expediente: `Nº PARTE` en el esquema histórico y `num_expediente` desde 2019. Cada grupo se cuenta una sola vez. La equivalencia semántica entre ambas claves y su comparabilidad entre esquemas necesitan validación con documentación de origen.

### Campos derivados verificados (2026-11-02)

El derivado `data/accidentes_combinados_calendario.csv` conserva las columnas de `data/accidentes_combinados.csv` y añade:

| Campo | Definición operativa | Tipo y valores | Límites |
|---|---|---|---|
| `es_festivo` | Resultado del emparejamiento exacto de la fecha del accidente con `Dia` en el calendario; `True` cuando la categoría es `festivo`; `False` para las demás categorías clasificadas; vacío sin fecha calendario coincidente. | Booleano nullable. | Sábado y domingo permanecen como `False` según la categoría del fichero, no se reinterpretan como festivo. Sin cobertura para 2010–2012 y 2016-02-29. |
| `tipo_dia_calendario` | Categoría textual original del calendario. | `laborable`, `festivo`, `sabado`, `domingo`, o vacío sin coincidencia. | El nombre y la granularidad territorial de la fuente requieren documentación externa antes de generalizar. |

El derivado `data/paneles_informacion_combinados.csv` tiene una fila por ubicación/fase de mensaje alternativa, uniendo `nombre` con `VMS_ID`. Las ubicaciones sin fase se conservan con campos de fase vacíos. No hay fecha/hora de vigencia para mensajes.

### Tablas normalizadas para el dashboard (2026-11-19)

Las fuentes de preparación son `data/accidentes_combinados_calendario.csv` y `data/paneles_informacion_combinados.csv`. Los archivos originales se conservan. El script `src/preparar_datos_dashboard.py` produce:

| Tabla | Granularidad | Clave/relación | Contenido |
|---|---|---|---|
| `data/dashboard/accidentes.csv` | Una fila por expediente-año (238.533 filas) | `accidente_id` interno | Campos comunes de fecha/hora, localización, distrito, tipo de accidente, coordenadas modernas y calendario; 15 columnas. |
| `data/dashboard/personas.csv` | Una fila por registro fuente de persona/rol (608.637 filas) | `accidente_id` referencia a accidentes; `persona_en_accidente` ordena filas dentro del grupo | Vehículo normalizado entre esquemas, rol, tramo de edad, sexo, códigos/descripción de lesividad y resultados de alcohol/drogas; 11 columnas. |
| `data/dashboard/paneles.csv` | Una fila por ubicación (83 filas) | `panel_id` es `nombre`/`VMS_ID` | Coordenadas y atributos comunes del panel; `id_ubicacion` guarda el ID numérico fuente. |
| `data/dashboard/fases_paneles.csv` | Una fila por fase de mensaje (110 filas) | `panel_id` referencia a paneles | Texto, topología y símbolos de la fase. |
| `data/dashboard/calendario.csv` | Una fila por fecha de calendario (5.477 días) | `fecha` se une con `accidentes.fecha` | Categoría de día y descripción de festividad; permite usar días sin accidentes como denominador. Falta el 2016-02-29. |

`accidente_id` es un SHA-256 determinista del esquema, año y expediente, no el expediente fuente; facilita mantener la relación al regenerar el mismo snapshot, pero no anonimiza el dato. La variable `esquema` distingue `hasta_2018` de `desde_2019`; categorías históricas y modernas se conservan sin asumir equivalencia semántica. Las validaciones registradas dan cero fechas no parseables y cero discrepancias internas en los atributos de accidente comprobados. Véanse `data/dashboard/README.md` y `data/dashboard/metadatos.json`.

Los nombres y tipos siguientes proceden del documento del proyecto, no de una inspección de encabezados. Las categorías listadas son ejemplos, no catálogos completos.

| Campo | Descripción semántica | Tipo esperado | Unidad/categorías | Rango válido | Nulos/advertencias |
|---|---|---|---|---|---|
| fecha | Fecha del accidente | Fecha | Día | Periodo aún por validar | Convertir/validar formato; comprobar cobertura por fichero. |
| hora | Hora del accidente | Hora | Hora del día | 00:00-23:59, por confirmar | Validar formato y valores no parseables. |
| num_expediente | Clave alfanumérica del expediente del accidente | String | Clave de agrupación del expediente | No aplica | El PDF lo describe como único; validar unicidad, posible ámbito anual y valores vacíos. Para contar accidentes en este análisis se agrupan todas las filas con el mismo expediente. |
| localizacion | Descripción textual de la localización | Categórico/texto | Texto, categorías no especificadas | No definido | No equivale a coordenada ni a clave geográfica validada. |
| cod_distrito | Código de distrito | Numérico entero/código | Código nominal, 1-21 según PDF | 1-21 según documento; validar | El equipo propone excluirlo de la visualización en favor de la descripción; puede conservarse como clave/validación. |
| distrito | Nombre/descripción del distrito | Categórico | Distritos de Madrid, lista por validar | No definido | Confirmar correspondencia con código y consistencia. |
| tipo_accidente | Tipo de accidente | Categórico | Ejemplos: colisión lateral, fronto-lateral, alcance, caída, choque contra obstáculo fijo | Catálogo completo no especificado | Revisar categorías inconsistentes y cambios entre años. |
| estado_meteorológico | Estado meteorológico asociado | Categórico | Ejemplos: despejado, lluvia, nublado | Catálogo no especificado | No se documenta cómo/ cuándo se asigna ni su cobertura. |
| coordenada_x_utm | Coordenada X reportada en UTM | Numérico tras conversión | Coordenada; unidades/sistema por validar | No indicado | Llega como string según PDF; validar zona, datum, unidades y rangos antes de convertir o mapear. En la inspección del combinado, coordenadas utilizables disponibles en el esquema moderno; el esquema histórico no aporta valores utilizables en estos campos. |
| coordenada_y_utm | Coordenada Y reportada en UTM | Numérico tras conversión | Coordenada; unidades/sistema por validar | No indicado | Llega como string según PDF; mismas comprobaciones que X. Las parejas UTM-longitud/latitud de paneles son consistentes con la conversión UTM zona 30N utilizada en el mapa exploratorio; falta metadato oficial de CRS para accidentes. |
| tipo_vehiculo | Tipo de vehículo asociado a la persona | Categórico | En el derivado dashboard, etiquetas canónicas legibles (p. ej. Turismo, Motocicleta, Autobús EMT, Auto-taxi, Camión) | El mapeo explícito de `src/preparar_datos_dashboard.py` unifica variantes observadas pre-2019 (mayúsculas/sin tilde) con grafías de 2019+; valores no reconocidos conservan su texto con la primera letra en mayúscula. | Celdas vacías siguen como NA; no se imputan. Los originales no se modifican. El agrupamiento semántico solo cubre las equivalencias escritas en `MAPEO_TIPO_VEHICULO`. |
| tipo_persona | Papel de la persona en el accidente | Categórico | En el esquema moderno: conductor, pasajero, peatón y valores residuales | Catálogo no especificado | No hay categoría explícita “víctima/no víctima”; no usar este campo para inferir que una persona no es víctima. La ausencia de `lesividad` no debe equipararse con “Sin asistencia sanitaria”. |
| rango_edad | Tramo de edad | Categórico ordinal | Tramos no indicados | No definido | No convertir a edad exacta sin regla documentada. |
| sexo | Sexo registrado | Categórico | Hombre, mujer, desconocido | Categorías por validar | Conservar «desconocido» como categoría diferenciada; verificar valores y semántica. |
| cod_lesividad | Código de lesividad | Código categórico | No detallado | No indicado | El equipo propone no usar el código en la visualización si se usa descripción; conservar para control/validación si procede. |
| lesividad | Descripción de lesión/resultado asistencial | Categórico ordinal/nominal, por determinar | Ejemplos: sin asistencia sanitaria, asistencia ambulatoria, ingreso superior a 24 horas | Catálogo y orden no especificados | La definición de la etiqueta «grave» del modelo no está acordada. |
| positiva_alcohol | Resultado positivo de alcohol | Categórico binario | S (sí), N (no), según PDF | S/N, validar | Nulos y otros códigos por investigar. |
| positiva_droga | Resultado positivo de drogas | Binario/código | 1 o nulo, según PDF | 1 documentado; significado de nulo desconocido | No imputar nulos a 0 hasta confirmar que significan negativo y no desconocido/no realizado. |

## Variables derivadas propuestas
| Variable | Fórmula | Supuestos | Fuente |
|---|---|---|---|
| latitud, longitud | Transformación de coordenadas UTM X/Y a coordenadas geográficas | Requiere zona UTM, datum, unidades y orden de ejes correctos, aún por validar. | PDF del proyecto. |
| día_semana | Día de la semana extraído de `fecha` | `fecha` parseada correctamente y calendario local definido. | PDF del proyecto. |
| mes | Mes extraído de `fecha` | `fecha` parseada correctamente. | PDF del proyecto. |
| festivo_madrid | Unión de la fecha del accidente con calendario de festivos de Madrid | Calendario disponible y cobertura anual/local confirmadas. | PDF propone buscar calendario anual; fichero local presente pero aún por validar. |
| lesividad_grave | Indicador derivado de `lesividad` según categorías acordadas | Definir operacionalmente «grave»; no está fijado en el PDF. | Propuesta del PDF para clasificación. |
| distancia_panel | Distancia entre coordenada del accidente y ubicación del panel | Sistema de coordenadas, unidad, umbral, vigencia del mensaje y ventana temporal definidos. | Propuesta del proyecto; método aún por acordar. |

## Campos deliberadamente no priorizados para visualización
El PDF indica que el equipo descarta `cod_distrito` y `cod_lesividad` para presentar descripciones legibles, y `num_expediente` porque se cuenta con coordenadas. Esta decisión de presentación no implica borrar columnas del original; los códigos/identificadores pueden ser necesarios para validación, deduplicación y uniones.


### Tablas externas dashboard (2026-11-24)

| Archivo | Campo | Significado / tipo | Advertencias |
|---|---|---|---|
| `data/dashboard/accidentes.csv` | `tipo_accidente` | Etiqueta textual normalizada: recorte de espacios, minúsculas; `atropello` se mapea a `atropello a persona`. | Solo se aplica al derivado. Se conserva semántica de otras etiquetas y las fuentes originales no cambian. |
| `data/dashboard/imd_tramos.csv` | `imd_vehiculos_dia` | Intensidad Media Diaria anual oficial, vehículos/día; junto con `anio`, `nombre_via`, `entre`, `y_hasta`, `sentido`. | Disponible 2019–2020, sin geometría; aún no enlazada a accidentes. Duplicados y ceros fuente conservados. |
| `data/dashboard/aforos_estacion_dia.csv` | `fecha`, `estacion_id`, `aforo_pasajes`, `sentidos_con_dato`, `medidas_horarias_validas`, `medidas_horarias_esperadas`, `completo_12h_por_sentido`, `latitud`, `longitud` | Suma de HOR1–HOR12 a través de los sentidos publicados, una fila por estación y fecha. | Fuente municipal CC BY 4.0; lecturas originales 2018–2025. El dashboard compara 2019–2025; 59 estaciones con lecturas y 60 ubicaciones publicadas. `aforo_pasajes` significa pasos detectados; no son vehículos únicos ni IMD. |
| `data/dashboard/accidentes_estacion_100m.csv` | `accidente_id`, `fecha`, `estacion_id`, `distancia_estacion_m` | Un único accidente por fila, asignado a la estación disponible más próxima dentro de 100 m. | 3.593 accidentes de 137.295 geocodificados de 2019–2025 (2,62%). Solo sirve para describir la zona inmediata de las estaciones con datos; no extrapolar a toda la ciudad ni interpretar como causalidad/riesgo individual. |
| `data/dashboard/tramos_zbe.csv` | `*_intersecta`, `*_fraccion_tramo` | Indicadores/proporción geométrica de solape entre segmento OSM de ~100 m y capa de restricción/límite. | Umbral de clasificación 10% de longitud. Los campos generales `madrid_a_*` son nulos cuando el endpoint no devolvió geometría; nulo = desconocido. Solape con polígono no siempre equivale a prohibición legal. |
| `data/dashboard/restricciones_zbe.csv` | `zona`, `etiqueta_ambiental`, `estado`, `condiciones_y_excepciones` | Resumen informativo de regla por zona y grupo de distintivo. | Consultado 2026-11-24; requiere verificar condiciones del vehículo, excepciones, señalización y normativa vigente. No es autorización legal individual. |


### Presentación del mapa del dashboard (estado al 2026-12-10)

El mapa municipal colorea los segmentos OSM de 100 m a los que se asignaron accidentes geocodificados desde 2019. La asignación usa el tramo geométrico más cercano en UTM 30N y una tolerancia de 30 m; para 150.616 de 151.676 accidentes modernos con coordenadas válidas (99,30%) se encontró tramo dentro del umbral. El color representa recuento de accidentes filtrados por el dashboard, no densidad kernel, tasa de riesgo ni exposición al tráfico. Los CSV de paneles permanecen en el modelo de datos, pero sus ubicaciones no se representan en esta vista.

La pestaña de rutas ciudadanas compara la suma de accidentes históricos registrados en los tramos de una ruta con observaciones que coinciden en día de semana/tipo de día, hora y clima opcional. Los tiempos se estiman con `maxspeed` OSM cuando existe y una velocidad de referencia por clase vial en otro caso. No es navegación validada: los aforos permanentes no se enlazaron tramo a tramo, no hay tráfico actual, cierres ni restricciones de giro modeladas. Una ruta con menos recuentos brutos no equivale a una ruta más segura.
