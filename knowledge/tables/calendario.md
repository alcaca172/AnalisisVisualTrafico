# Tabla: calendario

## Descripción y granularidad
Una fila por fecha clasificada, con `fecha`, `dia_semana`, `tipo_dia`, `tipo_festivo` y `festividad`. Se une a `accidentes.fecha` después de convertir ambas fechas a DATE.

## Reglas
Para calcular promedio de accidentes por día de tipo, partir de `calendario` y hacer `LEFT JOIN` a los accidentes; así se incluyen días con cero accidentes. Dividir accidentes distintos por días distintos clasificados. El calendario tiene una fecha ausente documentada (2016-02-29) y no cubre todo el periodo de accidentes.
