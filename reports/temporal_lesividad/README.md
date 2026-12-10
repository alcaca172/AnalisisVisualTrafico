# Evolución de accidentes y completitud de lesividad

## Preguntas

1. ¿Cómo cambian los accidentes registrados alrededor del cambio de estructura entre 2010–2018 y 2019 en adelante?
2. ¿En qué años y grupos de personas falta más el dato de lesividad?

## Fuente y método

- Fuente: `data/accidentes_combinados.csv`, 608.637 registros y 48 columnas; SHA-256 `85ab3b19e0707c3460c410671651615a5876a0c68e6b5518735566df97dadaf0`.
- Fechas válidas: 2010-01-01 a 2026-08-31. Se agrupan las filas por `Nº PARTE` en 2010–2018 y por `num_expediente` desde 2019. Cada grupo de filas con la misma clave cuenta una vez como un accidente. Se eliminaron espacios antes de agrupar; no hubo claves vacías ni fechas no parseables. Cada clave-año corresponde a una sola fecha.
- Para comparar años incompletos se calcula también el periodo común 1 de enero–31 de agosto. El año 2026 no se compara como año completo.
- Lesividad: se mide el valor en blanco de `lesividad` solo en el esquema detallado (2019–2026), por registro de persona y por accidente. El campo anterior `LESIVIDAD` usa códigos/categorías distintas e incluye `NO ASIGNADA`; no se equiparó con un blanco del campo nuevo.
- Los porcentajes por subgrupo se calculan dentro de cada categoría, mostrando además el tamaño y el número de accidentes representados.

## Resultados temporales

| Periodo completo | Media de accidentes agrupados por expediente/año | Mediana | Rango anual |
|---|---:|---:|---:|
| 2010–2018 | 9.646 | 9.564 | 8.960–10.678 |
| 2019–2025 | 19.618 | 20.672 | 14.172–21.934 |

La media descriptiva de accidentes agrupados por expediente en 2019–2025 es un 103,4 % mayor que en 2010–2018. Entre 2018 y 2019 el recuento pasa de 10.678 a 21.934. Baja a 14.172 en 2020 y alcanza 21.688 en 2025. En la ventana común enero–agosto: 6.901 (2018), 14.018 (2019), 13.685 (2025) y 14.388 (2026).

La serie marca exactamente el cambio de esquema; por tanto, la diferencia puede reflejar cobertura, registro, unidad de captura o cambios reales, y estos datos no permiten separar esas explicaciones. No se interpreta como una duplicación confirmada de accidentes ni como tasa de riesgo.

## Resultados de lesividad

En el esquema 2019–2026, `lesividad` está vacía en 159.867 de 355.639 filas (44,95 %). Por año, la proporción va de 42,02 % en 2019 a un máximo de 47,07 % en 2022; en 2026 parcial es 44,05 %. Agrupando todas las filas con el mismo expediente, cerca del 39–44 % de los accidentes por año tienen la lesividad vacía en todas sus filas persona; alrededor de 47–53 % tiene al menos una fila sin lesividad.

| Grupo | Registros persona | Lesividad ausente | Porcentaje ausente |
|---|---:|---:|---:|
| Conductor | 286.816 | 139.398 | 48,60 % |
| Pasajero | 56.789 | 19.581 | 34,48 % |
| Peatón | 12.029 | 885 | 7,36 % |
| Edad desconocida | 38.928 | 38.125 | 97,94 % |
| Sexo desconocido | 37.950 | 37.337 | 98,38 % |

La ausencia varía marcadamente por rol y por disponibilidad de edad/sexo. Esto muestra que el conjunto con lesividad observada no representa uniformemente todos los registros. No establece por qué se omite la información ni una relación causal entre atributos y lesividad. El grupo «Sin dato» y categorías de baja frecuencia se mantienen en la tabla de salida; sus porcentajes pueden ser inestables.

## Visualizaciones y archivos

- `evolucion_y_lesividad_plotly.html`: recuento anual con marca del cambio de esquema, comparación enero–agosto, lesividad ausente por año y por rol/sexo/edad/vehículo. Usa Plotly.js desde CDN.
- `accidentes_por_anio.csv`: accidentes agrupados por expediente, cobertura de fechas y filas por accidente.
- `accidentes_enero_agosto.csv`: ventana temporal común por año.
- `resumen_comparacion_periodos.csv`: resumen de años completos 2010–2018 y 2019–2025.
- `ausencia_lesividad_por_anio.csv`: ausencia por fila y por accidente agrupado por expediente.
- `ausencia_lesividad_por_grupo.csv`: ausencia por rol, sexo, edad, vehículo, meteorología y alcohol.
- `metadatos_analisis.json`: parámetros, fuente y hash.
- Código reproducible: `src/analisis_temporal_lesividad.py`.
- Entorno ejecutado para las visualizaciones: Python 3.13.6, pandas 2.2.3 y Plotly 6.7.0.

## Límites

Los registros no incluyen un denominador de exposición al tráfico; son recuentos, no tasas de riesgo. La estructura cambia en 2019 y la cobertura de 2026 termina el 31 de agosto. Varios registros pueden pertenecer al mismo accidente y las personas dentro de un mismo accidente no son observaciones independientes. Los datos antiguos y nuevos de lesividad requieren un diccionario de equivalencias antes de analizarlos conjuntamente. No se aplicaron pruebas de significación ni se hicieron inferencias causales.
