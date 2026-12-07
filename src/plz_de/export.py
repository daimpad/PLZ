"""Export nach CSV, JSON und GeoJSON mit Lizenzmarkierung im Inhalt (Abschnitt 3)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

ODBL_META = {
    "license": "ODbL-1.0",
    "attribution": "© OpenStreetMap-Mitwirkende, ODbL 1.0, https://www.openstreetmap.org/copyright",
    "source": "OpenStreetMap (Extrakte Deutschland und Österreich, Geofabrik)",
}


def meta(snapshot: str, basis: dict = ODBL_META) -> dict:
    return {**basis, "snapshot_date": snapshot}


def _wert(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    return "" if v is None or (isinstance(v, float) and pd.isna(v)) else v


def schreibe_csv(df: pd.DataFrame, pfad: Path) -> None:
    """UTF-8 ohne BOM, Komma, RFC-4180-Quoting, Kopfzeile, Zeilenende CRLF (RFC 4180)."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with pfad.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=",", quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
        w.writerow(df.columns)
        for z in df.itertuples(index=False):
            w.writerow([_wert(v) for v in z])


def _json_wert(v):
    if hasattr(v, "item"):
        v = v.item()
    if isinstance(v, float) and pd.isna(v):
        return None
    return v


def schreibe_json(df: pd.DataFrame, pfad: Path, m: dict) -> None:
    daten = [{k: _json_wert(v) for k, v in zip(df.columns, z)} for z in df.itertuples(index=False)]
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with pfad.open("w", encoding="utf-8") as f:
        json.dump({"meta": m, "data": daten}, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")


def _runde(koord, n=6):
    if isinstance(koord, (list, tuple)) and koord and isinstance(koord[0], (int, float)):
        return [round(c, n) for c in koord]
    return [_runde(k, n) for k in koord]


def schreibe_geojson(gdf: gpd.GeoDataFrame, pfad: Path, m: dict, eigenschaften: list[str]) -> None:
    """RFC 7946: WGS84, Koordinaten auf 6 Nachkommastellen; Lizenz als Foreign Members."""
    g = gdf.to_crs("EPSG:4326")
    geoms = shapely.set_precision(g.geometry.values, 1e-6)
    geoms = shapely.orient_polygons(geoms, exterior_cw=False)  # RFC 7946: außen gegen den Uhrzeigersinn
    features = []
    for (_, z), geom in zip(g.iterrows(), geoms):
        gj = json.loads(shapely.to_geojson(geom))
        gj["coordinates"] = _runde(gj["coordinates"])
        features.append({"type": "Feature",
                         "properties": {k: _json_wert(z[k]) for k in eigenschaften},
                         "geometry": gj})
    fc = {"type": "FeatureCollection", **m, "features": features}
    pfad.parent.mkdir(parents=True, exist_ok=True)
    with pfad.open("w", encoding="utf-8") as f:
        json.dump(fc, f, ensure_ascii=False, separators=(",", ":"))
        f.write("\n")
