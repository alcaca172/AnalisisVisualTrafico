"""Integra paneles de información y añade calendario laboral a copia del CSV de accidentes.

No modifica las fuentes de entrada. El CSV de paneles tiene una fila por ubicación/fase
(fase = alternativa de mensaje del panel); las líneas y símbolos de cada fase se conservan
en campos concatenados. La copia de accidentes recibe es_festivo y tipo_dia_calendario.
"""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ACCIDENTES = DATA / "accidentes_combinados.csv"
CALENDARIO = DATA / "300082-1-calendario_laboral-csv.csv"
UBICACIONES = DATA / "paneles_ubicacion.csv"
DETALLES = DATA / "paneles_informacion_detalles.xml"
OUT_ACCIDENTES = DATA / "accidentes_combinados_calendario.csv"
OUT_PANELES = DATA / "paneles_informacion_combinados.csv"
OUT_REPORT = ROOT / "reports" / "integracion_datos"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def clean(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


def integrate_panels() -> dict:
    locations = pd.read_csv(UBICACIONES, sep=None, engine="python", encoding="utf-8-sig", dtype=str)
    root = ET.parse(DETALLES).getroot()

    device_by_id = {}
    for node in root.findall(".//DEVICES"):
        key = clean(node.findtext("VMS_ID"))
        if key:
            device_by_id[key] = {
                "descripcion_panel": clean(node.findtext("VMS_DESCRIPTION")),
                "simbolos_declarados": clean(node.findtext("VMS_SYMBOLS")),
                "lineas_declaradas": clean(node.findtext("VMS_LINES")),
                "estado_panel": clean(node.findtext("VMS_STATUS")),
            }

    topologies: dict[str, set[str]] = {}
    for node in root.findall(".//TOPOLOGIES"):
        key = clean(node.findtext("VMS_ID"))
        value = clean(node.findtext("TOPOLOGY_ALLOWED"))
        if key and value:
            topologies.setdefault(key, set()).add(value)

    symbols: dict[tuple[str, str], list[str]] = {}
    for node in root.findall(".//SYMBOLS"):
        key = (clean(node.findtext("VMS_ID")), clean(node.findtext("PHASE_NUMBER")))
        number, value = clean(node.findtext("SYMBOL_NUMBER")), clean(node.findtext("SYMBOL"))
        if all(key) and value:
            symbols.setdefault(key, []).append(f"{number + ':' if number else ''}{value}")

    lines: dict[tuple[str, str], list[str]] = {}
    empty_lines: dict[tuple[str, str], list[str]] = {}
    xml_line_nodes = root.findall(".//LINES")
    for node in xml_line_nodes:
        key = (clean(node.findtext("VMS_ID")), clean(node.findtext("PHASE_NUMBER")))
        number, value = clean(node.findtext("LINE_NUMBER")), clean(node.findtext("LINE"))
        alignment = clean(node.findtext("LINE_ALIGMENT"))
        if all(key):
            if value:
                prefix = " | ".join(part for part in [number, alignment] if part)
                lines.setdefault(key, []).append(f"{prefix + ': ' if prefix else ''}{value}")
            elif number or alignment:
                empty_lines.setdefault(key, []).append(" | ".join(part for part in [number, alignment] if part))

    phases: dict[str, list[dict[str, str | None]]] = {}
    for node in root.findall(".//PHASES"):
        panel = clean(node.findtext("VMS_ID"))
        phase = clean(node.findtext("PHASE_NUMBER"))
        if panel and phase:
            phases.setdefault(panel, []).append(
                {"fase": phase, "topologia_mensaje": clean(node.findtext("MESSAGE_TOPOLOGY"))}
            )

    records = []
    for loc in locations.to_dict("records"):
        panel_id = clean(loc.get("nombre"))
        panel_phases = phases.get(panel_id, []) if panel_id else []
        if not panel_phases:
            panel_phases = [{"fase": None, "topologia_mensaje": None}]
        device = device_by_id.get(panel_id, {})
        allowed = " | ".join(sorted(topologies.get(panel_id, set()), key=lambda x: int(x) if x.isdigit() else x)) or None
        for phase_data in panel_phases:
            phase_key = (panel_id, phase_data["fase"])
            records.append({
                **loc,
                "xml_encontrado": panel_id in device_by_id,
                **device,
                "topologias_permitidas": allowed,
                "numero_fase": phase_data["fase"],
                "topologia_fase": phase_data["topologia_mensaje"],
                "simbolos_fase": " | ".join(symbols.get(phase_key, [])) or None,
                "texto_fase": " | ".join(lines.get(phase_key, [])) or None,
                "lineas_sin_texto": " | ".join(empty_lines.get(phase_key, [])) or None,
            })

    result = pd.DataFrame(records)
    if locations["id"].duplicated().any() or result.empty:
        raise ValueError("La tabla de ubicaciones tiene IDs duplicados o no produjo filas.")
    result.to_csv(OUT_PANELES, index=False, encoding="utf-8-sig")

    location_ids = set(locations["nombre"].dropna())
    xml_ids = set(device_by_id)
    panel_stats = {
        "ubicaciones": len(locations),
        "dispositivos_xml": len(device_by_id),
        "coincidencias": len(location_ids & xml_ids),
        "ubicaciones_sin_detalle_xml": len(location_ids - xml_ids),
        "dispositivos_xml_sin_ubicacion": len(xml_ids - location_ids),
        "fases_xml": sum(map(len, phases.values())),
        "filas_salida_paneles": len(result),
        "filas_sin_fase": int(result["numero_fase"].isna().sum()),
        "elementos_linea_xml": len(xml_line_nodes),
        "lineas_xml_con_panel_fase_y_texto": sum(map(len, lines.values())),
        "lineas_xml_sin_texto_con_clave_preservadas": sum(map(len, empty_lines.values())),
        "lineas_xml_sin_clave": len(xml_line_nodes) - sum(map(len, lines.values())) - sum(map(len, empty_lines.values())),
        "simbolos_xml": sum(map(len, symbols.values())),
    }
    return panel_stats


def add_calendar() -> dict:
    # Keep every source column and only add derived calendar fields.
    accidents = pd.read_csv(ACCIDENTES, sep=";", encoding="utf-8-sig", dtype=str, low_memory=False)
    calendar = pd.read_csv(CALENDARIO, sep=None, engine="python", encoding="utf-8-sig", dtype=str)
    source_date = accidents["fecha"].where(
        accidents["fecha"].fillna("").str.strip().ne(""), accidents["FECHA"]
    )
    dates = pd.to_datetime(source_date, dayfirst=True, errors="coerce").dt.normalize()
    calendar_dates = pd.to_datetime(calendar["Dia"], dayfirst=True, errors="coerce").dt.normalize()
    if calendar_dates.isna().any() or calendar_dates.duplicated().any():
        raise ValueError("Fechas del calendario inválidas o duplicadas; se cancela la unión.")
    labels = pd.Series(calendar.iloc[:, 2].values, index=calendar_dates, dtype="string")
    aligned = dates.map(labels)
    holiday = aligned.eq("festivo").astype("boolean")
    holiday[aligned.isna()] = pd.NA
    accidents["es_festivo"] = holiday
    accidents["tipo_dia_calendario"] = aligned
    accidents.to_csv(OUT_ACCIDENTES, sep=";", index=False, encoding="utf-8-sig")

    outside = dates[aligned.isna()]
    expected_dates = pd.date_range(calendar_dates.min(), calendar_dates.max(), freq="D")
    calendar_gaps = sorted(set(expected_dates) - set(calendar_dates))
    return {
        "filas_accidentes": len(accidents),
        "fechas_accidente_no_parseables": int(dates.isna().sum()),
        "filas_con_fecha_en_calendario": int(aligned.notna().sum()),
        "filas_fuera_cobertura_calendario": int(aligned.isna().sum()),
        "filas_fuera_cobertura_por_anio": outside.dt.year.value_counts(dropna=False).sort_index().to_dict(),
        "fechas_distintas_fuera_cobertura": int(outside.dropna().nunique()),
        "huecos_en_el_rango_del_calendario": [d.strftime("%Y-%m-%d") for d in calendar_gaps],
        "festivos": int(holiday.eq(True).sum()),
        "no_festivos_clasificados": int(holiday.eq(False).sum()),
        "cobertura_calendario": [str(calendar_dates.min().date()), str(calendar_dates.max().date())],
        "categorias_calendario": calendar.iloc[:, 2].value_counts(dropna=False).to_dict(),
    }


if __name__ == "__main__":
    stats = {"paneles": integrate_panels(), "calendario": add_calendar()}
    stats["fuentes_sha256"] = {
        p.name: sha256(p) for p in [ACCIDENTES, CALENDARIO, UBICACIONES, DETALLES]
    }
    OUT_REPORT.mkdir(parents=True, exist_ok=True)
    (OUT_REPORT / "resumen_integracion.json").write_text(
        pd.Series(stats, dtype=object).to_json(force_ascii=False, indent=2), encoding="utf-8"
    )
    print(pd.Series(stats, dtype=object).to_json(force_ascii=False, indent=2))
