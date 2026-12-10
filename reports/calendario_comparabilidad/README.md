# PROP-005 y PROP-006: tipo de día y auditoría del cambio de esquema

## Datos y unidad

- Accidentes: `data/accidentes_combinados_calendario.csv` (608.637 filas); la fecha cubre 2010-01-01–2026-08-31.
- Para 2010–2018 se agrupan las filas por `Nº PARTE`; desde 2019 se agrupan por `num_expediente`. Cada expediente distinto cuenta como un accidente, no cada fila de persona.
- Calendario: `data/300082-1-calendario_laboral-csv.csv`; categorías `laborable`, `festivo`, `sabado` y `domingo`. Para PROP-005 solo se incluyen fechas de 2013-01-01 a 2026-08-31 disponibles en el calendario. Falta 2016-02-29; no se imputó.
- Los promedios por tipo de día son accidentes agrupados por expediente por fecha calendario, incluyendo como denominador todos los días calendario disponibles. No son tasas por vehículo, población ni exposición de tráfico.
- Fuentes: hash del combinado enriquecido y del calendario en `metadatos_prop005_prop006.json`; la fuente no enriquecida se conserva sin cambios.

## PROP-005 — Accidentes por tipo de día

| Periodo | Tipo de día | Días | Accidentes agrupados sumados | Media de accidentes por día |
|---|---|---:|---:|---:|
| 2013–2018 | Laborable | 1.489 | 45.940 | 30,85 |
| 2013–2018 | Festivo | 89 | 1.466 | 16,47 |
| 2013–2018 | Sábado | 305 | 6.521 | 21,38 |
| 2013–2018 | Domingo | 307 | 5.724 | 18,64 |
| 2019–2025 | Laborable | 1.742 | 101.207 | 58,10 |
| 2019–2025 | Festivo | 98 | 3.665 | 37,40 |
| 2019–2025 | Sábado | 352 | 17.074 | 48,51 |
| 2019–2025 | Domingo | 365 | 15.382 | 42,14 |
| 2026 ene–ago | Laborable | 167 | 10.768 | 64,48 |
| 2026 ene–ago | Festivo | 8 | 298 | 37,25 |
| 2026 ene–ago | Sábado | 33 | 1.677 | 50,82 |
| 2026 ene–ago | Domingo | 35 | 1.645 | 47,00 |

En los periodos completos se registran más accidentes diarios agrupados por expediente en laborables que en festivos, sábados o domingos. El mismo orden aparece en la ventana parcial de 2026. Es una comparación de recuentos diarios registrados; la cantidad y composición del tráfico por tipo de día no está disponible. Las 88 filas asociadas al 29-02-2016 carecen de categoría de calendario y no participan en esta comparación.

## PROP-006 — Comparabilidad temporal

La auditoría confirma que los datos de 2010–2018 y 2019 en adelante no tienen exactamente la misma estructura ni la misma clave de accidente. El salto coincide con ese cambio, y hay diferencias de composición entre filas:

| Medida media anual (años completos) | 2010–2018 | 2019–2025 | Diferencia descriptiva |
|---|---:|---:|---:|
| Accidentes agrupados por expediente | 9.646 | 19.618 | +103,4 % |
| Filas de persona | 28.111 | 46.045 | +63,8 % |
| Filas por accidente agrupado | 2,92 | 2,34 | −19,7 % |

La transición inmediata también difiere por medida: 2018→2019 los accidentes agrupados por expediente pasan de 10.678 a 21.934 (+105,4 %), mientras las filas persona pasan de 30.122 a 51.811 (+72,0 %); las filas por accidente bajan de 2,82 a 2,36. El campo antiguo `TIPO PERSONA` registra 31.666 filas `TESTIGO` (12,52 % de las filas 2010–2018), categoría sin correspondencia explícita en `tipo_persona` del esquema nuevo. Entre las categorías normalizadas, la proporción de filas de conductores es 62,74 % antes y 80,59 % en 2019–2025; esta diferencia puede reflejar cobertura, codificación o composición real.

Los años completos de ambos periodos tienen registros en todas las fechas de calendario, pero esto no demuestra que todas las fuentes o categorías se hayan capturado con la misma cobertura. El recuento de accidentes por expediente y las filas por expediente cambian en distinta proporción, y el campo rol contiene una categoría antigua sin equivalente claro. Por tanto, **no se puede asegurar con estos ficheros que el salto sea una tendencia real ni descartar que se deba a diferencias de captura/definición**. La atribución queda no evaluable sin documentación de los campos, una equivalencia fiable y/o un periodo de solapamiento de fuentes.

## Archivos y visualizaciones

- `prop005_prop006_plotly.html`: seis vistas interactivas: accidentes agrupados por expediente y filas persona por año, filas por accidente, serie mensual normalizada por días del mes, mapa de calor de tipo de día por año, medias por periodo y composición del tipo de persona. Plotly.js se carga desde CDN.
- `resumen_tipo_dia.csv`, `accidentes_por_anio_y_tipo_dia.csv`, `accidentes_por_mes_y_tipo_dia.csv`: denominadores y recuentos diarios por tipo de día.
- `auditoria_anual_comparabilidad.csv`, `resumen_periodos_comparabilidad.csv`, `accidentes_por_mes.csv`, `composicion_tipo_persona.csv`: auditoría de esquema y composición.
- `metadatos_prop005_prop006.json`: hashes, parámetros de cobertura y advertencias.
- Código reproducible: `src/analizar_tipo_dia_y_comparabilidad.py`.

## Límites

No hay denominador de exposición de tráfico. Los recuentos de accidentes agrupados por expediente son descriptivos y no implican riesgo individual ni efecto del calendario. `Nº PARTE` y `num_expediente` no se han podido validar como claves semánticamente equivalentes. La ausencia de testigos en la tabla nueva puede ser un cambio en definición o registro y no prueba por sí sola un cambio en la siniestralidad. No se aplicaron pruebas de significación ni inferencias causales.
