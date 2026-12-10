# Tabla: tramos_zbe

## Descripción y granularidad
Una fila por tramo de red OpenStreetMap nominal de 100 m. Contiene clase/nombre de vía, coordenadas, recuento histórico de accidentes asignados y proporciones/indicadores de intersección con geometrías municipales.

## Interpretación
Los prefijos `centro_` y `eliptica_` describen intersecciones con capas ZBEDEP Distrito Centro y Plaza Elíptica (viarios restringidos, perímetro u ordenación de tráfico). No confundir un límite de zona con una prohibición para todos los vehículos. El criterio geométrico de clasificación es un solape de al menos 10% de la longitud del tramo.

## Limitaciones
Las geometrías generales de vías restringidas/libres para categoría A no llegaron en la respuesta del Geoportal; `madrid_a_restringida_intersecta` y `madrid_a_libre_intersecta` quedan desconocidos (NULL). NULL no significa libre. Los recuentos son descriptivos, no tasas ni asignación de trayectoria exacta.
