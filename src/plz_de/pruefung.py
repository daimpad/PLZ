"""Phase 4: Prüfbericht über die Schichten hinweg (R5).

Vergleicht die ODbL-Schicht mit VG250 (Abdeckung der AGS) und OpenPLZ
(Abgleich der PLZ-Menge) sowie optional mit dem letzten Release.
Committet werden nur Kennzahlen (reports/pruefbericht_<snapshot>.json);
Detaillisten mit Werten fremder Schichten oder Validierungsquellen liegen
in reports/local/ (per .gitignore ausgeschlossen).

    python -m plz_de.pruefung --openplz openplzapi.data-main.zip [--vorher alte/plz.csv]
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RE_PLZ = re.compile(r"^[0-9]{5}$")


def lies_csv(p: Path) -> list[dict]:
    with p.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def openplz_plz(zip_pfad: Path) -> tuple[set[str], list[str]]:
    """PLZ-Menge aus allen CSV-Dateien des OpenPLZ-Archivs, deren Kopf eine PLZ-Spalte hat."""
    plz, gelesen = set(), []
    with zipfile.ZipFile(zip_pfad) as z:
        for name in z.namelist():
            if not name.lower().endswith(".csv"):
                continue
            with z.open(name) as roh:
                text = io.TextIOWrapper(roh, encoding="utf-8-sig", newline="")
                kopf_zeile = text.readline()
                trenner = ";" if kopf_zeile.count(";") > kopf_zeile.count(",") else ","
                kopf = next(csv.reader([kopf_zeile], delimiter=trenner))
                spalten = [i for i, k in enumerate(kopf) if re.search(r"postal|plz|postcode", k, re.I)]
                if not spalten:
                    continue
                gelesen.append(f"{name}:{kopf[spalten[0]]}")
                for zeile in csv.reader(text, delimiter=trenner):
                    if len(zeile) > spalten[0] and RE_PLZ.match(zeile[spalten[0]].strip()):
                        plz.add(zeile[spalten[0]].strip())
    return plz, gelesen


def schreibe_tsv(p: Path, kopf: list[str], zeilen) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(kopf)
        w.writerows(zeilen)


def main(argv=None) -> int:
    pa = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    pa.add_argument("--openplz", type=Path, required=True)
    pa.add_argument("--vorher", type=Path, help="plz.csv des letzten Releases")
    pa.add_argument("--daten", type=Path, default=ROOT / "data")
    pa.add_argument("--reports", type=Path, default=ROOT / "reports")
    a = pa.parse_args(argv)

    meta = json.loads((a.daten / "odbl" / "plz.json").read_text(encoding="utf-8"))["meta"]
    snapshot = meta["snapshot_date"]
    plz = lies_csv(a.daten / "odbl" / "plz.csv")
    pg = lies_csv(a.daten / "odbl" / "plz_gemeinde.csv")
    vg = lies_csv(a.daten / "dl-de-by-2-0" / "gemeinden_vg250.csv")
    lokal = a.reports / "local"

    # Format und Eindeutigkeit
    plz_menge = {z["plz"] for z in plz}
    rel_je_plz: dict[str, set] = {}
    for z in plz:
        rel_je_plz.setdefault(z["plz"], set()).add(z["osm_relation_id"])
    kz = {
        "snapshot_date": snapshot,
        "plz_anzahl": len(plz_menge),
        "plz_format_fehler": sum(not RE_PLZ.match(z["plz"]) for z in plz),
        "plz_mit_mehreren_polygonen": sum(len(v) > 1 for v in rel_je_plz.values()),
        "plz_ohne_gemeinde": len(plz_menge - {z["plz"] for z in pg}),
    }

    # VG250: Abdeckung der AGS (Werte nur in reports/local)
    ags_osm = {z["ags"] for z in pg}
    ags_vg = {z["ags"]: z for z in vg}
    nur_vg = sorted(set(ags_vg) - ags_osm)
    nur_osm = sorted(ags_osm - set(ags_vg))
    ars_osm = {(z["ags"], z["ars"]) for z in pg if z["ars"]}
    ars_abw = sorted({(ags, ars) for ags, ars in ars_osm if ags in ags_vg and ags_vg[ags]["ars"] != ars})
    kz.update({
        "vg250_gemeinden": len(ags_vg),
        "vg250_ags_in_odbl": len(set(ags_vg) & ags_osm),
        "vg250_ags_abdeckung": round(len(set(ags_vg) & ags_osm) / len(ags_vg), 5) if ags_vg else None,
        "vg250_ags_fehlen_in_odbl": len(nur_vg),
        "odbl_ags_nicht_in_vg250": len(nur_osm),
        "odbl_ars_abweichend_von_vg250": len(ars_abw),
    })
    schreibe_tsv(lokal / f"vg250_ags_fehlen_in_odbl_{snapshot}.tsv", ["ags", "gen", "bez"],
                 [(k, ags_vg[k]["gen"], ags_vg[k]["bez"]) for k in nur_vg])
    schreibe_tsv(lokal / f"odbl_ags_nicht_in_vg250_{snapshot}.tsv", ["ags"], [(k,) for k in nur_osm])
    schreibe_tsv(lokal / f"ars_abweichend_{snapshot}.tsv", ["ags", "ars_odbl", "ars_vg250"],
                 [(g, r, ags_vg[g]["ars"]) for g, r in ars_abw])

    # OpenPLZ: Abgleich der PLZ-Menge
    op, gelesen = openplz_plz(a.openplz)
    kz.update({
        "openplz_dateien": gelesen,
        "openplz_plz": len(op),
        "openplz_plz_fehlen_in_odbl": len(op - plz_menge),
        "odbl_plz_nicht_in_openplz": len(plz_menge - op),
    })
    schreibe_tsv(lokal / f"openplz_fehlen_in_odbl_{snapshot}.tsv", ["plz"], [(x,) for x in sorted(op - plz_menge)])
    schreibe_tsv(lokal / f"odbl_nicht_in_openplz_{snapshot}.tsv", ["plz"], [(x,) for x in sorted(plz_menge - op)])

    # Diff gegen den letzten Release
    if a.vorher:
        alt = {z["plz"]: z for z in lies_csv(a.vorher)}
        neu = {z["plz"]: z for z in plz}
        geaendert = [k for k in set(alt) & set(neu) if alt[k]["osm_relation_id"] != neu[k]["osm_relation_id"]
                     or alt[k]["ort"] != neu[k]["ort"]]
        kz["diff"] = {"neu": len(set(neu) - set(alt)), "weggefallen": len(set(alt) - set(neu)),
                      "geaendert": len(geaendert),
                      "weggefallen_anteil": round(len(set(alt) - set(neu)) / len(alt), 5) if alt else 0}
    else:
        kz["diff"] = "kein vorheriger Release"

    a.reports.mkdir(parents=True, exist_ok=True)
    text = json.dumps(kz, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    (a.reports / f"pruefbericht_{snapshot}.json").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
