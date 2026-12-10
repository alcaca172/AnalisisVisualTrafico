# Métricas y reglas de negocio

## Accidentes registrados
Una fila de `accidentes` representa un accidente agrupado por expediente-año en el derivado. Contar `COUNT(*)` allí. Si se consulta `personas`, contar `COUNT(DISTINCT accidente_id)` para el número de accidentes.

## Accidentes con vehículo
Para cada categoría de `personas.tipo_vehiculo`, contar expedientes distintos. Las categorías pueden solaparse porque un accidente puede incluir más de un vehículo.

## Promedio diario por tipo de día
Usar los días clasificados de `calendario` como denominador, incluidos los días sin accidentes. Unir con `LEFT JOIN` y calcular accidentes distintos / fechas distintas. Es una media descriptiva, no tasa de exposición de tráfico.

## Distribución por lesividad
La unidad `personas` es el registro de persona, no el accidente. Mostrar el denominador de personas y tratar NA por separado. No inferir que NA significa no víctima, sin lesión o resultado negativo.

## Tipos de accidente
En `accidentes.tipo_accidente`, las etiquetas se normalizan a minúscula y el valor `atropello` se unifica como `atropello a persona`.

## Mapa
El mapa municipal colorea segmentos viales OSM nominales de 100 m según el recuento filtrado de accidentes asignados a cada tramo. La asignación es por geometría más cercana dentro de 30 m; solo hay coordenadas utilizables desde 2019. El color muestra recuentos, no tasas de riesgo ni exposición.

## Rutas ciudadanas exploratorias
La aplicación compara los recuentos por segmento de rutas candidatas con accidentes históricos del mismo día de semana/tipo de día y hora; el clima puede filtrarse por categoría registrada. `accidente_tramo` contiene una asignación técnica por accidente geocodificado (no contiene coordenada exacta ni expediente fuente). Las alternativas con menos recuentos brutos no son necesariamente más seguras: no existe unión IMD-accidente por geometría, exposición actual, cierres ni condiciones de tráfico en vivo. Los tiempos dependen de velocidades máximas OSM disponibles o referencias por clase vial y no modelan giros restringidos.

## IMD y ZBE
La IMD disponible cubre 2019–2020 pero carece de geometría y no está unida a accidentes. No calcular tasas de riesgo. Los solapes ZBE son espaciales y su semántica no garantiza autorización individual de circulación.
