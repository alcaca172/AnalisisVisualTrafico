# Tablas: paneles y fases_paneles

## `paneles`
Una fila por ubicación de panel. `panel_id` identifica la ubicación; contiene coordenadas, estado y atributos comunes.

## `fases_paneles`
Una fila por fase o mensaje alternativo. `panel_id` es clave foránea a `paneles.panel_id`. Una ubicación puede tener varias fases; unir ambas tablas repite la ubicación por fase.

## Reglas
La tabla de mensajes describe fases configuradas y no incluye vigencia temporal fiable. Una coincidencia espacial o proximidad a un panel no demuestra que ayudara, distrajera o causara un accidente. Si el propósito es solo contar paneles, no unir fases.
