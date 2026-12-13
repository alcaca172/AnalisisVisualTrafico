"""Offline route alternatives over the project's OSM segment network.

Counts are historical observations under matching weekday/hour/weather/calendar
conditions. They are not exposure-adjusted risk estimates or safety guarantees.
"""
from __future__ import annotations

import sqlite3
import json
import logging
import os
import pickle
import urllib.error
import urllib.request
from functools import lru_cache
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree
from scipy.spatial import cKDTree

LOGGER = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parents[1]
GEO_PATH = ROOT / 'reports/lesividad_horaria_mapa/tramos_osm_geometry.npz'
ROAD_META_PATH = ROOT / 'data/dashboard/tramos_zbe.csv'
GPKG_PATH = ROOT / 'reports/lesividad_horaria_mapa/fuente_osm/madrid-261031-free.gpkg'
NETWORK_CACHE_PATH = ROOT / '.cache' / 'routing_network_v1.pkl'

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
    """Carga un grafo derivado persistente o lo construye desde OSM una sola vez."""
    sources=(GEO_PATH,ROAD_META_PATH,GPKG_PATH)
    fingerprint=tuple((str(path),path.stat().st_size,path.stat().st_mtime_ns) for path in sources)
    if NETWORK_CACHE_PATH.exists():
        try:
            with NETWORK_CACHE_PATH.open('rb') as cache_file:
                cache=pickle.load(cache_file)
            if cache.get('fingerprint')==fingerprint and cache.get('version')==1:
                return cache['network']
        except (OSError,EOFError,pickle.PickleError,AttributeError,KeyError,ValueError):
            pass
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
        line_nodes = [node(point, level) for point in line]
        raw_speed = float(tag.maxspeed) if tag is not None and pd.notna(tag.maxspeed) else 0
        speed = raw_speed if raw_speed > 0 else DEFAULT_SPEED.get(str(row.clase_vial), 25)
        segment_speed[i] = speed
        for start, end, first, last in zip(line_nodes[:-1], line_nodes[1:], line[:-1], line[1:]):
            length_m = float(np.linalg.norm(last - first))
            if length_m <= 0 or start == end:
                continue
            travel_s = max(0.1, length_m / (speed * 1000 / 3600))
            segment_direction.append((start,end,oneway,travel_s,length_m,i))

    for start,end,oneway,travel_s,length_m,i in segment_direction:
        attrs={'tramo_index':i,'time_s':travel_s,'length_m':length_m}
        if oneway == 'T':
            graph.add_edge(end,start,key=i,**attrs)
        else:
            graph.add_edge(start,end,key=i,**attrs)
        if oneway == 'B' or oneway not in {'F','T'}:
            graph.add_edge(end,start,key=i,**attrs)
    node_list=list(node_xy)
    node_array=np.asarray([node_xy[n] for n in node_list],dtype=float)
    network=(graph, cKDTree(node_array), node_list, segment_lines, segment_ids, segment_lengths, segment_classes, segment_speed, node_xy)
    try:
        NETWORK_CACHE_PATH.parent.mkdir(parents=True,exist_ok=True)
        temporary=NETWORK_CACHE_PATH.with_name(f'{NETWORK_CACHE_PATH.stem}.{os.getpid()}.tmp')
        with temporary.open('wb') as cache_file:
            pickle.dump({'version':1,'fingerprint':fingerprint,'network':network},cache_file,protocol=pickle.HIGHEST_PROTOCOL)
        temporary.replace(NETWORK_CACHE_PATH)
    except OSError:
        pass
    return network


def _snap_node(tree, nodes, lon, lat, max_distance_m=300):
    x,y=lonlat_to_utm30(float(lon),float(lat))
    distance,index=tree.query([x,y],k=1)
    if distance > max_distance_m:
        raise ValueError(f'El punto está a {distance:.0f} m de la red vial disponible (máximo {max_distance_m} m).')
    return nodes[int(index)],float(distance)


def _snap_candidates(tree, nodes, lon, lat, max_distance_m=300, k=24):
    x,y=lonlat_to_utm30(float(lon),float(lat))
    distances,indices=tree.query([x,y],k=min(k,len(nodes)))
    distances=np.atleast_1d(distances); indices=np.atleast_1d(indices)
    candidates=[(nodes[int(idx)],float(distance)) for distance,idx in zip(distances,indices) if distance <= max_distance_m]
    if not candidates:
        nearest=float(np.min(distances))
        raise ValueError(f'El punto está a {nearest:.0f} m de la red vial disponible (máximo {max_distance_m} m).')
    return candidates


def _best_edge(graph, u, v, weight):
    options=graph[u][v].values()
    return min(options,key=lambda d: d.get(weight,float('inf')))


def _route_details(graph, path, count_by_index, length_by_index, weight):
    indices=[]; total_time=0.0; total_length=0.0
    for u,v in zip(path[:-1],path[1:]):
        edge=_best_edge(graph,u,v,weight)
        indices.append(int(edge['tramo_index']))
        total_time += float(edge['time_s'])
        total_length += float(edge.get('length_m', length_by_index[int(edge['tramo_index'])]))
    indices=list(dict.fromkeys(indices))
    unique_counts=float(sum(count_by_index[i] for i in indices))
    return {'nodes':path,'segments':indices,'minutes':total_time/60,'distance_km':total_length/1000,'counts':unique_counts}


def _find_routes_local(origin_lon,origin_lat,dest_lon,dest_lat,counts_by_tramo:dict[str,int],max_alternatives=2):
    graph,tree,nodes,lines,segment_ids,lengths,classes,speeds,node_xy=load_network()
    origins=_snap_candidates(tree,nodes,origin_lon,origin_lat)
    destinations=_snap_candidates(tree,nodes,dest_lon,dest_lat)
    pairs=sorted(((a[1]+b[1],a,b) for a in origins for b in destinations),key=lambda item:item[0])
    selected=None
    last_error=None
    for _,origin,destination in pairs:
        if origin[0]==destination[0]:
            continue
        try:
            path=nx.shortest_path(graph,origin[0],destination[0],weight='time_s',method='dijkstra')
            selected=(origin,destination,path)
            break
        except nx.NetworkXNoPath as exc:
            last_error=exc
    if selected is None:
        raise ValueError('No se encontró conexión vial entre los puntos ajustados. Prueba a seleccionar ambos puntos sobre calles conectadas.') from last_error
    (start,start_snap),(end,end_snap),baseline_nodes=selected
    count_array=np.fromiter((int(counts_by_tramo.get(t,0)) for t in segment_ids),dtype=float,count=len(segment_ids))
    for u,v,key,data in graph.edges(keys=True,data=True):
        c=float(count_array[data['tramo_index']])
        data['event_count']=c
        data['penalized_s']=data['time_s']+900.0*np.log1p(c)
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


@lru_cache(maxsize=1)
def _local_segment_tree():
    geo=np.load(GEO_PATH)
    roads=pd.read_csv(ROAD_META_PATH,usecols=['tramo_id'])
    coords,offsets=geo['coords'],geo['offsets']
    if len(roads)!=len(offsets)-1:
        raise RuntimeError('La caché OSM no coincide con los metadatos de tramos.')
    geometries=[LineString(coords[offsets[i]:offsets[i+1]]) for i in range(len(roads))]
    segment_ids=roads['tramo_id'].astype(str).to_numpy()
    return STRtree(geometries), geometries, segment_ids


def _route_segments_from_ors(coordinates):
    tree,geometries,_=_local_segment_tree()
    matched=set()
    for first,second in zip(coordinates[:-1],coordinates[1:]):
        lon=(float(first[0])+float(second[0]))/2
        lat=(float(first[1])+float(second[1]))/2
        x,y=lonlat_to_utm30(lon,lat)
        point=Point(x,y)
        idx=int(tree.nearest(point))
        if point.distance(geometries[idx]) <= 40:
            matched.add(idx)
    return sorted(matched)


def _find_routes_ors(origin_lon,origin_lat,dest_lon,dest_lat,counts_by_tramo,api_key,max_alternatives):
    url='https://api.heigit.org/openrouteservice/v2/directions/driving-car/geojson'
    body={
        'coordinates':[[float(origin_lon),float(origin_lat)],[float(dest_lon),float(dest_lat)]],
        'instructions':False,
        'alternative_routes':{'target_count':min(3,max_alternatives+1),'weight_factor':1.4,'share_factor':0.6},
    }
    request=urllib.request.Request(url,data=json.dumps(body).encode('utf-8'),headers={
        'Authorization':api_key,
        'Content-Type':'application/json',
        'Accept':'application/geo+json, application/json',
        'User-Agent':'AnalisisVisualTrafico-Dashboard/1.0 (educational traffic-analysis project)',
    },method='POST')
    try:
        with urllib.request.urlopen(request,timeout=25) as response:
            payload=json.loads(response.read().decode('utf-8'))
    except urllib.error.HTTPError as exc:
        detail=exc.read().decode('utf-8','replace')[:400]
        raise RuntimeError(f'OpenRouteService respondió HTTP {exc.code}: {detail}') from exc
    features=payload.get('features') or []
    if not features:
        raise RuntimeError('OpenRouteService no devolvió ninguna ruta para esos puntos.')
    _,_,segment_ids=_local_segment_tree()
    count_lookup={str(tramo):int(counts_by_tramo.get(str(tramo),0)) for tramo in segment_ids}
    routes=[]
    for index,feature in enumerate(features[:max_alternatives+1]):
        coordinates=feature.get('geometry',{}).get('coordinates') or []
        summary=feature.get('properties',{}).get('summary',{})
        segments=_route_segments_from_ors(coordinates)
        matched_ids={str(segment_ids[i]) for i in segments}
        count=sum(count_lookup[tramo] for tramo in matched_ids)
        is_base=index==0
        routes.append({
            'label':'Ruta con menor tiempo estimado' if is_base else 'Alternativa de OpenRouteService',
            'kind':'base' if is_base else 'alternative','segments':segments,
            'path_coordinates':coordinates,'minutes':float(summary.get('duration',0))/60,
            'distance_km':float(summary.get('distance',0))/1000,'counts':count,
        })
    origin_snap=_nearest_segment_distance(origin_lon,origin_lat)
    destination_snap=_nearest_segment_distance(dest_lon,dest_lat)
    return {'routes':routes,'origin_snap_m':origin_snap,'destination_snap_m':destination_snap,
            'segment_ids':segment_ids,'provider':'OpenRouteService'}


def _nearest_segment_distance(lon,lat):
    tree,geometries,_=_local_segment_tree()
    x,y=lonlat_to_utm30(lon,lat)
    point=Point(x,y)
    return float(point.distance(geometries[int(tree.nearest(point))]))


def find_routes(origin_lon,origin_lat,dest_lon,dest_lat,counts_by_tramo:dict[str,int],max_alternatives=2):
    api_key=os.getenv('OPENROUTESERVICE_API_KEY') or os.getenv('ORS_API_KEY')
    if api_key:
        try:
            return _find_routes_ors(origin_lon,origin_lat,dest_lon,dest_lat,counts_by_tramo,api_key,max_alternatives)
        except Exception as exc:
            LOGGER.warning(
                "OpenRouteService failed; falling back to the local OSM network: %s",
                exc,
                exc_info=True,
            )
            fallback=_find_routes_local(origin_lon,origin_lat,dest_lon,dest_lat,counts_by_tramo,max_alternatives)
            fallback['provider']='Red local OSM'
            fallback['provider_notice']='OpenRouteService no disponible; se usó la red local OSM.'
            return fallback
    fallback=_find_routes_local(origin_lon,origin_lat,dest_lon,dest_lat,counts_by_tramo,max_alternatives)
    fallback['provider']='Red local OSM'
    return fallback
