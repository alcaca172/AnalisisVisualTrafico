# Tabla: imd_tramos

## Descripción y granularidad
Aforos de Intensidad Media Diaria anual por nombre de vía, tramo entre cruces y sentido. `imd_vehiculos_dia` expresa vehículos por día; la tabla disponible contiene 2019 y 2020.

## Columnas principales
`anio`, `nombre_via`, `entre`, `y_hasta`, `sentido`, `imd_vehiculos_dia`, `tramo_descripcion`.

## Limitaciones
La fuente tabular no incluye geometría y no se ha vinculado automáticamente con la red vial o los accidentes. No calcular tasas de accidentes por IMD ni afirmar correspondencia exacta de calles con coincidencias solo textuales. Ceros y claves repetidas se conservan de la fuente.
