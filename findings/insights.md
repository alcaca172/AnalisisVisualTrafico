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

### INS-018 — Perfil de categorías en accidentes próximos a estaciones
- **Fecha:** 2026-12-10
- **Población y método:** Accidentes de 2019–2025 asignados a su estación de aforo disponible más cercana dentro de 100 m. La muestra contiene 3.593 accidentes; cada accidente se cuenta una vez en tipo y clima. En vehículos se cuentan accidentes con al menos un registro de la categoría, por lo que las categorías se solapan.
- **Evidencia:** 12 categorías de tipo de accidente, 28 de vehículo y 7 de meteorología (incluida la categoría “Sin dato”). El tipo más frecuente fue **Colisión fronto-lateral** (778 accidentes); **Turismo** apareció en 2.722 accidentes; **Despejado** fue el estado registrado más frecuente (2.622). Hubo 424 accidentes sin estado meteorológico.
- **Evolución anual fija (accidentes registrados):**

| Año | Accidentes |
|---:|---:|
| 2019 | 21.934 |
| 2020 | 14.172 |
| 2021 | 17.952 |
| 2022 | 20.212 |
| 2023 | 20.672 |
| 2024 | 20.698 |
| 2025 | 21.688 |

- **Visualizaciones:** línea anual fija 2019–2025; resumen de categorías locales máximas; barras de tipo, vehículo y clima para el subconjunto cercano a estaciones; mapa de calor día de semana × hora a ancho completo. La media municipal por tipo de día y las barras generales de vehículo/clima se retiraron.
- **Interpretación y límites:** Turismo y “Despejado” encabezan sus distribuciones locales observadas, no tasas de riesgo ni porcentajes de vehículos circulantes. La población cercana representa solo 2,62% de los accidentes geocodificados 2019–2025; no generalizar a toda Madrid. El estado meteorológico faltante debe mantenerse visible. El filtro anual limita mapa y vistas locales; la línea mantiene las etiquetas de 2019–2025 y responde a los otros filtros.
- **Artefactos:** `src/dashboard_app.py`; `src/assistant_text2sql.py`; `assets/dashboard/dashboard.css`; tablas `data/dashboard/accidentes_estacion_100m.csv` y `aforos_estacion_dia.csv`.
- **Estado:** Descriptivo calculado y visualizado; pendiente revisión del estudiante.

### INS-019 — Evolución anual y categorías máximas en la cobertura histórica
- **Fecha:** 2026-12-10
- **Método:** Conteo de expedientes únicos por año, 2010–2025; resumen independiente de filtros. Categoría de accidente y tipo de vehículo cubren 2010–2025; el estado meteorológico solo tiene cobertura moderna y se resume en 2019–2025. El filtro espacial y las vistas por estación permanecen acotados a 2019–2025.
- **Evolución anual:**

| Año | Accidentes |
|---:|---:|
| 2010 | 8.960 |
| 2011 | 9.084 |
| 2012 | 9.091 |
| 2013 | 9.131 |
| 2014 | 9.564 |
| 2015 | 9.711 |
| 2016 | 10.189 |
| 2017 | 10.409 |
| 2018 | 10.678 |
| 2019 | 21.934 |
| 2020 | 14.172 |
| 2021 | 17.952 |
| 2022 | 20.212 |
| 2023 | 20.672 |
| 2024 | 20.698 |
| 2025 | 21.688 |

- **Categorías máximas:** Colisión doble, 48.001 accidentes en 2010–2025; Turismo, presente en 176.542 accidentes (categorías de vehículo pueden solaparse); Despejado, 100.849 accidentes con clima registrado en 2019–2025.
- **Aclaración de intensidad:** las barras locales de tipo, vehículo y clima siguen mostrando recuentos en accidentes a ≤100 m de estaciones; proximidad no significa normalización por aforo. El gráfico por tipo de día sí usa pasos totales por 100.000, pero no separa clases vehiculares ni clima. Una tasa Turismo-specific requiere aforo por tipo de vehículo; una tasa meteorológica requiere volumen de tráfico clasificado por tiempo/clima.
- **Límites:** 2019 marca un cambio de formato y los totales anteriores/posteriores deben compararse con cautela. Los valores meteorológicos solo abarcan 2019–2025. No se eliminan datos fuente.
- **Artefactos:** `src/dashboard_app.py`; `src/assistant_text2sql.py`; `data/dashboard/README.md`.
- **Estado:** Visualización y alcance corregidos; cifras comprobadas con DuckDB.


### INS-020 — Categorías locales expresadas por pasos totales observados
- **Fecha:** 2026-12-10
- **Pregunta:** ¿Podemos dividir los gráficos locales de tipo y vehículo por intensidad de tráfico y hacer una tasa equivalente por meteorología?
- **Datos y método:** Accidentes a ≤100 m de la estación más cercana en 2019–2025; numerador distinto por categoría y denominador común igual a la suma de `aforo_pasajes` en todas las filas estación-día con cobertura horaria completa. Se expresa cada categoría por 100.000 pasos. La visualización responde al filtro de años; no hereda filtros categóricos/territoriales que no tienen un denominador equivalente.
- **Evidencia:** 4.914.914.337 pasos totales en el denominador y 3.593 accidentes próximos. Tasa agregada: 0,0731 accidentes por 100.000 pasos. Para tipo, los cinco recuentos/tasas superiores son: colisión fronto-lateral 778 (0,01583); alcance 766 (0,01559); colisión lateral 693 (0,01410); caída 434 (0,00883); choque contra obstáculo fijo 391 (0,00796). Para vehículo: turismo 2.722 (0,05538); motocicleta hasta 125cc 702 (0,01428); motocicleta >125cc 459 (0,00934); furgoneta 379 (0,00771); autobús 236 (0,00480). Las tasas son por 100.000 pasos totales.
- **Interpretación:** La división permite comparar la frecuencia registrada de accidentes cercanos frente al volumen total detectado en el periodo; dado que cada gráfica usa el mismo denominador, el orden de categorías no cambia respecto a los recuentos. En vehículo no mide accidentes por vehículo de esa clase: los tipos de vehículo se solapan y el aforo no separa clases.
- **Meteorología:** No se calculó tasa. Los sensores no registran estado meteorológico y las observaciones meteorológicas de accidentes no clasifican los pasos en periodos sin accidentes; usar el total de pasos como denominador por clima produciría una tasa condicionada inválida. El gráfico conserva recuentos locales e incluye “Sin dato”.
- **Alcance y limitaciones:** Solo el 2,62% de los accidentes geocodificados 2019–2025 quedó a ≤100 m de una estación (3.593/137.295). El numerador se concentra junto a sensores y el denominador agrega pasos de todas las estaciones con cobertura diaria completa; no representa riesgo de toda Madrid ni demuestra causalidad. No es una comparación de accidentes por clase vehicular.
- **Cambios de interfaz:** Se eliminó el panel separado por tipo de día y pasos; se integraron tasas totales en los gráficos locales de tipo y vehículo. La línea 2010–2025 mantiene los valores en hover, pero ya no los imprime sobre los puntos.
- **Artefactos:** `src/dashboard_app.py`; `src/assistant_text2sql.py`; `data/dashboard/README.md`; `context/data_dictionary.md`.
- **Estado:** Cálculo y modificación de interfaz ejecutados; pendiente revisión del estudiante.


### INS-021 — Horarios globales, comparación por calendario y alcance 2026 del mapa
- **Fecha:** 2026-12-10
- **Pregunta:** ¿Qué aporta mostrar toda la serie horaria, dividir los días por calendario y ampliar el mapa hasta 2026?
- **Datos/unidad:** `data/dashboard/accidentes.csv`, una fila por accidente; `data/dashboard/accidentes_tramos_osm.csv`; `data/dashboard/calendario.csv`. La fuente de accidentes abarca 2010-01-01–2026-08-31.
- **Distribución por categorías:** en 2010–2026 la etiqueta de tipo más numerosa es Colisión doble (48.001 accidentes) y la categoría de vehículo más implicada es Turismo (188.258 accidentes). El conteo vehicular es de accidentes con al menos un registro de la categoría, por lo que categorías diferentes se solapan. El año 2026 está incompleto.
- **Mapa y grupos:** 2026 suma 14.388 accidentes; 14.273 están enlazados a tramos. La leyenda estable se ajusta mediante partición k-means unidimensional óptima con pesos por frecuencia de tramos, usando recuentos por tramo de 2019–2026. Los intervalos obtenidos son 1–3, 4–9, 10–20, 21–44 y 45–153; la simbología usa cinco intensidades de azul. Son clases de recuento y no de riesgo.
- **Hora/día de semana:** con COUNT DISTINCT por accidente, la celda con mayor recuento de 2010–2026 es viernes a las 14:00 (3.166), seguida de viernes a las 15:00 (3.132). Los recuentos no tienen denominador de exposición horaria; 2026 llega hasta agosto y existe un cambio de formato en 2019.
- **Tipo de día y hora:** la fuente calendario clasifica, en 2013-01-01–2026-08-31, 3.398 fechas laborables, 195 festivas, 690 sábados y 707 domingos. La nueva matriz calcula accidentes por fecha clasificada para cada hora e incluye días con cero accidentes. El máximo promedio es 3,3334 accidentes por fecha laborable a las 14:00. El 2016-02-29 no aparece en calendario y queda excluido.
- **Interpretación/límites:** la matriz del calendario permite comparar perfiles horarios entre grupos con diferente número de fechas, pero no mide tráfico ni controla cambios de población/exposición. La vista global de hora conserva la variación día-de-semana. La comparación histórica cruza el cambio de esquema de 2019. Solo el mapa se restringe a 2019–2026 por coordenadas.
- **Interfaz:** se retiraron las barras de tipo/vehículo/clima a ≤100 m; la tarjeta de máximos cuenta tipo y vehículo sobre todos los años disponibles; el mapa incluye 2026; la vista temporal se divide en matriz global y matriz por calendario.
- **Artefactos:** `src/dashboard_app.py`; `src/assistant_text2sql.py`; `data/dashboard/README.md`; `context/data_dictionary.md`.
- **Estado:** consulta, agregaciones y visualizaciones ejecutadas; pendiente revisión del estudiante.


### INS-022 — Tasas horarias locales por pasos de aforo
- **Fecha:** 2026-12-10
- **Pregunta:** ¿Cambian las lecturas temporales al dividir accidentes próximos a estaciones entre tráfico de la misma franja?
- **Datos y método:** Ficheros municipales por fecha, estación, sentido y HOR1–HOR12; lectura horaria de accidente y mapa de estación más cercana. El script `src/preparar_aforos_exposicion_horaria.py` reconstruye una tabla compacta por año, día ISO, tipo de día y hora. Solo incluye estación-fechas con las 12 lecturas completas en cada sentido. La tasa de cada celda es accidentes asignados a ≤100 m / pasos de las mismas horas y grupos ×100.000. Se limita al solape de años seleccionado con 2019–2025.
- **Evidencia de exposición:** 2.112 celdas agregadas, 3.620.688 estación-horas completas y 4.914.914.337 pasos para 2019–2025. La suma reproduce el total del derivado diario. La fuente oficial define FSEN `-` como bloque 1:00–12:00 y `=` como 13:00–24:00; se alinea el accidente a su hora numérica, asignando 00:00 a hora 24 y mostrándola como 00:00.
- **Evidencia de las matrices (selección 2019–2025):** En día de semana × hora, el máximo mostrado es sábado a las 05:00: 20 accidentes próximos / 7.564.521 pasos = 0,2644 por 100.000. En tipo de día × hora, sábado a las 05:00 suma 20 / 7.330.914 = 0,2728 por 100.000. Las dos matrices agregan de forma distinta: la primera agrupa por día de semana aunque la fecha sea festiva; la segunda por etiqueta del calendario.
- **Mapa y filtros:** La leyenda del mapa se vuelve a ajustar sobre los tramos del mapa filtrado; cinco rangos para 2019–2025 son 1–3, 4–8, 9–18, 19–39 y 40–144; para 2019–2026 son 1–3, 4–9, 10–20, 21–44 y 45–153. El recuento filtrado se muestra en el panel de filtros en lugar de las tres KPI.
- **Interpretación y límites:** La normalización describe los accidentes próximos a estaciones frente al tráfico detectado en la misma hora; no es riesgo de toda Madrid. Se asignaron 3.593 de 137.295 accidentes geocodificados a ≤100 m en 2019–2025 (2,62%). Los aforos no cubren 2026; seleccionar solo ese año produce una nota sin tasas. El denominador no distingue tipo de vehículo. Las categorías/los filtros de distrito, tipo de accidente, vehículo y clima no se aplican a las matrices, pues la exposición disponible no se puede restringir de forma equivalente. La asignación de 00:00 a HOR24 es una convención de borde diario documentada, a revisar si el portal define intervalos con mayor precisión.
- **Artefactos:** `src/preparar_aforos_exposicion_horaria.py`; `src/dashboard_app.py`; `data/dashboard/aforos_exposicion_horaria.csv`; metadatos asociados; `data/dashboard/README.md`; `context/data_dictionary.md`.
- **Estado:** Preparación, cálculo y visualización ejecutados; pendiente revisión del estudiante.

### INS-023 — Porcentaje horario descriptivo y estaciones representadas en el mapa
- **Fecha:** 2026-12-12
- **Pregunta:** ¿Podemos mostrar accidentes por cada franja horaria como porcentaje del volumen detectado en esa misma franja y señalar qué zona de aforo se observa?
- **Datos y método:** Se conserva el numerador y denominador horarios de INS-022 y se cambia la escala de `accidentes / pasos × 100.000` a `accidentes / pasos × 100`. Se añaden al mapa marcadores de las estaciones con días de aforo completos en 2019–2025. La leyenda usa `toggleothers` para aislar una clase al pulsarla; el selector anual usa marcas horizontales de 9 px.
- **Evidencia verificada:** Para la selección 2019–2025, sábado 05:00 en la matriz por día de semana tiene 20 accidentes próximos y 7.564.521 pasos: 0,0002644%. La matriz de tipo de día tiene 20 / 7.330.914 en sábado 05:00: 0,0002728%. El denominador total del periodo es 4.914.914.337 pasos; 3.593 accidentes de 137.295 geocodificados están a ≤100 m (2,62%).
- **Interpretación y límites:** El porcentaje comunica eventos registrados por volumen de pasos detectado, no el porcentaje de vehículos que sufren accidentes ni riesgo individual. Sensores cuentan pasos, no vehículos únicos; el accidente puede involucrar varios vehículos. El área observada está sesgada a ≤100 m de estaciones, solo cubre 2019–2025, no representa Madrid completa y no hereda filtros sin denominador compatible. La matriz por día de semana incluye festivos dentro del día semanal; la de calendario los separa.
- **Estado:** Cambio de código/documentación aplicado; compilación Python y ejecución de humo de `update_dashboard()` verificadas.

### INS-024 — Panel horario simplificado y métricas que siguen los filtros
- **Fecha:** 2026-12-12
- **Pregunta:** ¿Qué volumen de accidentes y pasos sostiene la matriz horaria, y qué tipo de accidente/vehículo encabeza la selección visible?
- **Datos y método:** Se conserva una sola matriz día de semana × hora y se mueve al panel que ocupaba el resumen estático. El texto dinámico expone las sumas del numerador local y del denominador de aforos para el solape seleccionado con 2019–2025. En el bloque de filtros se calculan los máximos de tipo de accidente y tipo de vehículo a partir de los registros que cumplen el rango seleccionado (2019–2026) y todos los filtros activos. Se retiran puntos de estaciones del mapa. El hover vial usa `nombre_via` de `tramos_zbe.csv`, asociado por el tramo geométrico más cercano.
- **Evidencia verificada:** Para 2019–2025 con todos los filtros categóricos vacíos, la matriz considera 3.593 accidentes a ≤100 m y 4.914.914.337 pasos; el máximo por accidente es sábado a las 05:00, 20 / 7.564.521 = 0,0002644%. El contador general devuelve 137.328 accidentes. En ese mismo periodo y selección, la categoría de accidente más frecuente es colisión fronto-lateral (31.720 accidentes) y la de vehículo es turismo (111.495 accidentes).
- **Interpretación y límites:** El cociente normalizado aporta contexto de volumen de pasos frente al recuento, así que resulta más informativo temporalmente que el recuento solo. Sigue siendo agregado: no establece que esos vehículos concretos sufrieran los accidentes, ni estima probabilidad individual o causalidad. Solo cubre el entorno de sensores (2,62% de los geocodificados 2019–2025). El nombre de vía proviene del tramo más cercano, no necesariamente del campo de localización del parte; puede faltar en OSM. Las categorías de vehículo pueden solaparse y el orden puede cambiar al aplicar filtros.
- **Visualización:** Una matriz de calor y un resumen superior con accidentes próximos, pasos detectados y rango temporal; mapa vial con nombre en hover y sin marcadores de estación. El gráfico por tipo de día se retiró al duplicar el máximo horario observado.
- **Estado:** Cambio aplicado; compilación y ejecución de humo verificadas.

### INS-025 — Radio de asociación de 100 m y capa cartográfica opcional
- **Fecha:** 2026-12-12
- **Pregunta:** ¿Los 100 m son el alcance del sensor o un umbral escogido para el análisis?
- **Comprobación:** `src/preparar_aforos_permanentes.py` fija `ASSIGNMENT_RADIUS_M = 100.0` y conserva un accidente si la estación de aforo disponible más cercana está a esa distancia o menos. La tabla producida vincula como máximo una estación a cada accidente y aplica además la disponibilidad de aforo completo en esa fecha.
- **Evidencia:** La documentación registra 3.593 accidentes asignados de 137.295 geocodificados de 2019–2025 (2,62%) y una mediana de distancia de 68,64 m. INS-017 ya señala que el radio explícito requiere una prueba de sensibilidad. No se encontró una especificación del fabricante o de la fuente de datos que defina 100 m como alcance físico.
- **Conclusión / límite:** 100 m es un umbral analítico para crear una muestra local, no una propiedad del sensor ni una distancia de detección. El mapa ahora puede mostrar/ocultar estaciones y sus círculos de 100 m, apagados por defecto; los círculos visualizan esa regla, no cobertura real del detector. No se recalculó la asignación ni se compararon radios alternativos.
- **Estado:** Código y documentación revisados; capa opcional implementada, análisis de sensibilidad pendiente.

### INS-026 — Umbral espacial, clases dinámicas y rutas
- **Fecha:** 2026-12-12
- **Datos y fuentes:** `src/preparar_aforos_permanentes.py`, red OSM local y documentación del conjunto municipal de aforos. El Ayuntamiento describe conteos de vehículos que pasan por puntos/estaciones y publica coordenadas y sentido, pero no especifica un radio físico de detección ([ficha del dataset](https://datos.madrid.es/dataset/300233-0-aforo-trafico-permanentes/information), [estructura](https://datos.madrid.es/FWProjects/egob/Catalogo/Transporte/ficheros/Estructura_DS_AforosPermanentes.pdf)).
- **Umbral:** 100 m es una regla programada (`ASSIGNMENT_RADIUS_M = 100.0`) que puede cambiarse, pero subirla podría incluir accidentes de calles distintas a la estación cuya intensidad se usa. A 100 m hay 3.593 accidentes asignados, 2,62% de 137.295 geocodificados 2019–2025; la mediana de distancia de asignados es 68,64 m. No se compararon otros radios; la cobertura no demuestra que 100 m sea óptimo.
- **Rutas:** La red anterior conectaba solo extremos de geometrías nominalmente segmentadas. Al inspeccionarla tenía 30.900 componentes débilmente conexos; el constructor nuevo conecta vértices intermedios, y una nueva inspección encuentra 2.831 componentes con un componente principal de 255.088 nodos. Una prueba puntual centro de Madrid a Atocha calculó una ruta local de 2,34 km/3,8 min; no demuestra que toda pareja sea enrutable. El caché local pesa 121.669.792 bytes: en la prueba, la carga bajó a 4,76 s y el cálculo de ruta a 7,05 s. OpenRouteService se añadió como opción servidor-side con `OPENROUTESERVICE_API_KEY`; sus rutas Directions requieren una clave y tienen cuotas/limitaciones ([documentación de inicio](https://giscience.github.io/openrouteservice/getting-started), [restricciones](https://giscience.github.io/openrouteservice/hosted-api-restrictions), [FAQ de cuotas y uso seguro de claves](https://giscience.github.io/openrouteservice/v9.10.0/frequently-asked-questions)). Sin clave o si falla el servicio, se usa la red local.
- **Mapa:** K se vuelve a estimar con los recuentos filtrados: particiones 1D-k-means contiguas y máximo silhouette ponderado en escala log1p, con K entre 1 y 8. Para 2019–2025 sin filtros categóricos, K=6. No se han revisado visualmente todas las selecciones. La capa de sensores es optativa, los marcadores rojos y los buffers de 100 m permanecen apagados por defecto.
- **Estado:** Código y ayuda documental actualizados; prueba puntual del motor local ejecutada. Sin clave ORS, las solicitudes usan el fallback OSM local.

### INS-027 — Sensibilidad del umbral espacial de asignación a estaciones permanentes
- **Fecha:** 2026-12-12
- **Pregunta:** ¿Cómo cambia la muestra local y el patrón horario al variar el radio de asociación de accidentes a las estaciones permanentes?
- **Datos y método:** `src/validar_sensibilidad_aforos.py`; accidentes geocodificados 2019–2025 (137.295), aforos diarios y exposición horaria; radios inclusivos de 50, 75, 100, 150 y 200 m. Se asigna cada accidente una sola vez a la estación activa más cercana y se conserva la asignación solo cuando ese sensor tiene aforo completo en la fecha; no se reasigna si ese día no está disponible. Solapamiento espacial se define como estar dentro del radio de dos o más de las 59 estaciones, con porcentaje sobre los 137.295 geocodificados y sin condicionar por disponibilidad diaria. La matriz agrega accidentes distintos y pasos detectados por día ISO de semana y hora, sumando tipos de día; porcentaje = accidentes / pasos × 100. Se compara Spearman sobre las 168 celdas frente a 100 m.
- **Evidencia de cobertura y solapamiento:** Asignados/porcentaje geocodificado por radio: 50 m, 1.003 (0,7305%); 75 m, 2.090 (1,5223%); 100 m, 3.593 (2,6170%); 150 m, 7.509 (5,4692%); 200 m, 12.020 (8,7549%). Cada radio cubre 58 de 59 estaciones activas. Accidentes dentro de dos o más radios simultáneamente: 5 (0,0036%), 11 (0,0080%), 19 (0,0138%), 107 (0,0779%) y 364 (0,2651%), respectivamente.
- **Evidencia de matriz y distancias:** El máximo se mantiene en sábado a las 05:00 para los cinco radios; porcentajes descriptivos: 0,0001058%, 0,0001983%, 0,0002644%, 0,0004098% y 0,0005684%, respectivamente. Spearman frente a la matriz de 100 m: 0,646248 (50 m), 0,799103 (75 m), 1 (100 m), 0,746040 (150 m) y 0,698248 (200 m), con 168 celdas por comparación. A 100 m, la mediana de distancia asignada es 68,64 m y el percentil 90 es 94,53 m. Los metadatos confirman que el resultado de 100 m coincide con `accidentes_estacion_100m.csv` (3.593 accidentes, 58 estaciones).
- **Trazabilidad:** Resultados en `reports/validacion_sensibilidad_aforos/sensibilidad_radio_aforos.csv` y `reports/validacion_sensibilidad_aforos/metadatos_sensibilidad.json`. Este último conserva SHA-256 de las cuatro fuentes empleadas y del CSV de resultados; por ejemplo, `accidentes.csv` = `23bcaf58bfe64c03420d0a276e530cf80eab27c4ca7ffd2a385fe0128d3e4ba2` y el resumen CSV = `440b14927d47677f72a5fbad83be0f2d7c87c708f90c38c288923282cbdf8948`.
- **Interpretación y límites:** Ampliar el radio aumenta considerablemente la muestra, mientras que el solapamiento con dos o más estaciones sigue por debajo del 0,27% de geocodificados hasta 200 m. El máximo horario común indica persistencia de esa celda, pero las correlaciones de rangos de 0,646–0,799 fuera del caso base muestran que el orden relativo de las 168 celdas no es invariante al umbral. El porcentaje solo describe accidentes próximos frente a pasos detectados, no riesgo individual, causalidad ni cobertura de toda la ciudad; el solapamiento no significa que el accidente se asigne varias veces.
- **Estado:** Sensibilidad ejecutada; asignación base contrastada con el CSV de producción. Resultados descriptivos, sin prueba de significación ni evidencia de que un radio sea óptimo.
