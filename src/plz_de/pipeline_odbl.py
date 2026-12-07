"""Phase 2: Erzeugung der ODbL-Schicht aus OSM-Extrakten.

Aufruf:
    python -m plz_de.pipeline_odbl --de germany.osm.pbf --at austria.osm.pbf \
        --arbeit cache/ --aus data/odbl/ [--voll cache/odbl_plz_gebiete_voll.geojson]
"""

from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

import geopandas as gpd
import pandas as pd
import shapely

from . import export, odbl
from .osm_lesen import FILTER, lies_adressen, lies_flaechen, lies_relationstags, snapshot_datum, vorfiltern

ROOT = Path(__file__).resolve().parents[2]
BUESINGEN_PLZ = "78266"


class Lauf:
    """Protokoll audit/lauf_<snapshot>.tsv."""

    def __init__(self):
        self.zeilen: list[dict] = []
        self.t0 = time.monotonic()

    def schritt(self, schritt, eingabe, ausgabe, anzahl, warnungen=""):
        dauer = round(time.monotonic() - self.t0)
        self.zeilen.append({"schritt": schritt, "eingabe": eingabe, "ausgabe": ausgabe,
                            "anzahl_datensaetze": anzahl, "warnungen": warnungen})
        print(f"[{dauer:>5}s] {schritt}: {anzahl} {warnungen}", flush=True)

    def schreibe(self, pfad: Path):
        pfad.parent.mkdir(parents=True, exist_ok=True)
        with pfad.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["schritt", "eingabe", "ausgabe", "anzahl_datensaetze", "warnungen"],
                               delimiter="\t", lineterminator="\n")
            w.writeheader()
            w.writerows(self.zeilen)


def vereinfache(gdf: gpd.GeoDataFrame, toleranz_m: float) -> tuple[gpd.GeoDataFrame, bool]:
    """Topologieerhaltende Vereinfachung (shapely.coverage_simplify) in EPSG:25832."""
    m = gdf.to_crs(odbl.CRS_METRISCH)
    gueltig = bool(shapely.coverage_is_valid(m.geometry.values))
    vereinfacht = shapely.coverage_simplify(m.geometry.values, toleranz_m, simplify_boundary=True)
    out = m.copy()
    out["geometry"] = vereinfacht
    return out.to_crs(odbl.CRS_WGS84), gueltig


def topologie(plz: gpd.GeoDataFrame, gem: gpd.GeoDataFrame) -> dict:
    """Abdeckung, Lücken und Zusammenhang der Leitregionen (nur OSM-Daten, EPSG:25832).

    Bezugsfläche Deutschlands ist die Vereinigung der OSM-Gemeindeflächen.
    """
    p = plz[plz["herkunft"] == "de"].to_crs(odbl.CRS_METRISCH)
    g = gem.to_crs(odbl.CRS_METRISCH)
    de = shapely.union_all(g.geometry.values)
    plz_u = shapely.union_all(p.geometry.values)
    unbedeckt = shapely.difference(de, plz_u)
    # Lücken: unbedeckte Teilflächen über 1 ha
    teile = [t for t in shapely.get_parts(unbedeckt) if t.area >= 10_000]
    summe_einzel = float(shapely.area(p.geometry.values).sum())
    leit = {}
    for lr, grp in p.groupby(p["plz"].str[:2]):
        u = shapely.union_all(shapely.buffer(grp.geometry.values, 1.0))  # 1 m, um Rundungsspalten zu schließen
        leit[lr] = len([t for t in shapely.get_parts(u) if t.area >= 10_000])
    kueste = g["gemeinde_name"].str.contains("Küstengewässer", regex=False).values
    de_land = shapely.union_all(g.geometry.values[~kueste])
    unbedeckt_land = shapely.difference(de_land, plz_u)
    return {
        "flaeche_ohne_plz_ohne_kuestengewaesser_km2": round(unbedeckt_land.area / 1e6, 3),
        "flaeche_de_osm_km2": round(de.area / 1e6, 1),
        "flaeche_ohne_plz_km2": round(unbedeckt.area / 1e6, 3),
        "luecken_ab_1ha": len(teile),
        "ueberlappung_km2": round((summe_einzel - plz_u.area) / 1e6, 3),
        "leitregionen": len(leit),
        "leitregionen_nicht_zusammenhaengend": sorted(k for k, n in leit.items() if n > 1),
    }


def attribution_md(snapshot: str) -> str:
    return (
        "# Attribution – Schicht `odbl`\n\n"
        f"{export.ODBL_META['attribution']}\n\n"
        f"Datenstand (Snapshot der OSM-Extrakte): {snapshot}\n\n"
        "Die Daten wurden aus OpenStreetMap abgeleitet (PLZ-Grenzen, Verwaltungsgrenzen, Adressen) "
        "und unterliegen der Open Database License 1.0. Abgeleitete Datenbanken müssen ebenfalls "
        "unter der ODbL 1.0 bereitgestellt werden.\n"
    )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--de", type=Path, required=True)
    p.add_argument("--at", type=Path, required=True)
    p.add_argument("--arbeit", type=Path, required=True, help="Verzeichnis für Zwischenstände")
    p.add_argument("--aus", type=Path, default=ROOT / "data" / "odbl")
    p.add_argument("--voll", type=Path, help="Ziel für volle Geometrien (Release-Asset)")
    p.add_argument("--reports", type=Path, default=ROOT / "reports")
    p.add_argument("--audit", type=Path, default=ROOT / "audit")
    p.add_argument("--toleranz", type=float, nargs="+", default=[10.0, 20.0, 35.0, 50.0, 75.0, 100.0],
                   help="Vereinfachungstoleranzen in m; die kleinste, die --max-mib einhält, gilt")
    p.add_argument("--max-mib", type=float, default=45.0, help="Größengrenze der vereinfachten Datei")
    p.add_argument("--ohne-vorfilter", action="store_true", help="für Tests mit kleinen Dateien")
    a = p.parse_args(argv)

    lauf = Lauf()
    a.arbeit.mkdir(parents=True, exist_ok=True)
    snapshot = snapshot_datum(a.de)
    lauf.schritt("snapshot", a.de.name, snapshot, 1, snapshot)

    gefiltert_cache: dict[str, Path] = {}

    def gefiltert(quelle: Path, zweck: str) -> Path:
        if a.ohne_vorfilter:
            return quelle
        if zweck not in gefiltert_cache:
            ziel = a.arbeit / f"{zweck}.osm.pbf"
            vorfiltern(quelle, ziel, FILTER[zweck])
            lauf.schritt(f"vorfilter_{zweck}", quelle.name, ziel.name, ziel.stat().st_size, "bytes")
            gefiltert_cache[zweck] = ziel
        return gefiltert_cache[zweck]

    # 1. PLZ-Polygone
    f_de, fehler_de = lies_flaechen(gefiltert(a.de, "plz_de"), odbl.auswahl_plz_de)
    f_at, fehler_at = lies_flaechen(gefiltert(a.at, "plz_at"), odbl.auswahl_plz_at)
    rel_de = lies_relationstags(gefiltert(a.de, "plz_de"), odbl.auswahl_plz_de)
    ohne_geom = sorted(set(rel_de) - {f.osm_relation_id for f in f_de} - {i for i, _ in fehler_de})
    plz, prot_plz = odbl.plz_gebiete(f_de, f_at)
    zusatz = [(i, rel_de[i].get("postal_code", ""), "keine_flaeche_gebildet",
               "type={} boundary={} admin_level={}".format(rel_de[i].get("type", ""), rel_de[i].get("boundary", ""),
                                                          rel_de[i].get("admin_level", "")))
              for i in ohne_geom]
    zusatz += [(i, "", "geometriefehler", msg) for i, msg in fehler_de + fehler_at]
    prot_plz = pd.concat([prot_plz, pd.DataFrame(zusatz, columns=prot_plz.columns)], ignore_index=True)
    print(prot_plz.groupby(["befund", "detail"]).size().sort_values(ascending=False).head(25).to_string(), flush=True)
    lauf.schritt("plz_polygone", "plz_de,plz_at", "plz_gebiete", len(plz),
                 f"de={len(f_de)} at={len(f_at)} befunde={len(prot_plz)}")
    buesingen = plz[plz["plz"] == BUESINGEN_PLZ]
    lauf.schritt("pruefung_buesingen", "plz_gebiete", BUESINGEN_PLZ, len(buesingen),
                 "" if len(buesingen) == 1 else "abweichende_anzahl")

    # 2. Verwaltungsgrenzen
    f_vw, fehler_vw = lies_flaechen(gefiltert(a.de, "verwaltung"), odbl.auswahl_verwaltung)
    gem, prot_gem = odbl.gemeinden(f_vw)
    lauf.schritt("gemeinden", "verwaltung", "gemeinden", len(gem),
                 f"befunde={len(prot_gem)} geometriefehler={len(fehler_vw)}")
    plz, prot_ausland = odbl.nur_deutschland(plz, gem)
    prot_plz = pd.concat([prot_plz, prot_ausland], ignore_index=True)
    print(prot_ausland.to_string(), flush=True)
    lauf.schritt("plz_nur_deutschland", "plz_gebiete,gemeinden", "plz_gebiete", len(plz),
                 f"entfernt={len(prot_ausland)}")

    # 3. Verschneidung
    paare = odbl.verschneide(plz, gem)
    lauf.schritt("verschneidung", "plz_gebiete,gemeinden", "paare", len(paare))

    # 4. Adressen
    adr = lies_adressen(gefiltert(a.de, "adressen"))
    lauf.schritt("adressen_lesen", "adressen", "punkte", len(adr.lon))
    zuo = odbl.adressen_zuordnen(adr, plz, gem)
    del adr
    lauf.schritt("adressen_zuordnen", "punkte", "zuordnung", len(zuo))

    # 5. Tabellen und Ortsnamen
    plz_tab, pg_tab, kz = odbl.baue_tabellen(plz, gem, paare, zuo)
    lauf.schritt("tabellen", "paare,zuordnung", "plz,plz_gemeinde", len(plz_tab), f"paare={len(pg_tab)}")

    # 6. Export
    m = export.meta(snapshot)
    (a.aus).mkdir(parents=True, exist_ok=True)
    (a.aus / "ATTRIBUTION.md").write_text(attribution_md(snapshot), encoding="utf-8")
    export.schreibe_csv(plz_tab, a.aus / "plz.csv")
    export.schreibe_json(plz_tab, a.aus / "plz.json", m)
    export.schreibe_csv(pg_tab, a.aus / "plz_gemeinde.csv")
    export.schreibe_json(pg_tab, a.aus / "plz_gemeinde.json", m)

    gebiete = plz.copy()
    ort_je_rel = plz_tab.drop_duplicates("osm_relation_id").set_index("osm_relation_id")["ort"]
    gebiete["ort"] = gebiete["osm_relation_id"].map(ort_je_rel).fillna("")
    gebiete["flaeche_km2"] = (gebiete.to_crs(odbl.CRS_METRISCH).area / 1e6).round(3)
    eig = ["plz", "ort", "osm_relation_id", "flaeche_km2"]
    if a.voll:
        export.schreibe_geojson(gebiete, a.voll, m, eig)
        lauf.schritt("export_voll", "plz_gebiete", a.voll.name, len(gebiete), f"bytes={a.voll.stat().st_size}")
    pfad_einfach = a.aus / "plz_gebiete_vereinfacht.geojson"
    for toleranz in sorted(a.toleranz):
        einfach, coverage_gueltig = vereinfache(gebiete, toleranz)
        export.schreibe_geojson(einfach, pfad_einfach, m, eig)
        groesse = pfad_einfach.stat().st_size
        lauf.schritt("export_vereinfacht", "plz_gebiete", pfad_einfach.name, len(einfach),
                     f"toleranz_m={toleranz} bytes={groesse} coverage_gueltig={coverage_gueltig}")
        if groesse <= a.max_mib * 1024 * 1024:
            break
    else:
        raise SystemExit(f"Keine Toleranz hält {a.max_mib} MiB ein")

    # 7. Kennzahlen (committet) und Detaillisten (reports/local, nicht committet)
    m25832 = plz.to_crs(odbl.CRS_METRISCH).geometry.values
    tree = shapely.STRtree(m25832)
    i1, i2 = tree.query(m25832, predicate="overlaps")
    paar_ueberlappung = [(x, y) for x, y in zip(i1, i2) if x < y]
    topo = topologie(plz, gem)
    lauf.schritt("topologie", "plz_gebiete,gemeinden", "kennzahlen", len(topo))
    kz.update(topo)
    kz.update({
        "snapshot_date": snapshot,
        "plz_gebiete": int(len(plz)),
        "plz_eindeutig": int(plz["plz"].nunique()),
        "plz_aus_at": int((plz["herkunft"] == "at").sum()),
        "plz_typ_administrative": int((plz["typ"] == "administrative").sum()),
        "gemeinden_osm": int(len(gem)),
        "gemeinden_ohne_ars": int((gem["ars"] == "").sum()),
        "gemeinden_ohne_kreis_name": int((gem["kreis_name"] == "").sum()),
        "gemeinden_ohne_land_name": int((gem["land_name"] == "").sum()),
        "plz_polygone_ueberlappend_paare": len(paar_ueberlappung),
        "coverage_gueltig": coverage_gueltig,
        "vereinfachung_toleranz_m": toleranz,
        "vereinfacht_bytes": groesse,
        "befunde_plz": prot_plz["befund"].value_counts().to_dict(),
        "befunde_gemeinden": prot_gem["befund"].value_counts().to_dict(),
        "buesingen_78266_gefunden": int(len(buesingen)),
    })
    a.reports.mkdir(parents=True, exist_ok=True)
    kz_text = json.dumps(kz, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    (a.reports / f"kennzahlen_odbl_{snapshot}.json").write_text(kz_text, encoding="utf-8")
    print(kz_text, flush=True)
    lokal = a.reports / "local"
    lokal.mkdir(parents=True, exist_ok=True)
    prot_plz.to_csv(lokal / f"befunde_plz_{snapshot}.tsv", sep="\t", index=False)
    prot_gem.to_csv(lokal / f"befunde_gemeinden_{snapshot}.tsv", sep="\t", index=False)
    pd.DataFrame([(plz["plz"].iat[x], plz["plz"].iat[y]) for x, y in paar_ueberlappung],
                 columns=["plz_a", "plz_b"]).to_csv(lokal / f"ueberlappungen_{snapshot}.tsv", sep="\t", index=False)
    lauf.schritt("kennzahlen", "alle", f"kennzahlen_odbl_{snapshot}.json", len(kz))
    lauf.schreibe(a.audit / f"lauf_{snapshot}.tsv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
