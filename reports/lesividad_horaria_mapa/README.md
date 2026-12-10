# Lesividad, patrón horario y mapa de paneles

**Fecha de ejecución:** 2026-11-02  
**Código reproducible:** `src/exploraciones_lesividad_horaria_mapa.py`  
**Fuente de accidentes:** `data/accidentes_combinados.csv`; SHA-256 `85ab3b19e0707c3460c410671651615a5876a0c68e6b5518735566df97dadaf0`.  
**Fuente de paneles:** `data/paneles_informacion_combinados.csv`; SHA-256 `6a516796c2966e4526fc7cab2b5a41121c849cdae2fb6186554a811cba4d7758`.

## Unidad y filtros

El dataset tiene 608.637 filas-persona: 252.998 del esquema histórico y 355.639 del esquema moderno. Se cuenta un accidente por clave de expediente y año, agrupando sus filas-persona. La comprobación encontró 0 claves usadas en más de un año, 0 claves vacías y 0 fechas inválidas; por tanto, en este dataset el agrupamiento por expediente-año no divide claves repetidas entre años.

Lesividad y mapa se limitan al esquema moderno (2019–2026-08-31) porque el esquema histórico usa campos/categorías diferentes y no contiene coordenadas válidas de accidente. Para el perfil horario, la hora se agrupa por hora inicial: `RANGO HORARIO` en 2010–2018 y `hora` desde 2019. Los periodos se muestran separados por el cambio de esquema.

## Exploración de lesividad

La categoría `lesividad` se conserva tal como está registrada; no se define una etiqueta de “grave”, porque el proyecto aún no ha acordado qué categorías la forman. La primera visualización muestra el porcentaje de filas-persona por categoría, incluyendo explícitamente `Sin dato`. La segunda usa porcentajes dentro de tipo de persona. La tabla a nivel de accidente cuenta si en sus filas aparece al menos una persona de cada categoría; estas categorías **no son excluyentes** dentro de un accidente.

| Evidencia | Resultado |
|---|---:|
| Filas-persona modernas | 355.639 |
| Lesividad ausente | 159.867 (44,95 %) |
| “Sin asistencia sanitaria” | 111.366 (31,31 % de filas) |
| “Ingreso inferior o igual a 24 horas” | 13.681 (3,85 % de filas) |
| “Ingreso superior a 24 horas” | 3.930 (1,11 % de filas) |
| Categoría registrada “Fallecido 24 horas” | 219 (0,062 % de filas) |
| Accidentes con al menos una fila sin lesividad | 76.224 de 151.678 (50,24 %) |

La ausencia es diferencial por rol: 48,60 % de filas de conductores, 34,48 % de pasajeros y 7,36 % de peatones. Son porcentajes descriptivos entre filas registradas; no estiman riesgo poblacional ni explican por qué falta el dato. No se suman las categorías por accidente como si fueran mutuamente excluyentes.

### ¿Falta la lesividad porque la persona no es víctima?

En los valores modernos de `tipo_persona` hay roles (`Conductor`, `Pasajero`, `Peatón`), pero no una categoría explícita “víctima/no víctima”. Solo 3 de las 355.639 filas tienen `tipo_persona` como `Sin dato`; las tres también tienen lesividad vacía. Por tanto, la falta de rol conocido explica 3 de 159.867 filas sin lesividad (0,002 %), y no explica la gran mayoría.

Además, “Sin asistencia sanitaria” es una categoría de lesividad registrada distinta de una celda vacía: aparece en 111.366 filas (31,31 %). Esto indica que el formato distingue al menos parte de las personas sin asistencia de los datos ausentes, aunque no permite concluir por qué se dejó vacío el resto.

| Tipo de persona | Filas | Lesividad ausente en filas | Accidentes con ese rol | Accidentes con al menos una fila de ese rol sin lesividad |
|---|---:|---:|---:|---:|
| Conductor | 286.816 | 48,60 % | 151.710 | 49,16 % |
| Pasajero | 56.789 | 34,48 % | 35.896 | 36,49 % |
| Peatón | 12.029 | 7,36 % | 11.041 | 7,54 % |

La asociación descriptiva entre rol y ausencia es clara en estos datos, pero no demuestra que el rol cause la ausencia ni revela el motivo de captura. El resumen por accidente-rol cuenta si al menos una persona de ese rol tiene una lesividad vacía; un accidente puede aparecer en varios roles. La ausencia anual ya observada oscila entre 42,02 % y 47,07 % en 2019–2025 (2026 parcial: 44,05 %); no se imputó ningún valor ni se borró la columna.

## Exploración de día de semana y hora

Se derivó el día de semana desde la fecha y se dividió el número de accidentes agrupados por expediente-año entre los días calendario disponibles de cada día de semana. Las horas son franjas horarias, no marcas exactas comparables minuto a minuto.

| Periodo | Accidentes con hora | Celda día/hora con mayor media | Recuento en esa celda | Días de ese día de semana | Media |
|---|---:|---|---:|---:|---:|
| 2010–2018 | 86.817 | Viernes, 14:00–14:59 | 1.265 | 470 | 2,69 accidentes por viernes |
| 2019–2026 (hasta agosto) | 151.716 | Viernes, 15:00–15:59 | 1.947 | 400 | 4,87 accidentes por viernes |

No hubo expedientes con más de una hora registrada ni accidentes sin hora en los grupos analizados. El patrón no es evidencia de un aumento real entre periodos: coinciden con el cambio de esquema y además los datos modernos incluyen 2026 parcial.

## Mapa de accidentes y paneles

La capa de accidentes contiene 151.676 accidentes con coordenadas modernas válidas, agregados en 3.207 celdas UTM de 300 × 300 m. La capa de paneles muestra 83 ubicaciones únicas con un símbolo rojo distinto. Al pasar el cursor por un panel se ven su descripción y las fases, topologías, símbolos y textos configurados en el CSV consolidado.

La conversión inversa de UTM zona 30N se contrastó contra las coordenadas geográficas emparejadas del fichero de paneles: error mediano 0,00016 m y máximo 0,00023 m. Es una comprobación de consistencia con esas parejas del fichero; no sustituye a metadatos oficiales del sistema de referencia. Hay 75 filas modernas sin coordenadas válidas; tras agrupar, dos accidentes no entran en la capa espacial. No hay coordenadas históricas válidas en los campos usados.

La mediana de distancia al panel más cercano es 1.191 m; el percentil 90 es 2.997 m. 12.670 accidentes (8,35 %) están a menos de 250 m de un panel. Los rangos de distancia se incluyen como bandas descriptivas de exploración, no como radios de influencia definidos por evidencia. La concentración cerca de un panel no permite saber si el panel ayudó, distrajo o no tuvo efecto: faltan fechas de vigencia de los mensajes, volumen de tráfico, exposición y un grupo de comparación/diseño de evaluación.

### Incidencias de calidad relevantes

| Variable/parte | Incidencia comprobada | Impacto | Tratamiento |
|---|---|---|---|
| `lesividad` | 159.867 de 355.639 filas modernas vacías (44,95 %) | Puede sesgar la distribución observada | Se conserva “Sin dato”; no se imputan valores |
| Claves y fechas | 0 claves vacías, 0 fechas inválidas, 0 expedientes repetidos en varios años | No se detectó colisión de clave/año | Se cuenta un expediente-año una vez |
| Hora | 0 accidentes sin hora y 0 grupos con varias horas | Adecuada para este perfil con la codificación disponible | Franja histórica y hora moderna reducidas a hora inicial; periodos separados |
| Coordenadas del accidente | 75 filas modernas sin coordenadas válidas; esquema histórico sin coordenadas utilizables | Mapa cubre solo 2019–2026 parcial | Se excluyen del mapa; no se imputan |
| Mensajes del panel | El fichero consolidado no tiene fecha/hora de vigencia | No se sabe qué mensaje estaba activo al ocurrir cada accidente | El mapa muestra la configuración estática disponible |

## Archivos generados

- `lesividad_plotly.html`: distribución de categorías y mapa de calor de lesividad dentro de tipo de persona.
- `patron_horario_semanal_plotly.html`: mapa de calor día/hora separado por esquema.
- `mapa_accidentes_paneles_plotly.html`: mapa con densidad de accidentes, paneles y distribución de distancia al panel más cercano.
- `mapa_volumen_vial_paneles.html` / `mapa_volumen_vial_paneles.png`: red vial coloreada por volumen de accidentes asignados, con paneles en rombos cian.
- Versiones estáticas sin dependencias externas: `lesividad_por_categoria.png`, `lesividad_por_rol.png`, `patron_horario_semanal.png`, `mapa_accidentes_paneles.png` y `distancia_panel_mas_cercano.png`.
- `lesividad_por_categoria_persona.csv`, `lesividad_por_rol.csv`, `ausencia_lesividad_por_rol_accidente.csv`, `accidentes_con_personas_por_lesividad.csv`.
- `accidentes_por_dia_semana_hora.csv`.
- `densidad_espacial_celdas_300m.csv`, `distancia_panel_mas_cercano_por_accidente.csv`, `accidentes_por_distancia_a_panel.csv`.
- `metadatos_exploraciones.json`: hashes, recuentos, comprobaciones y parámetros.
- `metadatos_mapa_vial.json`, `volumen_accidentes_por_tramo_osm.csv`, `accidentes_asignados_a_tramos_osm.csv`: fuente y auditoría de asignación a carreteras.

Los HTML de Plotly cargan la biblioteca y el mapa base de OpenStreetMap desde servicios externos; requieren conexión para mostrar todas las capas. Las imágenes PNG se abren localmente sin conexión. La imagen del mapa muestra longitud/latitud sobre ejes geográficos, sin teselas de fondo.

## Mapa de volumen por carretera

Para conseguir una vista vial legible y colorear calles por recuentos, se usó el extracto de OpenStreetMap de la Comunidad de Madrid de Geofabrik, fechado 2026-11-01 (ODbL). No se usó Google Maps ni se necesitó una API key. El fondo gris muestra las vías principales; los tramos de 100 m con accidentes se colorean por volumen: amarillo = 1, naranja = 2–5, rojo = 6–20 y burdeos = más de 20 accidentes. Los 83 paneles se muestran en rombos cian; en el mapa interactivo, el cursor muestra descripción, fase y texto de panel.

De los 151.676 accidentes modernos con coordenadas, 150.616 (99,30 %) se asignaron al tramo vial de 100 m más cercano cuando la separación era de 30 m o menos. La distancia mediana fue 2,08 m y el percentil 90, 5,81 m; 1.060 accidentes quedaron fuera de ese umbral. Como sensibilidad descriptiva, el porcentaje asignado es 98,40 % a 15 m y 99,64 % a 50 m. El conteo colorea 40.834 tramos; 555 tramos tienen más de 20 accidentes en el periodo.

La asignación es por cercanía geométrica, no map matching de trayectorias, y el umbral controla la tolerancia espacial. Los colores son recuentos históricos 2019–agosto de 2026, no tasas por tráfico ni estimaciones de riesgo. La imagen PNG no necesita internet; el HTML incluye Plotly y la geometría vial local, por lo que tampoco necesita teselas ni servicios de mapas.
