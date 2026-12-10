# Tabla: accidente_tramo

## Descripción y granularidad
Una fila por accidente moderno geocodificado que pudo asignarse a un segmento vial OSM dentro de 30 m. Contiene `accidente_id`, `tramo_id` y distancia de asignación. No guarda expediente fuente ni coordenadas exactas. Se une con `accidentes.accidente_id` y `tramos_zbe.tramo_id`.

## Reglas y límites
Para contar accidentes en un segmento usa `COUNT(DISTINCT accidente_id)`. La asociación es proximidad geométrica, no map matching de trayectoria. El recuento no se ajusta por exposición de tráfico y no demuestra que un tramo sea más o menos seguro. La cobertura es desde 2019 y no incluye 1.060/151.676 accidentes geocodificados que quedaron a más de 30 m de la red.
