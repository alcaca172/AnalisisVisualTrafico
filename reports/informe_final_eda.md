# Informe final de análisis exploratorio visual (EDA)

**Proyecto:** Análisis y perfilado de accidentes de tráfico en Madrid  
**Fecha de cierre:** 3 de noviembre de 2026  
**Estado:** informe descriptivo basado en los análisis y artefactos registrados en el proyecto.

> Las cifras de este documento se transcriben de los informes, metadatos y registros de hallazgos existentes. No se extrapolan a riesgo poblacional ni se presentan asociaciones descriptivas como causales. Las propuestas del copiloto se distinguen de las decisiones expresas del estudiante.

## 1. Objetivo, contexto y stakeholders

El objetivo general es explorar y visualizar los accidentes de tráfico y las personas involucradas en Madrid, describiendo patrones temporales, espaciales y de lesividad que puedan orientar análisis posteriores de seguridad vial y comunicación pública. El PDF del proyecto propone estudiar datos titulados «Accidente de tráfico 2009–2026» y concreta una cobertura principal de 2010–2026. El combinado inspeccionado cubre **2010-01-01 a 2026-08-31**.

Los stakeholders identificados en el contexto son personal técnico municipal y ciudadanía. No se dispone de asignatura, grupo o equipo documentados. El proyecto plantea como productos futuros un dashboard, mapas y visualizaciones de personas y accidentes; este informe resume las exploraciones efectivamente ejecutadas y no afirma que exista un dashboard final.

Las unidades se distinguen cuidadosamente:

- **Fila-persona/implicación:** registro del esquema detallado. Puede haber varias filas por accidente.
- **Accidente operativo:** conjunto de filas con la misma clave de expediente dentro del año/fecha. Se usa `Nº PARTE` para el esquema antiguo (2010–2018) y `num_expediente` desde 2019. La equivalencia semántica entre ambas claves no ha sido validada con documentación de origen.
- **Panel:** ubicación y sus fases/mensajes estáticos disponibles en los archivos de paneles.

## 2. Datos: procedencia, cobertura, granularidad y diccionario

### 2.1 Fuentes inspeccionadas

| Fuente | Contenido y cobertura verificados | Uso en el EDA |
|---|---|---|
| `data/accidentes_combinados.csv` | 608.637 filas, 48 columnas; 252.998 filas del esquema 2010–2018 y 355.639 del esquema 2019–2026 parcial. SHA-256: `85ab3b19e0707c3460c410671651615a5876a0c68e6b5518735566df97dadaf0`. | Perfilado, distribuciones, asociaciones descriptivas, comparación temporal, lesividad y mapas. |
| `data/300082-1-calendario_laboral-csv.csv` | Categorías diarias `laborable`, `festivo`, `sabado`, `domingo`; cobertura declarada 2013–2027, con ausencia del 29-02-2016. | Enriquecimiento de una copia de accidentes y comparación por tipo de día. |
| `data/paneles_ubicacion.csv` y `data/paneles_informacion_detalles.xml` | 83 ubicaciones; unión exacta de 73 ubicaciones con detalle XML, 110 fases; 10 sin ficha XML. | Consolidación de paneles y mapas espaciales. |
| Extracto vial de OpenStreetMap distribuido por Geofabrik | Extracto regional de Madrid, instantánea 2026-11-01; se usó geometría vial local para la vista por tramos. | Asociación geométrica de accidentes a carreteras y mapa del volumen. |

La unión de paneles produjo `data/paneles_informacion_combinados.csv` con 120 filas: una por fase y una fila sin fase para cada una de las diez ubicaciones sin detalle. Se conservaron 320 líneas de texto y se contabilizaron siete líneas XML sin texto. No hay fecha/hora de vigencia de los mensajes en el XML.

La copia enriquecida `data/accidentes_combinados_calendario.csv` conserva los datos base y añade `es_festivo` y `tipo_dia_calendario`. Se clasificaron 527.647 filas: 14.176 festivos y 513.471 días clasificados como no festivos. Quedaron 80.990 sin clasificación: 80.902 filas de 2010–2012 y 88 del 29-02-2016. Sábado y domingo no se recodificaron como festivo; el original no se sobrescribió.

### 2.2 Variables relevantes

El dataset combina campos de fecha/hora, expedientes, localización y coordenadas, tipo de accidente, estado meteorológico, tipo de vehículo, tipo de persona, edad, sexo, lesividad y resultados de alcohol/drogas. Las columnas y categorías no son idénticas entre esquemas. `tipo_persona` del esquema moderno identifica roles (conductor, pasajero, peatón y valores residuales), pero **no** clasifica víctima/no víctima. `lesividad` es categórica; no se estableció una etiqueta binaria de gravedad. Las variantes de recuento de víctimas del esquema antiguo se conservaron separadas porque su equivalencia no está verificada.

## 3. Calidad de datos y decisiones de preparación

- Se calcularon ausencias por esquema para no confundir campos inexistentes estructuralmente con nulos dentro de un esquema. En el esquema moderno, `lesividad` y `cod_lesividad` faltan en 159.867 filas (44,95 %); `estado_meteorológico` falta en 39.692 (11,16 %) y `positiva_droga` en 354.485 (99,68 %).
- En el perfilado inicial, las coordenadas mostraron 64 ausencias y seis valores `#¡VALOR!` por eje; cinco filas tenían ambos ejes en cero. El criterio IQR de 1,5× marcó 9.497 valores para X (2,671 %) y 174 para Y (0,049 %). Estas marcas se trataron como candidatos a revisión, no como errores confirmados.
- Para los análisis por persona se mantuvieron las categorías desconocidas y los valores vacíos explícitos. No se imputó `lesividad`, no se equiparó vacío a “Sin asistencia sanitaria” y no se eliminaron filas por ser atípicas según IQR.
- Los recuentos de accidentes se hicieron por expediente, nunca contando cada fila-persona como accidente. Se auditaron claves vacías, fechas inválidas y la unicidad de fecha por clave-año; los metadatos de las exploraciones modernas consignan cero en esas comprobaciones.
- Para mapas se usaron accidentes modernos con coordenadas válidas; el esquema histórico no aportó coordenadas utilizables en los campos empleados.
- Las fuentes originales se preservaron al generar derivados. Las diferencias de esquema desde 2019 se documentaron y no se resolvieron mediante una equivalencia inventada.

## 4. Preguntas e hipótesis exploradas

1. ¿Cómo se distribuyen las variables numéricas y qué valores extremos requieren revisión?
2. ¿Cómo se relacionan descriptivamente las categorías de lesividad con vehículo, rol, edad, sexo, alcohol y meteorología?
3. ¿Cómo cambian los recuentos de accidentes agrupados por expediente alrededor del cambio de esquema de 2019?
4. ¿Cómo varían los valores ausentes de lesividad según año y subgrupos? ¿Se explican por falta de rol o por personas que no serían víctimas?
5. ¿Varía el promedio diario de accidentes por tipo de día del calendario?
6. ¿Qué patrón horario/semanal aparece y cómo se distribuyen los puntos de accidente frente a los paneles?
7. ¿Se pueden colorear los tramos viales por volumen histórico de accidentes y marcar las ubicaciones de paneles?

La posible explicación «lesividad ausente porque no es víctima» no quedó respaldada: el campo no contiene tal clasificación y la causa del nulo no está documentada. La hipótesis de que el salto de 2019 sea una tendencia real, separada de cambios de formato/cobertura, quedó **no evaluable** con estas fuentes.

## 5. Exploraciones propuestas por la IA y decisiones del estudiante

En modo copiloto se propusieron tres líneas de exploración. El registro disponible identifica de forma inequívoca las propuestas aceptadas y la aplazada, aunque no conserva aquí el texto literal completo de cada propuesta; las etiquetas resumen su tema y no son una transcripción del chat.

| Propuesta | Origen y decisión | Ejecución/estado |
|---|---|---|
| PROP-002 — exploración espacial de zonas recurrentes | Sugerida por la IA; el estudiante la dejó aplazada al seleccionar otras líneas. | No se ejecutó como exploración temporal independiente de zonas recurrentes. Después, por petición expresa del estudiante, sí se crearon mapas descriptivos de accidentes/paneles y de volumen por carretera. |
| PROP-003 — comparación temporal alrededor del cambio de formato | Sugerida por la IA; el estudiante la seleccionó porque ya tenía interés en el cambio observado desde 2019. | Ejecutada. |
| PROP-004 — análisis de lesividad y sus ausencias por grupos | Sugerida por la IA; el estudiante la seleccionó por la relevancia de la lesividad. | Ejecutada; se conservaron los nulos y se estudió su distribución por año y subgrupo. |
| PROP-005 — accidentes según tipo de día/calendario | Propuesta posterior del copiloto y aceptada explícitamente por el estudiante. | Ejecutada con medias diarias y cobertura del calendario declarada. |
| PROP-006 — auditoría de comparabilidad antes/después del cambio de esquema | Propuesta posterior del copiloto y aceptada explícitamente por el estudiante para comprobar si la diferencia anual podría deberse a los datos/formato. | Ejecutada; la atribución a una tendencia quedó no evaluable. |
| Consolidar paneles y enriquecer accidentes con calendario | Solicitud propia del estudiante, independiente de las propuestas del copiloto. | Ejecutada mediante archivos derivados, conservando los originales. |
| Mapa de calles con volumen por tramo y paneles en color distintivo | Solicitud propia del estudiante tras las exploraciones anteriores. | Ejecutada como vista vial autónoma con geometrías locales OSM y paneles en rombos cian. |

Las solicitudes posteriores del estudiante también orientaron el tratamiento: aclaró que accidente equivale al grupo de filas de un mismo expediente y pidió reemplazar “promedio por IDS” por “promedio por accidente”. Los recuentos de este informe se expresan por expediente cuando se refieren a accidentes.

## 6. Métodos, visualizaciones y evidencias reproducibles

### 6.1 Perfilado, distribuciones y valores extremos

Se inspeccionaron tipos, nulos y rangos por esquema; se calcularon resúmenes numéricos e IQR 1,5× para identificar candidatos a atípicos. Plotly generó histogramas discretos para variantes de recuento de víctimas y continuos para coordenadas. La selección de bins respeta la naturaleza de los datos; los códigos categóricos no se interpretaron como medidas continuas.

**Evidencias principales:** filas antiguas/nuevas y tasas de ausencia descritas en §2–3; las tres variantes históricas de víctimas tuvieron medias de 1,459, 1,426 y 1,483, con máximos 19, 16 y 22, respectivamente. Al no existir equivalencia validada entre ellas, no se combinaron como una serie única.

**Visualizaciones:** `reports/perfilado_inicial/ausencias_por_esquema.svg`, `histogramas_plotly.html`; tablas `perfil_variables.csv`, `atipicos_iqr.csv` y `resumen_distribuciones_numericas.csv`.

### 6.2 Relaciones descriptivas con lesividad

Se generaron cruces por pares y mapas de calor normalizados por grupo para mostrar la composición de las categorías de lesividad; los recuentos y denominadores están disponibles en las tablas/hover. En el gráfico inicial se mostraron las 12 categorías de vehículo más frecuentes y meteorología con al menos 500 casos completos. No se aplicaron pruebas de significación ni ajustes por covariables.

Entre casos completos, “Ingreso superior a 24 horas” apareció en 1.232/11.144 filas de peatones (11,06 %), 936/12.299 de motocicleta >125 cc (7,61 %) y 331/5.534 de personas mayores de 74 años (5,98 %). Para resultado de alcohol positivo S, fueron 128/5.303 (2,41 %) frente a 3.802/190.469 con N (2,00 %). Son proporciones de filas con dato completo, no tasas de riesgo. Personas del mismo accidente no son independientes y casi el 45 % de lesividad falta.

**Visualización:** `reports/relaciones_variables/relaciones_lesividad_plotly.html`; tablas `tablas_cruzadas_lesividad.csv` y `resumen_relaciones.csv`; código `src/analizar_relaciones.py`.

### 6.3 Comparación temporal y auditoría del cambio de formato

Se contaron expedientes distintos por año usando la clave disponible en cada esquema, y se contrastaron accidentes, filas-persona y filas por accidente. Para periodos parciales se comparó enero–agosto y 2026 se marcó parcial. Se inspeccionó también la composición de tipos de persona y la serie mensual normalizada por días del mes.

| Años completos | Media de accidentes agrupados/año | Mediana | Media de filas-persona/año | Filas por accidente |
|---|---:|---:|---:|---:|
| 2010–2018 | 9.646 | 9.564 | 28.111 | 2,92 |
| 2019–2025 | 19.618 | 20.672 | 46.045 | 2,34 |

La diferencia de medias de accidentes agrupados es +103,4 %; las filas-persona crecen +63,8 % y las filas por accidente bajan 19,7 %. Entre 2018 y 2019 el total de expedientes pasa de 10.678 a 21.934. El esquema antiguo contiene 31.666 filas `TESTIGO` (12,52 % de sus filas), sin categoría equivalente explícita en el nuevo. La proporción de filas de conductores también difiere (62,74 % frente a 80,59 %). Estas discrepancias impiden afirmar que el salto sea una tendencia real o que se explique únicamente por el formato.

Por tipo de día (calendario disponible), la media diaria 2019–2025 fue 58,10 accidentes en laborables, 48,51 sábados, 42,14 domingos y 37,40 festivos. Para 2013–2018 fue 30,85, 21,38, 18,64 y 16,47, respectivamente. Son promedios de recuentos por día calendario, con días sin expedientes incluidos como cero; no tasas por tráfico. El 29-02-2016 no se clasificó por faltar en el calendario.

**Visualización:** `reports/calendario_comparabilidad/prop005_prop006_plotly.html` con serie anual, filas por accidente, mensualidad normalizada, tipo de día y composición de personas; tablas de auditoría en la misma carpeta; código `src/analizar_tipo_dia_y_comparabilidad.py`.

### 6.4 Ausencia de lesividad y contraste por rol

En el esquema moderno faltan 159.867/355.639 valores de `lesividad` (44,95 %). La ausencia anual fue desde 42,02 % en 2019 hasta 47,07 % en 2022; 2026 parcial tuvo 44,05 %. Por tipo de persona: conductores 139.398/286.816 (48,60 %), pasajeros 19.581/56.789 (34,48 %), peatones 885/12.029 (7,36 %). Solo tres filas tienen `tipo_persona` sin dato, las tres con lesividad vacía; representan 0,002 % de todas las filas vacías de lesividad. “Sin asistencia sanitaria” está registrado en 111.366 filas (31,31 %) y es distinto de un vacío.

En una unidad agregada complementaria, hubo al menos una fila sin lesividad en 76.224/151.678 accidentes (50,24 %). El indicador “accidente con una persona de ese rol sin lesividad” usa grupos no excluyentes: un accidente puede figurar bajo varios roles.

**Visualizaciones:** `reports/temporal_lesividad/evolucion_y_lesividad_plotly.html`, `reports/lesividad_horaria_mapa/lesividad_plotly.html`, `lesividad_por_categoria.png` y `lesividad_por_rol.png`; resúmenes por rol/año y accidente en sus CSV correspondientes.

### 6.5 Hora, día de semana y distribución espacial de paneles

Los mapas de calor día/hora se separaron por esquema. La celda de mayor media fue viernes 14:00–14:59 en 2010–2018 (1.265 accidentes / 470 viernes = 2,69 por viernes) y viernes 15:00–15:59 en 2019–2026 parcial (1.947 / 400 = 4,87 por viernes). Los periodos usan campos horarios distintos y la segunda ventana incluye 2026 parcial; no se usa para concluir que el patrón haya aumentado.

El mapa espacial moderno agrega 151.676 accidentes con coordenada válida en 3.207 celdas de 300×300 m y muestra 83 paneles. La mediana de distancia al panel más próximo fue 1.191 m, P90 2.997 m; 12.670 accidentes (8,35 %) quedaron a menos de 250 m. Las bandas de distancia son referencias exploratorias, no radios de influencia. No se conoce qué mensaje estaba activo en la fecha/hora de cada accidente.

**Visualizaciones:** `patron_horario_semanal_plotly.html`/`.png`, `mapa_accidentes_paneles_plotly.html`/`.png`, `distancia_panel_mas_cercano.png`.

### 6.6 Volumen de accidentes por carretera y paneles

Para ofrecer una vista vial similar a un mapa de calles se dividieron las carreteras de la geometría OSM en tramos nominales de 100 m y se asignó cada accidente al segmento más próximo si estaba a ≤30 m. Los accidentes se agregaron por tramo; los paneles se marcaron con rombos cian para distinguirlos de las calles. Los tramos con accidentes se colorearon por conteo: amarillo 1; naranja 2–5; rojo 6–20; burdeos >20; gris para el contexto vial sin accidentes asignados.

De 151.676 accidentes modernos con coordenada válida, **150.616 (99,30 %) se asociaron** a un tramo dentro de 30 m; la distancia mediana de ajuste fue 2,08 m y el P90 5,81 m. A 15 m se asociaba el 98,40 % y a 50 m el 99,64 %. Se colorearon 40.834 segmentos; 555 superaron 20 accidentes. La asignación es por proximidad geométrica, no seguimiento de trayectorias.

**Visualizaciones/archivos:** `reports/lesividad_horaria_mapa/mapa_volumen_vial_paneles.html` y `.png`; `volumen_accidentes_por_tramo_osm.csv`, `metadatos_mapa_vial.json`; código `src/mapa_volumen_vial_osm.py`. HTML y PNG usan geometría local e incluyen el render de Plotly en el HTML; no requieren teselas de Google Maps.

## 7. Hallazgos principales

1. **La ausencia de lesividad es elevada y diferencial.** Casi 45 % de filas modernas carece de este campo; es más frecuente en conductores que pasajeros y peatones. Esto afecta la representatividad de cualquier análisis de gravedad restringido a casos completos.
2. **No se puede atribuir el vacío a “no ser víctima”.** No existe una etiqueta víctima/no víctima; el rol desconocido solo explica tres filas vacías. El mecanismo de ausencia permanece desconocido.
3. **La serie de expedientes aumenta con el esquema nuevo, pero la comparabilidad no está establecida.** También cambian filas-persona, filas por accidente y composición de roles; la atribución del salto permanece no evaluable.
4. **Los recuentos diarios son mayores en días laborables que en festivos/fines de semana en los periodos revisados.** Sin exposición de tráfico no indican mayor riesgo individual ni un efecto causal del tipo de día.
5. **Se pudo asignar una alta proporción de accidentes modernos a segmentos viales cercanos y superponer los 83 paneles.** El resultado describe distribución geográfica; no demuestra ayuda ni distracción por paneles.
6. **Los archivos integrados preservan vacíos de fuente y granularidad.** Diez paneles carecen de ficha XML y el calendario no clasifica todos los registros; los derivados no completaron esos huecos artificialmente.

## 8. Incertidumbre, limitaciones y reflexión crítica sobre la IA

- No existe denominador de exposición (tráfico, viajes o kilómetros recorridos), así que los resultados son recuentos y proporciones de registros, no tasas de siniestralidad.
- `Nº PARTE` y `num_expediente` no tienen equivalencia oficial verificada; el cambio de esquema coincide con discontinuidades en recuentos y categorías.
- La falta de `lesividad` puede introducir sesgo de selección. No se conocen su mecanismo ni su causa, y las asociaciones por casos completos podrían diferir de la distribución completa.
- Las filas del mismo accidente están agrupadas; los análisis por fila no son muestras independientes. Los cruces descritos no ajustan covariables ni prueban significación.
- No se definió operacionalmente “lesividad grave” ni se entrenó/validó un modelo predictivo.
- Los campos horarios pueden tener distinta codificación antes/después de 2019. 2026 termina en agosto.
- El CRS de accidentes se contrastó con las coordenadas emparejadas de paneles, no con metadatos oficiales. La asociación a carreteras es por segmento más cercano, sensible a tolerancia, y no es map matching de trayectorias.
- Los datos de mensajes de paneles son estáticos y no tienen vigencia temporal. Proximidad espacial no permite evaluar eficacia, distracción o causalidad; se necesitarían exposición, estado temporal de mensajes y diseño de comparación.
- El calendario tiene huecos; sus categorías se usaron tal como aparecen, sin reinterpretar fines de semana como festivos.
- La IA contribuyó con propuestas de exploración, código reproducible y visualizaciones. El estudiante seleccionó algunas propuestas, pidió dos integraciones y corrigió la unidad de conteo de accidente. También reportó que algunos mapas de calor no se veían. Por ello, el informe enlaza artefactos y PNG locales además de HTML; la apertura efectiva puede depender del visor. Los resultados de IA se aceptan solo cuando están respaldados por tablas, metadatos o hallazgos registrados. El resumen no es una transcripción literal del chat.

## 9. Conclusiones y trabajo futuro

El EDA describe diferencias temporales, horarias, de rol y espaciales en los registros, y documenta problemas materiales de completitud y comparabilidad. La conclusión más firme para el trabajo de lesividad es metodológica: mantener la variable, visualizar el vacío como categoría de ausencia y evitar imputar o etiquetar esos casos como no víctimas. La subida desde 2019 debe tratarse como discontinuidad observada de los registros, no como tendencia confirmada.

Para avanzar, conviene obtener documentación oficial de equivalencia de claves/categorías entre esquemas, aclarar el mecanismo de captura de lesividad, completar metadatos de CRS y vigencia de mensajes, y buscar una medida de exposición del tráfico. Solo después sería apropiado plantear inferencias de tasas, evaluación de paneles o modelado de gravedad con etiqueta explícita y validación temporal/por accidente.

## 10. Anexo: código, artefactos y trazabilidad

### Código de análisis

- `src/perfilado_inicial.py` — tipos, nulos, rangos y atípicos IQR.
- `src/histogramas_plotly.py` — distribuciones numéricas.
- `src/analizar_relaciones.py` — cruces descriptivos con lesividad.
- `src/analisis_temporal_lesividad.py` — temporalidad y completitud de lesividad.
- `src/analizar_tipo_dia_y_comparabilidad.py` — PROP-005/006.
- `src/integrar_paneles_calendario.py` — consolidación de paneles y derivado de calendario.
- `src/exploraciones_lesividad_horaria_mapa.py` — lesividad, horario y mapa por cercanía a paneles.
- `src/mapa_volumen_vial_osm.py` — asociación a tramos OSM y mapa vial.

### Informes, datos y registros

- `reports/perfilado_inicial/`, `reports/relaciones_variables/`, `reports/temporal_lesividad/`, `reports/calendario_comparabilidad/`, `reports/lesividad_horaria_mapa/` — artefactos, tablas y visualizaciones por exploración.
- `data/accidentes_combinados_calendario.csv` y `data/paneles_informacion_combinados.csv` — derivados; no sustituyen las fuentes originales.
- `findings/insights.md`, `findings/hypotheses.md`, `findings/decisions.md` — evidencias, estados de hipótesis y decisiones analíticas.
- `context/project.md`, `context/research_questions.md`, `context/data_dictionary.md`, `context/data_sources.md` — contexto, preguntas y semántica documentada.

### Fragmentos reproducibles del procedimiento

Esquema simplificado del recuento por unidad de accidente usado en los análisis temporales (la implementación completa aplica normalización, validaciones y columnas de cada esquema):

```python
clave = "Nº PARTE" if anio < 2019 else "num_expediente"
accidentes_del_periodo = (
    filas_periodo
    .dropna(subset=[clave, "fecha"])
    .drop_duplicates(subset=["fecha", clave])
)
recuento_por_fecha = accidentes_del_periodo.groupby("fecha").size()
```

Esquema del cálculo de ausencia por grupo, dentro del esquema moderno:

```python
lesividad_ausente = df["lesividad"].isna() | df["lesividad"].astype(str).str.strip().eq("")
resumen = df.assign(lesividad_ausente=lesividad_ausente).groupby("tipo_persona").agg(
    filas=("lesividad_ausente", "size"),
    ausentes=("lesividad_ausente", "sum"),
)
resumen["porcentaje_ausente"] = 100 * resumen["ausentes"] / resumen["filas"]
```

Estos fragmentos resumen la lógica analítica y no sustituyen a los scripts completos enlazados arriba. Los hashes, parámetros de mapa y recuentos están en los archivos `metadatos_*.json` de cada exploración. La plantilla utilizada es `templates/final_report.md`.
