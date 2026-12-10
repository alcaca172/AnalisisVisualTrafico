# Ejemplo: accidentes por tipo de vehículo

## Pregunta
¿Qué tipos de vehículo aparecen en más accidentes?

## SQL DuckDB
```sql
SELECT p.tipo_vehiculo, COUNT(DISTINCT p.accidente_id) AS accidentes
FROM personas p
WHERE p.tipo_vehiculo IS NOT NULL
GROUP BY p.tipo_vehiculo
ORDER BY accidentes DESC
```

## Interpretación
La unidad contada es el accidente con al menos un registro de ese vehículo. Las categorías pueden solaparse dentro del mismo accidente; esto no compara tasas de riesgo.
