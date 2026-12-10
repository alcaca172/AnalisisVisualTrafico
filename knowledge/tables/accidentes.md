# Tabla: accidentes

## Descripción y granularidad
Una fila por accidente agrupado por expediente y año dentro del esquema de origen. La clave exportada `accidente_id` es interna y determinista. No usar `COUNT(*)` sobre `personas` para contar accidentes.

## Columnas
- `accidente_id`: clave interna de accidente.
- `esquema`: `hasta_2018` o `desde_2019`; los formatos fuente cambian en 2019.
- `fecha`: fecha ISO como texto; convertir con `TRY_CAST(fecha AS DATE)`.
- `hora_o_franja`: hora o franja según el esquema.
- `localizacion`, `numero_direccion`, `distrito`: localización descrita en la fuente.
- `tipo_accidente`: etiqueta normalizada a minúsculas; `atropello` se agrupa como `atropello a persona`.
- `estado_meteorologico`: solo disponible desde 2019.
- `coordenada_x_utm`, `coordenada_y_utm`: coordenadas de accidentes del esquema moderno; algunos valores pueden estar ausentes.
- `es_festivo`, `tipo_dia_calendario`: clasificación unida desde el calendario; puede faltar en fechas no cubiertas.
- `registros_persona`: cantidad de filas de persona asociadas a ese accidente.
- `atributos_accidente_en_conflicto`: indicador de control interno.

## Reglas
Para contar accidentes en esta tabla, `COUNT(*)` cuenta accidentes. Para análisis de personas, usar `personas` y recordar que un accidente puede tener varias personas. Los recuentos no son tasas de riesgo.
