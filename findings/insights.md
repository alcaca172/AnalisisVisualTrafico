# Registro de hallazgos
Usar `templates/insight_template.md` para cada nuevo hallazgo. No borrar ni reemplazar registros previos sin anotación.

**No hay hallazgos validados inicialmente.**

## Hallazgos registrados

### INS-001 — Perfilado inicial del archivo combinado de accidentes
- **Fecha:** 2026-10-29
- **Pregunta / hipótesis:** Perfil inicial solicitado; sin hipótesis sustantiva contrastada.
- **Dataset, versión y unidad de análisis:** `data/accidentes_combinados.csv`, SHA-256 `85ab3b19e0707c3460c410671651615a5876a0c68e6b5518735566df97dadaf0`; 608.637 filas × 48 columnas. Unidad heredada de archivos de accidente-persona / registros anteriores; requiere armonización.
- **Procedimiento, filtros y variables:** Lectura con pandas, separador `;`, UTF-8 BOM. Separación del esquema anterior y detallado mediante campos de fecha y `archivo_origen`; nulos calculados dentro del esquema; IQR 1,5× para coordenadas y tres variantes del recuento de víctimas.
- **Evidencia numérica:** 252.998 filas en 9 ficheros del esquema anterior y 355.639 en 8 del esquema detallado. Nulos intra-esquema destacados: `positiva_droga` 354.485 (99,676%); `lesividad` y `cod_lesividad` 159.867 (44,952%); `estado_meteorológico` 39.692 (11,161%). Coordenadas: 64 ausentes y 6 valores `#¡VALOR!` por eje; 5 filas tienen ambas coordenadas iguales a 0. Banderas IQR: X 9.497 (2,671%), Y 174 (0,049%); recuentos de víctimas tienen colas superiores con máximos 16-22 según variante.
- **Visualización:** `reports/perfilado_inicial/ausencias_por_esquema.svg`; tablas `perfil_variables.csv` y `atipicos_iqr.csv`; código `src/perfilado_inicial.py`.
- **Resultado observado:** Hay dos esquemas heterogéneos y la ausencia global mezcla huecos estructurales con nulos reales. Los valores fuera de IQR incluyen posibles coordenadas periféricas y recuentos altos; no se clasifican automáticamente como errores.
- **Interpretación, sin confundir causalidad:** El perfilado identifica campos que requieren validación antes de análisis espacial o de gravedad; no demuestra que los registros extremos sean inválidos.
- **Limitaciones / explicación alternativa:** No se validaron contra un diccionario fuente completo, límites geográficos oficiales ni documentación semántica de cada variante. Los 0/0 y `#¡VALOR!` son candidatos de incidencia. Las variantes del campo de víctimas pueden tener semánticas/formatos distintos. Los originales de `data/accidentes/` ya no aparecen en el espacio de trabajo en esta revisión; la síntesis se ejecutó sobre el combinado.
- **Estado:** Ejecutado
- **Revisión del estudiante:** Pendiente

### INS-003 — Asociaciones descriptivas entre variables personales y lesividad
- **Fecha:** 2026-10-29
- **Pregunta / hipótesis:** ¿Cómo se distribuyen las categorías de lesividad dentro de grupos de vehículo, rol, edad, sexo, resultado de alcohol y meteorología?
- **Dataset, versión y unidad de análisis:** `data/accidentes_combinados.csv`, SHA-256 `85ab3b19e0707c3460c410671651615a5876a0c68e6b5518735566df97dadaf0`; esquema detallado, 355.639 filas de personas/implicaciones según la descripción del equipo.
- **Procedimiento, filtros y variables:** Cruces por pares con `lesividad`; casos completos por par; porcentajes por fila/grupo con recuentos en el hover. Vehículos limitados a 12 categorías con mayor N; meteorología limitada a categorías con N≥500. Sin prueba de significación ni ajuste por covariables.
- **Evidencia numérica:** `lesividad` ausente en 159.867/355.639 filas (44,952%). Filas completas por par: vehículo 195.498 (192.923 graficadas tras limitar categorías); tipo_persona, edad, sexo y alcohol 195.772; meteorología 190.655 (190.496 graficadas). En los casos completos, ingreso >24 h: peatones 1.232/11.144 (11,055%), motocicleta >125cc 936/12.299 (7,610%), mayores de 74 años 331/5.534 (5,981%); alcohol S 128/5.303 (2,414%) vs N 3.802/190.469 (1,996%); meteorología nublada 323/13.464 (2,399%) vs despejado 3.318/159.213 (2,084%). Fallecido 24 h: peatones 96/11.144 (0,862%); mayores de 74 años 46/5.534 (0,831%).
- **Visualización:** `reports/relaciones_variables/relaciones_lesividad_plotly.html`; tablas `tablas_cruzadas_lesividad.csv` y `resumen_relaciones.csv`; código `src/analizar_relaciones.py`.
- **Resultado observado:** Las proporciones descriptivas de categorías de lesividad difieren entre algunos grupos. Las diferencias no son tasas de riesgo ni estimaciones ajustadas; las filas se ponderan como registros de personas.
- **Interpretación, sin confundir causalidad:** Los patrones observados sirven para orientar validaciones o análisis posteriores, no para atribuir efecto causal a edad, vehículo, alcohol o meteorología.
- **Limitaciones / explicación alternativa:** Casi 45% de `lesividad` falta; los casos completos pueden estar seleccionados. Los factores meteorológicos no tienen denominadores de exposición y tienen ausencias. Personas del mismo accidente pueden no ser observaciones independientes. Las categorías de edad/sexo desconocidas se conservaron. Para vehículos se excluyeron categorías fuera del top 12; para meteorología se excluyeron categorías con menos de 500 casos completos. `positiva_droga` no se cruza: los valores observados son solo 1 y el resto ausente.
- **Estado:** Ejecutado
- **Revisión del estudiante:** Pendiente

### INS-004 — Recuento temporal alrededor del cambio de esquema
- **Fecha:** 2026-11-02
- **Pregunta / hipótesis:** ¿Cómo varían los accidentes registrados entre 2010–2018 y 2019 en adelante, coincidiendo con el cambio de formato?
- **Dataset, versión y unidad de análisis:** `data/accidentes_combinados.csv`, SHA-256 `85ab3b19e0707c3460c410671651615a5876a0c68e6b5518735566df97dadaf0`; filas persona agrupadas por clave-año (`Nº PARTE` en 2010–2018, `num_expediente` desde 2019). Cada grupo con la misma clave se cuenta como un accidente.
- **Procedimiento, filtros y variables:** Fechas 2010-01-01 a 2026-08-31; claves de expediente sin espacios externos; control de claves vacías, fechas inválidas y expedientes asignados a varias fechas en un año; recuento anual de accidentes agrupados por expediente; ventana comparable enero–agosto; 2026 marcado parcial. Resumen de periodos completos 2010–2018 y 2019–2025.
- **Evidencia numérica:** 2010–2018: media anual 9.646,3; mediana 9.564; rango 8.960–10.678. 2019–2025: media 19.618,3; mediana 20.672; rango 14.172–21.934; diferencia descriptiva de medias +103,4 %. Recuento 2018 10.678 y 2019 21.934; 2020 14.172; 2025 21.688. Enero–agosto: 6.901 (2018), 14.018 (2019), 13.685 (2025) y 14.388 (2026).
- **Visualización:** `reports/temporal_lesividad/evolucion_y_lesividad_plotly.html`; tablas `accidentes_por_anio.csv`, `accidentes_enero_agosto.csv` y `resumen_comparacion_periodos.csv`; código `src/analisis_temporal_lesividad.py`.
- **Resultado observado:** El número de accidentes agrupados por la clave de expediente registrada es mayor desde 2019 en la serie disponible; la subida coincide con el cambio de esquema. La ventana enero–agosto de 2026 también supera a la misma ventana de 2025 en los registros recibidos.
- **Interpretación, sin confundir causalidad:** El análisis no distingue un cambio real de accidentalidad de cambios de cobertura, captura, fuente o definición. Los recuentos no son tasas ni estimaciones de riesgo.
- **Limitaciones / explicación alternativa:** Falta exposición al tráfico; las claves y esquemas de ambos periodos no tienen equivalencia semántica verificada (`Nº PARTE` frente a `num_expediente`); los registros son filas de personas agrupadas por la clave disponible; 2026 cubre hasta agosto; no se aplicó prueba de significación.
- **Estado:** Ejecutado
- **Revisión del estudiante:** Pendiente

### INS-005 — La ausencia de lesividad varía por año y subgrupo en el esquema detallado
- **Fecha:** 2026-11-02
- **Pregunta / hipótesis:** ¿Se distribuyen uniformemente los valores vacíos de `lesividad` entre años y grupos registrados?
- **Dataset, versión y unidad de análisis:** Esquema detallado de `data/accidentes_combinados.csv`, 355.639 filas persona (2019–2026-08-31); mismo hash de fuente que INS-004.
- **Procedimiento, filtros y variables:** Valor vacío definido como cadena vacía o nulo; porcentaje calculado dentro de cada grupo; se incluyen tamaños de muestra y claves distintas. Campos por grupo: `tipo_persona`, `sexo`, `rango_edad`, `tipo_vehiculo`, `estado_meteorológico`, `positiva_alcohol`. Medida adicional de accidentes con alguna/todas las filas sin lesividad.
- **Evidencia numérica:** 159.867/355.639 vacías (44,952%). Por año: mínimo 42,02% (2019), máximo 47,07% (2022), 44,05% (2026 parcial). Conductores 139.398/286.816 (48,60%); pasajeros 19.581/56.789 (34,48%); peatones 885/12.029 (7,36%). Edad desconocida: 38.125/38.928 (97,94%); sexo desconocido: 37.337/37.950 (98,38%).
- **Visualización:** `reports/temporal_lesividad/evolucion_y_lesividad_plotly.html`; `ausencia_lesividad_por_anio.csv` y `ausencia_lesividad_por_grupo.csv`; código `src/analisis_temporal_lesividad.py`.
- **Resultado observado:** La falta de lesividad no es homogénea por rol y covaría fuertemente con los grupos de edad/sexo desconocidos. Los registros completos son un subconjunto seleccionado.
- **Interpretación, sin confundir causalidad:** Los patrones sugieren sesgo de selección potencial en análisis que requieren lesividad completa; no identifican el mecanismo ni el motivo del dato ausente.
- **Limitaciones / explicación alternativa:** El esquema antiguo usa `LESIVIDAD` con códigos y la categoría explícita `NO ASIGNADA`; no se combinó con vacíos del campo moderno. Categorías pequeñas tienen porcentajes inestables. Personas de un accidente están agrupadas y no son independientes.
- **Estado:** Ejecutado
- **Revisión del estudiante:** Pendiente

### INS-006 — Integración de datos de paneles
- **Fecha:** 2026-11-02
- **Pregunta / hipótesis:** ¿Pueden consolidarse ubicaciones de paneles y sus detalles/mensajes en un único CSV?
- **Fuentes y granularidad:** `data/paneles_ubicacion.csv` (83 ubicaciones) y `data/paneles_informacion_detalles.xml` (dispositivos, fases, símbolos y líneas); unión por `nombre` del CSV con `VMS_ID` del XML.
- **Procedimiento:** Unión izquierda desde ubicaciones; una fila por ubicación y fase/mensaje alternativo; las 10 ubicaciones sin fase XML se conservan con campos de fase vacíos; se concatenan líneas/símbolos de la misma fase.
- **Evidencia numérica:** 73 coincidencias exactas de 83 ubicaciones; 10 ubicaciones sin detalle XML; ningún dispositivo XML sin ubicación; 110 fases; CSV de salida con 120 filas. Se conservaron 320 líneas de texto y se registraron 7 líneas XML sin texto (en `lineas_sin_texto`).
- **Salida y código:** `data/paneles_informacion_combinados.csv`; `src/integrar_paneles_calendario.py`.
- **Resultado observado:** Se consolidan las coordenadas y los detalles estáticos, incluyendo mensajes alternativos por fase.
- **Limitaciones:** El XML no aporta fecha/hora de vigencia de los mensajes; no permite establecer qué mensaje estaba activo cuando ocurrió cada accidente. Diez ubicaciones no tienen detalle y siete líneas carecen de texto. Proximidad no implica efecto preventivo.
- **Estado:** Ejecutado
- **Revisión del estudiante:** Pendiente

### INS-007 — Enriquecimiento de copia del dataset con calendario laboral
- **Fecha:** 2026-11-02
- **Pregunta / hipótesis:** ¿Puede derivarse una bandera de festivo para cada fecha de accidente a partir del calendario disponible?
- **Fuentes y granularidad:** `data/accidentes_combinados.csv` (608.637 filas) y `data/300082-1-calendario_laboral-csv.csv` (fechas diarias del 2013-01-01 al 2027-12-31); unión por fecha normalizada.
- **Procedimiento:** Se conservan todos los campos de accidentes y se añade `es_festivo` (Sí para categoría explícita `festivo`, No para categorías clasificadas distintas, nulo sin cobertura) y `tipo_dia_calendario` (categoría original: laborable, festivo, sábado o domingo). La fuente combinada original no se sobrescribió.
- **Evidencia numérica:** 527.647/608.637 filas con fecha clasificada; 14.176 festivos, 513.471 no festivos clasificados y 80.990 sin clasificación. Estos últimos corresponden a 2010–2012 (80.902 filas) y al 2016-02-29 (88 filas); el calendario omite ese día bisiesto.
- **Salida y código:** `data/accidentes_combinados_calendario.csv`; `src/integrar_paneles_calendario.py`.
- **Interpretación y limitaciones:** `domingo` y `sábado` se mantienen como categorías distintas y no se marcaron como festivo. No se imputó el hueco de cobertura ni se asumió que categorías no etiquetadas fueran festivos.
- **Estado:** Ejecutado
- **Revisión del estudiante:** Pendiente

### INS-008 — Recuentos diarios por tipo de día del calendario
- **Fecha:** 2026-11-02
- **Pregunta / hipótesis:** ¿Difiere el número medio de accidentes registrados por tipo de día, al considerar cuántos días de cada tipo hay?
- **Dataset, versión y unidad de análisis:** `data/accidentes_combinados_calendario.csv` (608.637 filas) más el calendario original, SHA-256 del accidente enriquecido `d61c1412c3128c929c3fc5c43103338560f4a9b7f4e4820138b4af34bc34eb0b`, calendario `160e05dd8a095e8e09c931af0befd071cdc72cc97fe89868d21aced11ef2c3ec`. Unidad: accidente definido como todas las filas con la misma clave de expediente en una fecha, no cada fila de persona.
- **Procedimiento, filtros y variables:** Categorías diarias `laborable`, `festivo`, `sabado`, `domingo`; cobertura analizada 2013-01-01–2026-08-31; media calculada como suma de accidentes agrupados por expediente / días calendario disponibles de esa categoría, con fechas sin accidentes como cero. Falta el 2016-02-29; no se imputó.
- **Evidencia numérica:** Medias de accidentes agrupados por expediente por día, 2013–2018: laborable 30,85 (45.940/1.489 días), festivo 16,47 (1.466/89), sábado 21,38 (6.521/305), domingo 18,64 (5.724/307). En 2019–2025: laborable 58,10 (101.207/1.742), festivo 37,40 (3.665/98), sábado 48,51 (17.074/352), domingo 42,14 (15.382/365). En 2026 ene–ago: 64,48 laborables, 37,25 festivos, 50,82 sábados y 47,00 domingos.
- **Visualización:** `reports/calendario_comparabilidad/prop005_prop006_plotly.html`; tablas `resumen_tipo_dia.csv`, `accidentes_por_anio_y_tipo_dia.csv`, `accidentes_por_mes_y_tipo_dia.csv`; código `src/analizar_tipo_dia_y_comparabilidad.py`.
- **Resultado observado:** En cada periodo se registran más accidentes diarios agrupados por expediente en laborables que en las otras categorías. En los días calendario representados hubo al menos un accidente registrado.
- **Interpretación y limitaciones:** Es una diferencia de recuentos, no riesgo por viaje/conductor ni efecto del calendario; no se dispone de exposición de tráfico. La fuente no tiene clasificación del 29-02-2016 y empieza en 2013. La diferencia entre periodos coincide además con el cambio de esquema observado en INS-009.
- **Estado:** Ejecutado
- **Revisión del estudiante:** Pendiente

### INS-009 — La diferencia de recuentos en 2019 no se puede separar de los cambios de esquema
- **Fecha:** 2026-11-02
- **Pregunta / hipótesis:** ¿Puede atribuirse el aumento de accidentes agrupados por expediente desde 2019 a una tendencia real, y descartarse un efecto del cambio de formato/captura?
- **Dataset, versión y unidad de análisis:** `data/accidentes_combinados.csv`, 608.637 filas, hash base documentado en INS-004; todas las filas de una misma clave (`Nº PARTE` en 2010–2018, `num_expediente` en 2019–2026-08-31) se agrupan como un accidente.
- **Procedimiento, filtros y variables:** Comparación de años completos 2010–2018 y 2019–2025; recuentos de filas persona, accidentes agrupados por expediente, filas por accidente, fechas con registros, fuentes/año y composición armonizada de `TIPO PERSONA`/`tipo_persona`. Serie mensual dividida por esquema y normalizada por días calendario del mes.
- **Evidencia numérica:** Media anual de accidentes agrupados 9.646 vs 19.618 (+103,4%); filas persona 28.111 vs 46.045 (+63,8%); filas por accidente 2,92 vs 2,34 (−19,7%). De 2018 a 2019, accidentes 10.678→21.934 (+105,4%), filas persona 30.122→51.811 (+72,0%), filas por accidente 2,82→2,36. El campo antiguo contiene 31.666 filas `TESTIGO` (12,52% de sus filas); no hay categoría equivalente explícita en el nuevo. Conductores: 62,74% de filas pre-2019 frente a 80,59% en 2019–2025.
- **Visualización:** `reports/calendario_comparabilidad/prop005_prop006_plotly.html`; tablas `auditoria_anual_comparabilidad.csv`, `resumen_periodos_comparabilidad.csv`, `accidentes_por_mes.csv` y `composicion_tipo_persona.csv`; código `src/analizar_tipo_dia_y_comparabilidad.py`.
- **Resultado observado:** El aumento de accidentes agrupados por expediente es mayor que el de filas persona y la relación filas/accidente cae; también cambia la composición de tipos de persona. El salto temporal coincide con la transición de nombre de clave, esquema y campos/categorías.
- **Interpretación, sin confundir causalidad:** Los datos no permiten asegurar que el salto sea una tendencia real ni descartar una discontinuidad de captura/definición. La pregunta queda no evaluable sin diccionario de equivalencias, procedencia/cobertura comparables o periodo de solapamiento.
- **Limitaciones:** Un accidente registrado en cada fecha no demuestra completitud de captura. La presencia de testigos en un esquema y no en el otro puede reflejar cobertura o definición; no explica por sí sola la diferencia observada en accidentes agrupados. No hay denominador de exposición, ni prueba de significación o inferencia causal.
- **Estado:** Ejecutado; atribución de tendencia **no evaluable**
- **Revisión del estudiante:** Pendiente

### INS-010 — Distribución de lesividad con faltantes relevantes en el esquema moderno
- **Fecha:** 2026-11-02
- **Pregunta / hipótesis:** ¿Qué categorías de lesividad se registran por persona y cómo se representan a nivel de accidente?
- **Dataset, unidad y fuente:** `data/accidentes_combinados.csv`, SHA-256 `85ab3b19e0707c3460c410671651615a5876a0c68e6b5518735566df97dadaf0`; esquema moderno 2019–2026-08-31, 355.639 filas-persona. Accidente = filas con la misma clave de expediente y año.
- **Procedimiento:** Distribución por categoría y porcentaje dentro de tipo de persona; conteo no excluyente de accidentes con al menos una persona en cada categoría. No se derivó una etiqueta de gravedad.
- **Evidencia:** 159.867/355.639 filas con `lesividad` ausente (44,95%). Conductores: 48,60% ausente; pasajeros: 34,48%; peatones: 7,36%. “Ingreso superior a 24 horas”: 3.930 filas (1,11%); “Fallecido 24 horas”: 219 filas (0,062%). 76.224/151.678 accidentes modernos tienen al menos una fila sin lesividad (50,24%).
- **Visualizaciones y artefactos:** `reports/lesividad_horaria_mapa/lesividad_plotly.html`; tablas `lesividad_por_categoria_persona.csv`, `lesividad_por_rol.csv`, `accidentes_con_personas_por_lesividad.csv`; código `src/exploraciones_lesividad_horaria_mapa.py`.
- **Interpretación y limitaciones:** La distribución describe registros disponibles y no estima riesgo poblacional. Las categorías por accidente se solapan porque varias personas pueden tener distintas lesiones. La ausencia diferencial puede sesgar análisis de casos completos. “Grave” no se definió y el esquema histórico no se armonizó.
- **Estado:** Ejecutado
- **Revisión del estudiante:** Pendiente

### INS-011 — Perfil descriptivo de accidentes por hora y día de semana
- **Fecha:** 2026-11-02
- **Pregunta / hipótesis:** ¿Cómo se distribuyen los accidentes agrupados por expediente según día de semana y franja horaria?
- **Dataset y unidad:** `data/accidentes_combinados.csv`, hash indicado en INS-010; expediente-año contado una vez. Claves sin vacío y fechas válidas; ninguna clave aparece en más de un año.
- **Procedimiento:** Día de semana derivado de fecha; hora inicial desde `RANGO HORARIO` en 2010–2018 y `hora` desde 2019; promedios diarios por cada combinación día/hora. Los dos esquemas se muestran separados.
- **Evidencia:** 86.817 accidentes con hora en 2010–2018; mayor media en viernes 14:00–14:59: 1.265/470 viernes = 2,69. En 2019–2026 parcial: 151.716; mayor media en viernes 15:00–15:59: 1.947/400 viernes = 4,87. Cero accidentes sin hora y cero expedientes con varias horas observadas.
- **Visualización y código:** `reports/lesividad_horaria_mapa/patron_horario_semanal_plotly.html`; `accidentes_por_dia_semana_hora.csv`; `src/exploraciones_lesividad_horaria_mapa.py`.
- **Interpretación y límites:** Son recuentos medios por día calendario, no tasas de exposición ni evidencia de causalidad. La franja histórica y la hora moderna proceden de campos distintos; el periodo moderno incluye 2026 parcial y el cambio de formato impide atribuir diferencias a tendencia real.
- **Estado:** Ejecutado
- **Revisión del estudiante:** Pendiente

### INS-012 — Distribución espacial descriptiva respecto a paneles informativos
- **Fecha:** 2026-11-02
- **Pregunta / hipótesis:** ¿Qué concentración de accidentes registrados se observa cerca de las ubicaciones de paneles y qué información está configurada en ellos?
- **Fuentes y unidad:** `data/accidentes_combinados.csv` (hash en INS-010) y `data/paneles_informacion_combinados.csv`, SHA-256 `6a516796c2966e4526fc7cab2b5a41121c849cdae2fb6186554a811cba4d7758`. Solo esquema moderno: no hay coordenadas utilizables en el histórico. Accidente = expediente-año.
- **Procedimiento y validación espacial:** Coordenadas del accidente agrupadas por expediente-año y sumadas en celdas UTM 300×300 m; paneles deduplicados a 83 ubicaciones y sus fases/textos presentados en hover. Conversión inversa de UTM zona 30N contrastada con longitud/latitud emparejadas del fichero de paneles (error mediano 0,00016 m; máximo 0,00023 m). Distancia euclídea en UTM al panel más cercano.
- **Evidencia:** 151.676 accidentes con coordenadas válidas en el mapa, en 3.207 celdas; 75 filas modernas sin coordenada válida y dos grupos accidente sin punto espacial. Distancia mediana a panel: 1.191 m; P90: 2.997 m; 12.670 (8,35%) a menos de 250 m. Umbral 250 m y bandas son resúmenes exploratorios, no radio de influencia validado.
- **Visualización y artefactos:** `reports/lesividad_horaria_mapa/mapa_accidentes_paneles_plotly.html`; celdas `densidad_espacial_celdas_300m.csv`; resumen de distancias `accidentes_por_distancia_a_panel.csv`; código `src/exploraciones_lesividad_horaria_mapa.py`.
- **Interpretación y limitaciones:** Muestra coincidencia espacial descriptiva, no demuestra que un panel ayude, distraiga o cause accidentes. Los mensajes del fichero son configuraciones/fases sin fecha-hora de vigencia; faltan exposición del tráfico, periodo temporal compatible, control de ubicación y grupo de comparación. El mapa cubre 2019–2026-08-31, no toda la serie.
- **Estado:** Exploración espacial ejecutada; efecto de panel no evaluable
- **Revisión del estudiante:** Pendiente

### INS-013 — Lesividad ausente se asocia descriptivamente con el rol, pero no equivale a “no víctima”
- **Fecha:** 2026-11-03
- **Pregunta / hipótesis:** ¿Los vacíos de `lesividad` corresponden a personas que no son víctimas o a un rol distinto?
- **Dataset y granularidad:** `data/accidentes_combinados.csv`, hash `85ab3b19e0707c3460c410671651615a5876a0c68e6b5518735566df97dadaf0`; esquema moderno, 355.639 filas-persona y 151.678 accidentes agrupados por expediente-año.
- **Variables y método:** Cruce descriptivo de ausencia de `lesividad` con `tipo_persona`, por fila-persona y por accidente-rol; comparación con categoría explícita “Sin asistencia sanitaria”. No se imputó ni se eliminó la variable. No se aplicó prueba que trate personas del mismo accidente como independientes.
- **Evidencia por persona:** Conductores: 139.398/286.816 vacías (48,60%); pasajeros: 19.581/56.789 (34,48%); peatones: 885/12.029 (7,36%). Solo 3 filas tienen `tipo_persona` “Sin dato” (las 3 con lesividad vacía), frente a 159.867 vacíos de lesividad (3/159.867 = 0,0019%). “Sin asistencia sanitaria” figura explícitamente en 111.366 filas (31,31%).
- **Evidencia por accidente-rol:** Conductor: 74.582/151.710 accidentes con ese rol tienen al menos una fila de conductor sin lesividad (49,16%); pasajero: 13.100/35.896 (36,49%); peatón: 832/11.041 (7,54%).
- **Evidencia temporal:** La ausencia por persona va de 42,02% (2019) a 47,07% (2022); 2026 parcial, 44,05% (INS-005).
- **Artefactos:** `reports/lesividad_horaria_mapa/README.md`; `lesividad_por_rol.csv`; `ausencia_lesividad_por_rol_accidente.csv`; código `src/exploraciones_lesividad_horaria_mapa.py`.
- **Interpretación y límites:** La asociación con rol es descriptiva; no establece causalidad ni explica la razón del vacío. `tipo_persona` no contiene etiqueta de víctima/no víctima. Las categorías persona-rol no son independientes dentro del accidente. No se borró la columna ni se imputaron vacíos.
- **Estado:** Ejecutado descriptivo; causa de ausencia no evaluable
- **Revisión del estudiante:** Pendiente

### INS-014 — Volumen descriptivo de accidentes por tramo de carretera y paneles
- **Fecha:** 2026-11-03
- **Pregunta:** ¿Cómo se distribuyen los accidentes geocodificados sobre la red vial y dónde están los paneles informativos?
- **Fuentes y unidad:** Accidentes modernos de `data/accidentes_combinados.csv` (hash en INS-010), paneles consolidados (hash en INS-012) y extracto de calles Geofabrik/OpenStreetMap Madrid 2026-11-01, ODbL 1.0. Accidente = expediente-año; red vial segmentada en tramos nominales de 100 m.
- **Método:** Reproyección de la red vial WGS84/UTM zona 30N; punto de accidente asociado al tramo conducible más cercano, solo para recuento principal si la distancia es ≤30 m. Se presentan vías principales como contexto, tramos con accidentes por rangos de conteo y paneles con símbolo cian. Prueba descriptiva de tolerancia a 15/30/50 m.
- **Evidencia:** 151.676 accidentes con coordenadas; 150.616 (99,30%) asignados a ≤30 m; distancia mediana 2,08 m, P90 5,81 m; 1.060 sin asignación dentro del umbral. Asignación: 98,40% ≤15 m y 99,64% ≤50 m. 40.834 tramos con al menos un accidente; 555 tramos superan 20 accidentes. Se representaron 83 paneles.
- **Visualización/artefactos:** `reports/lesividad_horaria_mapa/mapa_volumen_vial_paneles.html` (autónomo, sin teselas/API externa) y `mapa_volumen_vial_paneles.png`; tabla `volumen_accidentes_por_tramo_osm.csv`; código `src/mapa_volumen_vial_osm.py`; descarga `src/descargar_red_vial_osm.py`.
- **Interpretación y límites:** Es recuento histórico asignado por proximidad, no recuento por trayectoria comprobada, tasa ni riesgo. La asociación con paneles no permite evaluar ayuda/distracción: mensajes sin vigencia temporal, sin exposición al tráfico ni grupo/control comparativo. El mapa solo cubre el esquema moderno 2019–2026-08-31.
- **Estado:** Mapa y asignación vial ejecutados; efecto de panel no evaluable
- **Revisión del estudiante:** Pendiente

### INS-002 — Histogramas de campos cuantitativos
- **Fecha:** 2026-10-29
- **Pregunta / hipótesis:** ¿Cómo se distribuyen las variables numéricas disponibles? Análisis descriptivo, sin hipótesis confirmatoria.
- **Dataset, versión y unidad de análisis:** `data/accidentes_combinados.csv`, SHA-256 `85ab3b19e0707c3460c410671651615a5876a0c68e6b5518735566df97dadaf0`; 608.637 filas. Dos coordenadas del esquema detallado y tres variantes del recuento de víctimas del esquema anterior.
- **Procedimiento, filtros y variables:** Conversión numérica temporal de coordenadas; `#¡VALOR!` y celdas vacías excluidas de bins, sin imputación; ceros mantenidos. Coordenadas con 80 bins; recuentos con anchura 1. Códigos e identificadores numéricos excluidos como variables categóricas/claves.
- **Evidencia numérica:** X n=355.569, mediana 441.811, media 442.123,8; Y n=355.569, mediana 4.474.813, media 4.474.706. Cinco registros tienen ambas coordenadas a cero; hay 6 entradas `#¡VALOR!` por eje. Recuentos: `* Nº VICTIMAS` n=30.122, media 1,459, mediana 1, máximo 19; `Nº VICTIMAS * ` n=29.201, media 1,426, mediana 1, máximo 16; `Nº VICTIMAS *` n=193.675, media 1,483, mediana 1, máximo 22.
- **Visualización:** `reports/perfilado_inicial/histogramas_plotly.html`; resumen `reports/perfilado_inicial/resumen_distribuciones_numericas.csv`; código `src/histogramas_plotly.py`.
- **Resultado observado:** Los recuentos están concentrados en 1 víctima y tienen cola hacia valores mayores. Las coordenadas abarcan una distribución espacial marginal con ceros y valores extremos que requieren validar sistema y cobertura.
- **Interpretación, sin confundir causalidad:** Las formas describen filas de este conjunto, no riesgo poblacional ni distribución de accidentes únicos. Las variantes del recuento se mantienen separadas.
- **Limitaciones / explicación alternativa:** No se verificó si el recuento se repite por cada persona/fila ni se armonizaron variantes. El HTML carga Plotly.js desde CDN y requiere conexión a internet. La unidad/sistema de coordenadas sigue pendiente de confirmar.
- **Estado:** Ejecutado
- **Revisión del estudiante:** Pendiente


### INS-015 — Integración y control de calidad de IMD/ZBE; normalización de tipo de accidente
- **Fecha:** 2026-11-24
- **Evidencia de integración:** Las hojas oficiales IMD aportan 5.698 filas: 2.175 para 2019 y 3.523 para 2020, todas con valor IMD; 24 son cero y 61 claves exactas por año/vía/tramo/sentido repetidas se mantienen sin deduplicar. El máximo tabular es 161.876,67 vehículos/día. No hay geometría en los libros, por lo que no se calculó tasa ni se enlazó automáticamente con accidentes.
- **Evidencia espacial ZBE:** Se generó `data/dashboard/tramos_zbe.csv` con 162.581 segmentos OSM. Con solape >=10% se obtuvieron 1.522 cruces con geometría de viarios restringidos de Distrito Centro y 183 de Plaza Elíptica; los indicadores de borde/ordenación son variables independientes. La capa general A entregó 44+3 elementos sin geometría: clasificación desconocida en todos los segmentos.
- **Normalización:** En el derivado `data/dashboard/accidentes.csv`, `tipo_accidente` se transforma a minúsculas, se recortan/compactan espacios y `atropello` se canoniza como `atropello a persona`. Los originales no se modifican.
- **Artefactos:** `src/incorporar_trafico_y_zbe.py`; `src/preparar_datos_dashboard.py`; `data/dashboard/imd_tramos.csv`, `tramos_zbe.csv`, `restricciones_zbe.csv`, `metadatos.json`; `data/fuentes_externas/README.md`; `src/mapa_volumen_vial_osm.py`.
- **Interpretación y límites:** Es integración/QA de fuentes, no evidencia de que el tráfico o la ZBE causen accidentes. La IMD no es comparable espacialmente aún y solo cubre dos años. El resumen de legislación no sustituye permisos individuales ni valida rutas. La intersección con polígonos no siempre equivale a prohibición para todos los vehículos.
- **Estado:** Integración ejecutada; vínculo y tasas de exposición pendientes.

### INS-016 — Fuente oficial de aforos permanentes localizada; estado previo a su incorporación
- **Fecha:** 2026-12-10
- **Pregunta:** ¿Hay datos de tráfico observados que permitan contextualizar los promedios de accidentes por tipo de día?
- **Evidencia de fuente:** La ficha oficial del Ayuntamiento identifica 60 estaciones permanentes, lecturas por día/estación/sentido/hora, ubicaciones descargables, cobertura desde enero de 2018 y licencia CC BY 4.0. El catálogo consultado muestra recursos mensuales CSV.
- **Trabajo realizado:** Se preparó `src/preparar_aforos_permanentes.py` para descargar los recursos y resumirlos por fecha. La descarga de catálogo y recursos devolvió HTTP 403 desde este entorno; no se generó `aforos_permanentes_diarios.csv` ni se unió nada al dashboard.
- **Interpretación:** Es una fuente candidata de pasos de vehículos medidos, no un conteo de vehículos únicos ni cobertura de toda la red. La gráfica permanece como accidentes/día y no se reporta tasa ajustada.
- **Limitaciones:** Falta validar cobertura diaria, datos ausentes, actualización de recursos, unidad de HOR1–HOR12 y comparabilidad espacial entre accidentes y estaciones. Fuente: [ficha oficial de aforos permanentes](https://datos.madrid.es/dataset/300233-0-aforo-trafico-permanentes/information).
- **Estado en la ejecución de INS-016:** Fuente localizada; descarga/integración no evaluables entonces. La integración posterior queda registrada en INS-017.

### INS-017 — Comparación local de accidentes próximos a estaciones con pasos observados
- **Fecha:** 2026-12-10
- **Pregunta:** ¿Cambia el orden descriptivo por tipo de día al considerar los pasos de tráfico observados?
- **Datos y método:** 96 CSV mensuales agrupados en 168.799 filas estación-día (2018–2025); las dos tablas de ubicación estaban en `2018/18-noviembre.csv` y `2018/18-diciembre.csv`. El reporte espacial usa 59 estaciones con aforos y 60 posiciones publicadas. Se asignó cada accidente geocodificado al sensor disponible más cercano hasta 100 m, y se contó como máximo una vez. Se excluyeron los estación-día sin cobertura horaria completa. La comparación del dashboard usa exclusivamente 2019–2025 (2.557 días).
- **Cobertura espacial de accidentes:** 3.593 de 137.295 accidentes geocodificados de 2019–2025 quedaron a ≤100 m (2,62%; mediana distancia 68,64 m). Hay una cobertura espacial minoritaria, concentrada cerca de los sensores.
- **Resultados por tipo de día:**

| Tipo de día | Días | Accidentes cercanos | Media cercana por día | Pasos detectados | Accidentes cercanos / 100.000 pasos |
|---|---:|---:|---:|---:|---:|
| Laborable | 1.742 | 2.573 | 1,477 | 3.666.635.782 | 0,0702 |
| Sábado | 352 | 489 | 1,389 | 582.904.144 | 0,0839 |
| Domingo | 365 | 435 | 1,192 | 534.644.056 | 0,0814 |
| Festivo | 98 | 96 | 0,980 | 130.730.355 | 0,0734 |

- **Interpretación:** el orden por media bruta cercana (laborable, sábado, domingo, festivo) difiere del orden por pasos (sábado, domingo, festivo, laborable). Es una diferencia descriptiva en la pequeña subpoblación junto a estaciones; no prueba que el tráfico cause o prevenga accidentes, ni estima el riesgo de toda Madrid.
- **Limitaciones:** el radio de 100 m es una regla analítica explícita que requiere sensibilidad; algunas ubicaciones fuera del radio quedan excluidas; pasos de detector no son vehículos únicos; el gráfico solo hereda el filtro de años; el parte anual IMD 2019–2020 sigue sin unión espacial y no participa en el cálculo.
- **Artefactos:** `src/preparar_aforos_permanentes.py`; `data/dashboard/aforos_estacion_dia.csv`; `data/dashboard/accidentes_estacion_100m.csv`; `data/dashboard/aforos_permanentes_metadatos.json`; `src/dashboard_app.py`.
- **Fuente:** [ficha oficial de aforos permanentes del Ayuntamiento de Madrid](https://datos.madrid.es/dataset/300233-0-aforo-trafico-permanentes/information).
- **Estado:** Integración y cálculo ejecutados; requiere revisión del estudiante y análisis de sensibilidad antes de una conclusión general.
