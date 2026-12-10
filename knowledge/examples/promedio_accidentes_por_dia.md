# Ejemplo: promedio diario por tipo de día

## Pregunta
¿Cuál es el promedio diario de accidentes por tipo de día?

## SQL DuckDB
```sql
WITH eventos AS (
  SELECT accidente_id, TRY_CAST(fecha AS DATE) AS fecha
  FROM accidentes
), dias AS (
  SELECT TRY_CAST(fecha AS DATE) AS fecha, tipo_dia
  FROM calendario
)
SELECT d.tipo_dia,
       COUNT(DISTINCT e.accidente_id) AS accidentes,
       COUNT(DISTINCT d.fecha) AS dias,
       COUNT(DISTINCT e.accidente_id) * 1.0 / NULLIF(COUNT(DISTINCT d.fecha), 0) AS media_accidentes_por_dia
FROM dias d
LEFT JOIN eventos e ON d.fecha = e.fecha
GROUP BY d.tipo_dia
ORDER BY media_accidentes_por_dia DESC
```

## Interpretación
Se incluyen en el denominador las fechas clasificadas sin accidente. Es una media descriptiva, no una tasa ajustada por volumen de tráfico.
