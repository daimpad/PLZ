"""Phase 3: dl-de-Schicht aus BKG VG250 (Gemeindeebene, ohne Geometrie).

Aufruf:
    python -m plz_de.pipeline_vg250 --zip vg250_01-01.utm32s.gpkg.ebenen.zip --stichtag 2026-01-01
"""

from __future__ import annotations

import argparse
import re
import tempfile
import zipfile
from datetime import date
from pathlib import Path

import pandas as pd
import pyogrio

from . import export

ROOT = Path(__file__).resolve().parents[2]
EBENE = "vg250_gem"
GF_LAND = 4  # Geofaktor 4: Landflächen mit Struktur (ohne Gewässer- und Meeresflächen)
FELDER = ["AGS", "ARS", "GEN", "BEZ", "GF", "SN_L", "WSK"]

# Quellenvermerk nach den Nutzungsbedingungen VG250 (Stand der Prüfung: siehe audit/quellen_abruf.tsv).
# {jahr} = Jahr des letzten Datenbezugs.
QUELLENVERMERK = "© BKG ({jahr}) dl-de/by-2-0, Datenquellen: https://sgx.geodatenzentrum.de/web_public/gdz/datenquellen/datenquellen_vg_nuts.pdf"
VERAENDERUNG = ("Veränderungen: Auswahl der Gemeindeebene (Geofaktor 4), Reduktion auf die Attribute "
                "AGS, ARS, GEN, BEZ, Ableitung von Kreis- und Landesschlüssel aus dem AGS, "
                "Formatwandlung von GeoPackage nach CSV und JSON; Geometrien sind nicht enthalten.")


def finde_gpkg(zip_pfad: Path, ziel: Path) -> Path:
    with zipfile.ZipFile(zip_pfad) as z:
        kandidaten = [n for n in z.namelist() if n.lower().endswith(".gpkg")]
        if len(kandidaten) != 1:
            raise SystemExit(f"Erwartet genau ein GeoPackage im ZIP, gefunden: {kandidaten}")
        return Path(z.extract(kandidaten[0], ziel))


def gemeinden_vg250(gpkg: Path, stichtag: str) -> tuple[pd.DataFrame, dict]:
    ebenen = [e[0] for e in pyogrio.list_layers(gpkg)]
    if EBENE not in ebenen:
        raise SystemExit(f"Ebene {EBENE} fehlt; vorhanden: {ebenen}")
    df = pyogrio.read_dataframe(gpkg, layer=EBENE, columns=FELDER, read_geometry=False)
    fehlend = set(FELDER) - set(df.columns)
    if fehlend:
        raise SystemExit(f"Felder fehlen: {sorted(fehlend)}")
    alle = len(df)
    df = df[df["GF"].astype(int) == GF_LAND].copy()
    for s in ("AGS", "ARS"):
        df[s] = df[s].astype(str).str.strip()
    out = pd.DataFrame({
        "ags": df["AGS"], "ars": df["ARS"], "gen": df["GEN"], "bez": df["BEZ"],
        "kreis_schluessel": df["AGS"].str[:5], "land_schluessel": df["AGS"].str[:2],
        "stichtag": stichtag,
    })
    wsk = pd.to_datetime(df["WSK"], errors="coerce")
    kz = {
        "vg250_objekte_ebene": int(alle),
        "vg250_gemeinden_gf4": int(len(out)),
        "ags_eindeutig": int(out["ags"].nunique()),
        "ars_eindeutig": int(out["ars"].nunique()),
        "ags_format_fehler": int((~out["ags"].str.fullmatch(r"[0-9]{8}")).sum()),
        "ars_format_fehler": int((~out["ars"].str.fullmatch(r"[0-9]{12}")).sum()),
        "land_abweichend_sn_l": int((out["land_schluessel"].values != df["SN_L"].astype(str).str.zfill(2).values).sum()),
        "wsk_max": str(wsk.max().date()) if wsk.notna().any() else "",
    }
    if kz["wsk_max"] and kz["wsk_max"] > stichtag:
        raise SystemExit(f"WSK {kz['wsk_max']} liegt nach dem Stichtag {stichtag}")
    return out.sort_values("ars").reset_index(drop=True), kz


def attribution_md(jahr: int, stichtag: str) -> str:
    return (
        "# Attribution – Schicht `dl-de-by-2-0`\n\n"
        "Quelle: Verwaltungsgebiete 1:250 000 (VG250), Gemeindeebene, Stand " + stichtag + ",\n"
        "Bundesamt für Kartographie und Geodäsie (BKG).\n\n"
        "Lizenz: Datenlizenz Deutschland – Namensnennung – Version 2.0 (https://www.govdata.de/dl-de/by-2-0)\n\n"
        "Quellenvermerk:\n\n> " + QUELLENVERMERK.format(jahr=jahr) + "\n\n"
        + VERAENDERUNG + "\n"
    )


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--zip", type=Path, required=True)
    p.add_argument("--stichtag", required=True, help="Stand der VG250-Daten, JJJJ-MM-TT")
    p.add_argument("--bezugsjahr", type=int, default=date.today().year, help="Jahr des letzten Datenbezugs")
    p.add_argument("--aus", type=Path, default=ROOT / "data" / "dl-de-by-2-0")
    a = p.parse_args(argv)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", a.stichtag):
        raise SystemExit("--stichtag muss JJJJ-MM-TT sein")

    with tempfile.TemporaryDirectory() as tmp:
        gpkg = finde_gpkg(a.zip, Path(tmp))
        df, kz = gemeinden_vg250(gpkg, a.stichtag)

    m = {
        "license": "DL-DE-BY-2.0",
        "attribution": QUELLENVERMERK.format(jahr=a.bezugsjahr) + ". " + VERAENDERUNG,
        "source": "BKG, Verwaltungsgebiete 1:250 000 (VG250), Gemeindeebene",
        "snapshot_date": a.stichtag,
    }
    export.schreibe_csv(df, a.aus / "gemeinden_vg250.csv")
    export.schreibe_json(df, a.aus / "gemeinden_vg250.json", m)
    (a.aus / "ATTRIBUTION.md").write_text(attribution_md(a.bezugsjahr, a.stichtag), encoding="utf-8")
    for k, v in sorted(kz.items()):
        print(f"{k}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
