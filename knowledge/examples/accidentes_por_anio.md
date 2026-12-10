# Ejemplo: accidentes registrados por año

## Pregunta
¿Cuántos accidentes registrados hubo por año?

## SQL DuckDB
```sql
SELECT EXTRACT(YEAR FROM TRY_CAST(fecha AS DATE)) AS anio, COUNT(*) AS accidentes
FROM accidentes
GROUP BY anio
ORDER BY anio
```

## Interpretación
`accidentes` tiene una fila por accidente agrupado. El resultado es un recuento anual, no una tasa ni un pronóstico.
