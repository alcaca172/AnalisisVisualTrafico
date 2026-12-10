"""Download and extract the public Geofabrik Madrid OSM GeoPackage.

This retrieves public road-map data only; it never uploads accident data.
Source snapshot used for this project: Geofabrik Madrid extract, 2026-11-01.
"""
from __future__ import annotations

import hashlib
import shutil
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "lesividad_horaria_mapa" / "fuente_osm"
URL = "https://download.geofabrik.de/europe/spain/madrid-261031-free.gpkg.zip"
ZIP_PATH = OUT / "madrid-261031-free.gpkg.zip"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if not ZIP_PATH.exists():
        request = urllib.request.Request(URL, headers={"User-Agent": "Visual-EDA-Copilot/1.0"})
        with urllib.request.urlopen(request, timeout=180) as response, ZIP_PATH.open("wb") as target:
            total = int(response.headers.get("Content-Length") or 0)
            copied = 0
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                target.write(chunk)
                copied += len(chunk)
                if copied % (10 * 1024 * 1024) < len(chunk):
                    print(f"Descargados {copied / 1024**2:.0f} MiB de {total / 1024**2:.0f} MiB", flush=True)
    with zipfile.ZipFile(ZIP_PATH) as archive:
        gpkg_names = [name for name in archive.namelist() if name.lower().endswith(".gpkg")]
        if len(gpkg_names) != 1:
            raise RuntimeError(f"Se esperaba un solo GeoPackage y se encontraron {gpkg_names}")
        gpkg_path = OUT / "madrid-261031-free.gpkg"
        with archive.open(gpkg_names[0]) as src, gpkg_path.open("wb") as dst:
            shutil.copyfileobj(src, dst, length=4 * 1024 * 1024)
    print({"zip_bytes": ZIP_PATH.stat().st_size, "gpkg_bytes": gpkg_path.stat().st_size,
           "zip_sha256": sha256(ZIP_PATH), "gpkg_sha256": sha256(gpkg_path), "source": URL}, flush=True)


if __name__ == "__main__":
    main()
