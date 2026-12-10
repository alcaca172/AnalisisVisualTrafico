# Relaciones y granularidades

- `accidentes.accidente_id` 1:N `personas.accidente_id`.
- `accidentes.accidente_id` 0:1 `accidente_tramo.accidente_id`; `accidente_tramo.tramo_id` N:1 `tramos_zbe.tramo_id`.
- `paneles.panel_id` 1:N `fases_paneles.panel_id`.
- `calendario.fecha` se relaciona con `accidentes.fecha` tras convertir a DATE.
- `imd_tramos` no tiene clave espacial validada para unirla con `tramos_zbe` o accidentes.
- `tramos_zbe` contiene los recuentos OSM por segmento, no una clave de accidente individual.
- `restricciones_zbe` es una tabla normativa resumida; no tiene relación espacial individual con segmentos.

Al unir tablas 1:N, evitar que se multipliquen los accidentes: usar `COUNT(DISTINCT accidente_id)` cuando corresponda.
