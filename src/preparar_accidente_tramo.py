"""Asigna accidentes geocodificados a tramos viales OSM para mapas y rutas exploratorias.

Guarda solo la clave técnica de accidente, el identificador de tramo y distancia de ajuste.
No exporta expediente ni coordenada exacta.
"""
from pathlib import Path
import numpy as np
import pandas as pd
import json
from shapely import points
from shapely.geometry import LineString
from shapely.strtree import STRtree

ROOT = Path(__file__).resolve().parents[1]
ACCIDENTS = ROOT / 'data/dashboard/accidentes.csv'
ROADS = ROOT / 'reports/lesividad_horaria_mapa/tramos_osm_geometry.npz'
ROAD_META = ROOT / 'data/dashboard/tramos_zbe.csv'
OUTPUT = ROOT / 'data/dashboard/accidentes_tramos_osm.csv'
TOLERANCE_M = 30.0


def main():
    events = pd.read_csv(ACCIDENTS, usecols=['accidente_id','esquema','coordenada_x_utm','coordenada_y_utm'])
    events = events.loc[events.esquema.eq('desde_2019')].copy()
    events['x'] = pd.to_numeric(events.coordenada_x_utm, errors='coerce')
    events['y'] = pd.to_numeric(events.coordenada_y_utm, errors='coerce')
    events = events.loc[events.x.between(400_000,500_000) & events.y.between(4_400_000,4_550_000)].reset_index(drop=True)

    geometry = np.load(ROADS)
    coords, offsets = geometry['coords'], geometry['offsets']
    lines = [LineString(coords[offsets[i]:offsets[i+1]]) for i in range(len(offsets)-1)]
    roads = pd.read_csv(ROAD_META, usecols=['tramo_id'])
    if len(lines) != len(roads):
        raise ValueError(f'La caché geométrica tiene {len(lines)} tramos y el CSV {len(roads)}.')
    tree = STRtree(lines)
    nearest = np.empty(len(events), dtype=np.int64)
    distance = np.empty(len(events), dtype=float)
    x, y = events.x.to_numpy(), events.y.to_numpy()
    for start in range(0, len(events), 15_000):
        end = min(start + 15_000, len(events))
        pair, dist = tree.query_nearest(points(x[start:end], y[start:end]), all_matches=False, return_distance=True)
        nearest[pair[0] + start] = pair[1]
        distance[pair[0] + start] = dist
    keep = distance <= TOLERANCE_M
    mapping = pd.DataFrame({
        'accidente_id': events.loc[keep, 'accidente_id'].to_numpy(),
        'tramo_id': roads.iloc[nearest[keep]].tramo_id.to_numpy(),
        'distancia_asignacion_m': np.round(distance[keep], 2),
    })
    mapping.to_csv(OUTPUT, index=False, encoding='utf-8-sig')
    metadata_path = ROOT / 'data/dashboard/metadatos.json'
    metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
    metadata['salidas']['accidentes_asignados_a_tramos_osm'] = {
        'accidentes_geocodificados': int(len(events)),
        'asignados_tolerancia_30m': int(keep.sum()),
        'sin_asignar': int((~keep).sum()),
        'porcentaje_asignado': round(float(keep.mean()*100), 2),
        'distancia_mediana_m': round(float(np.median(distance[keep])), 2),
        'regla': 'Tramo OSM más cercano en UTM 30N; tolerancia 30 m; se usa para visualización histórica, no riesgo por tráfico.',
        'archivo': 'accidentes_tramos_osm.csv',
    }
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
    print({'accidentes_validos': len(events), 'asignados_30m': int(keep.sum()),
           'porcentaje': round(float(keep.mean()*100), 2), 'salida': str(OUTPUT)})


if __name__ == '__main__':
    main()
