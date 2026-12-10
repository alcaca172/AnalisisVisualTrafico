"""Offline route alternatives over the project's OSM segment network.

Counts are historical observations under matching weekday/hour/weather/calendar
conditions. They are not exposure-adjusted risk estimates or safety guarantees.
"""
from __future__ import annotations

import sqlite3
from functools import lru_cache
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

ROOT = Path(__file__).resolve().parents[1]
GEO_PATH = ROOT / 'reports/lesividad_horaria_mapa/tramos_osm_geometry.npz'
ROAD_META_PATH = ROOT / 'data/dashboard/tramos_zbe.csv'
GPKG_PATH = ROOT / 'reports/lesividad_horaria_mapa/fuente_osm/madrid-261031-free.gpkg'

DEFAULT_SPEED = {
    'motorway': 80, 'motorway_link': 50, 'trunk': 70, 'trunk_link': 40,
    'primary': 50, 'primary_link': 35, 'secondary': 40, 'secondary_link': 30,
    'tertiary': 30, 'tertiary_link': 25, 'residential': 25,
    'living_street': 15, 'unclassified': 25, 'service': 15, 'busway': 30, 'road': 25,
}


def lonlat_to_utm30(lon: float, lat: float) -> tuple[float, float]:
    a, ecc_sq, k0 = 6378137.0, 0.00669438, 0.9996
    phi, lam = np.radians(lat), np.radians(lon)
    lam0 = np.radians(-3.0)
    n = a / np.sqrt(1 - ecc_sq * np.sin(phi)**2)
    t = np.tan(phi)**2
    c = (ecc_sq / (1 - ecc_sq)) * np.cos(phi)**2
    aa = np.cos(phi) * (lam - lam0)
    m = a * ((1-ecc_sq/4-3*ecc_sq**2/64-5*ecc_sq**3/256)*phi
             -(3*ecc_sq/8+3*ecc_sq**2/32+45*ecc_sq**3/1024)*np.sin(2*phi)
             +(15*ecc_sq**2/256+45*ecc_sq**3/1024)*np.sin(4*phi)
             -(35*ecc_sq**3/3072)*np.sin(6*phi))
    east = 500000 + k0*n*(aa+(1-t+c)*aa**3/6+(5-18*t+t*t+72*c-58*ecc_sq/(1-ecc_sq))*aa**5/120)
    north = k0*(m+n*np.tan(phi)*(aa*aa/2+(5-t+9*c+4*c*c)*aa**4/24
                     +(61-58*t+t*t+600*c-330*c*c)*aa**6/720))
    return float(east), float(north)


@lru_cache(maxsize=1)
def load_network():
    """Build directed graph from the cached 100 m OSM geometries and tags."""
    geo = np.load(GEO_PATH)
    coords, offsets = geo['coords'], geo['offsets']
    roads = pd.read_csv(ROAD_META_PATH, usecols=['tramo_id','fid_osm','clase_vial','longitud_segmento_m'])
    if len(roads) != len(offsets) - 1:
        raise RuntimeError('La caché OSM no coincide con los metadatos de tramos.')
    con = sqlite3.connect(GPKG_PATH)
    try:
        tags = pd.read_sql_query('SELECT fid, oneway, maxspeed, layer FROM gis_osm_roads_free', con).set_index('fid')
    finally:
        con.close()

    graph = nx.MultiDiGraph()
    node_xy: dict[tuple[int,int], tuple[float,float]] = {}
    segment_lines: list[np.ndarray] = []
    segment_lengths = roads.longitud_segmento_m.to_numpy(float)
    segment_classes = roads.clase_vial.fillna('road').astype(str).to_numpy()
    segment_ids = roads.tramo_id.astype(str).to_numpy()
    segment_speed = np.empty(len(roads), dtype=float)
    segment_direction = []

    def node(point, level):
        x,y = float(point[0]), float(point[1])
        key = (round(x),round(y),int(level))
        node_xy.setdefault(key,(x,y))
        return key

    for i, row in enumerate(roads.itertuples(index=False)):
        line = coords[offsets[i]:offsets[i+1]]
        segment_lines.append(line)
        tag = tags.loc[int(row.fid_osm)] if int(row.fid_osm) in tags.index else None
        oneway = str(tag.oneway).upper() if tag is not None and pd.notna(tag.oneway) else 'B'
        level = int(tag.layer) if tag is not None and pd.notna(tag.layer) else 0
        start, end = node(line[0], level), node(line[-1], level)
        raw_speed = float(tag.maxspeed) if tag is not None and pd.notna(tag.maxspeed) else 0
        speed = raw_speed if raw_speed > 0 else DEFAULT_SPEED.get(str(row.clase_vial), 25)
        segment_speed[i] = speed
        travel_s = max(1.0, float(row.longitud_segmento_m) / (speed * 1000 / 3600))
        segment_direction.append((start,end,oneway,travel_s,i))

    for start,end,oneway,travel_s,i in segment_direction:
        attrs={'tramo_index':i,'time_s':travel_s}
        if oneway == 'T':
            graph.add_edge(end,start,key=i,**attrs)
        else:
            graph.add_edge(start,end,key=i,**attrs)
        if oneway == 'B' or oneway not in {'F','T'}:
            graph.add_edge(end,start,key=i,**attrs)
    node_list=list(node_xy)
    node_array=np.asarray([node_xy[n] for n in node_list],dtype=float)
    return graph, cKDTree(node_array), node_list, segment_lines, segment_ids, segment_lengths, segment_classes, segment_speed, node_xy


def _snap_node(tree, nodes, lon, lat, max_distance_m=300):
    x,y=lonlat_to_utm30(float(lon),float(lat))
    distance,index=tree.query([x,y],k=1)
    if distance > max_distance_m:
        raise ValueError(f'El punto está a {distance:.0f} m de la red vial disponible (máximo {max_distance_m} m).')
    return nodes[int(index)],float(distance)


def _best_edge(graph, u, v, weight):
    options=graph[u][v].values()
    return min(options,key=lambda d: d.get(weight,float('inf')))


def _route_details(graph, path, count_by_index, length_by_index, weight):
    indices=[]; total_time=0.0; total_length=0.0
    for u,v in zip(path[:-1],path[1:]):
        edge=_best_edge(graph,u,v,weight)
        indices.append(int(edge['tramo_index']))
        total_time += float(edge['time_s'])
        total_length += float(length_by_index[int(edge['tramo_index'])])
    unique_counts=float(sum(count_by_index[i] for i in indices))
    return {'nodes':path,'segments':indices,'minutes':total_time/60,'distance_km':total_length/1000,'counts':unique_counts}


def find_routes(origin_lon,origin_lat,dest_lon,dest_lat,counts_by_tramo:dict[str,int],max_alternatives=2):
    graph,tree,nodes,lines,segment_ids,lengths,classes,speeds,node_xy=load_network()
    start,start_snap=_snap_node(tree,nodes,origin_lon,origin_lat)
    end,end_snap=_snap_node(tree,nodes,dest_lon,dest_lat)
    if start==end:
        raise ValueError('El origen y el destino se ajustan al mismo punto de la red.')
    count_array=np.fromiter((int(counts_by_tramo.get(t,0)) for t in segment_ids),dtype=float,count=len(segment_ids))
    for u,v,key,data in graph.edges(keys=True,data=True):
        c=float(count_array[data['tramo_index']])
        data['event_count']=c
        data['penalized_s']=data['time_s']+900.0*np.log1p(c)
    baseline_nodes=nx.shortest_path(graph,start,end,weight='time_s',method='dijkstra')
    baseline=_route_details(graph,baseline_nodes,count_array,lengths,'time_s')
    routes=[{'label':'Ruta con menor tiempo estimado','kind':'base',**baseline}]
    seen={tuple(baseline['segments'])}
    alternatives=[]
    for penalty in [30.0,300.0,900.0,3600.0]:
        weight=f'penalized_{int(penalty)}_s'
        for u,v,key,data in graph.edges(keys=True,data=True):
            data[weight]=data['time_s']+penalty*np.log1p(data['event_count'])
        candidate_nodes=nx.shortest_path(graph,start,end,weight=weight,method='dijkstra')
        candidate=_route_details(graph,candidate_nodes,count_array,lengths,weight)
        sig=tuple(candidate['segments'])
        if (sig not in seen and candidate['minutes'] > baseline['minutes']*1.01
                and candidate['counts'] < baseline['counts']):
            candidate.update({'label':'Alternativa con menos registros históricos','kind':'alternative'})
            alternatives.append(candidate); seen.add(sig)
    for u,v,key,data in graph.edges(keys=True,data=True):
        data['fewest_events_s']=data['time_s']+1_000_000.0*data['event_count']
    candidate_nodes=nx.shortest_path(graph,start,end,weight='fewest_events_s',method='dijkstra')
    candidate=_route_details(graph,candidate_nodes,count_array,lengths,'fewest_events_s')
    sig=tuple(candidate['segments'])
    if (sig not in seen and candidate['minutes'] > baseline['minutes']*1.01
            and candidate['counts'] < baseline['counts']):
        candidate.update({'label':'Alternativa larga con menos registros históricos','kind':'alternative'})
        alternatives.append(candidate)
    alternatives.sort(key=lambda route:(route['counts'],route['minutes']))
    routes.extend(alternatives[:max_alternatives])
    return {'routes':routes,'origin_snap_m':start_snap,'destination_snap_m':end_snap,
            'lines':lines,'segment_ids':segment_ids,'lengths_m':lengths,'classes':classes,'speeds_kmh':speeds}
