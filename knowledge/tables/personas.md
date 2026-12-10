# Tabla: personas

## Descripción y granularidad
Una fila por registro fuente de persona/rol asociado a un accidente. Relación muchos-a-uno: `personas.accidente_id = accidentes.accidente_id`.

## Columnas
- `accidente_id`: clave foránea a `accidentes.accidente_id`.
- `persona_en_accidente`: posición del registro dentro del grupo, no identificador personal global.
- `esquema`: `hasta_2018` o `desde_2019`.
- `tipo_vehiculo`: categoría canónica de vehículo entre los dos formatos; se conservan NA reales.
- `tipo_persona`: rol/categoría de persona según la fuente.
- `rango_edad`, `sexo`: categorías de la fuente, no datos demográficos de toda la población.
- `codigo_lesividad`, `lesividad`: código y descripción disponibles en la fuente; lesividad puede faltar.
- `resultado_alcohol`, `resultado_drogas`: estados registrados; NA no significa negativo.

## Categorías de vehículo canónicas documentadas
No asignado, Auto-taxi, Ciclomotor, Camión, Varios, Ambulancia, Autobús EMT, Autobús, Furgoneta, Turismo, Motocicleta, Bicicleta, Todo terreno, Tractocamión, Semirremolque, Maquinaria de obras y Caravana. Se mantienen vacíos reales como NA. Otras etiquetas no presentes en el mapeo se conservan con ajuste de capitalización, no se traducen ni se infiere su equivalencia.

## Reglas
Al unir a `accidentes`, contar `COUNT(DISTINCT p.accidente_id)` para accidentes con una característica. Para contar registros de persona, usar `COUNT(*)` en `personas`. Las categorías de vehículo se unifican mediante el mapeo explícito de `src/preparar_datos_dashboard.py`; las categorías no mapeadas solo reciben ajuste de capitalización. No inferir población general ni causalidad.
