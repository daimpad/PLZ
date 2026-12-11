"""Phase 5: Release-Assets mit Schicht-Präfix und Release-Notes vorbereiten.

Releases erstellt nur ein Mensch. Dieses Skript legt die Assets in ein
Verzeichnis und schreibt die Notes nach release/entwurf_<snapshot>.md.

    python -m plz_de.release_entwurf --voll odbl_plz_gebiete_voll.geojson --ziel release_assets/
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from pathlib import Path

from .markierung import SCHICHTEN, veroeffentlichte_dateien
from .opendatawizard import asset_name

ROOT = Path(__file__).resolve().parents[2]


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--voll", type=Path, required=True, help="volle PLZ-Geometrien (GeoJSON)")
    a.add_argument("--ziel", type=Path, required=True)
    a = a.parse_args(argv)

    meta_odbl = json.loads((ROOT / "data/odbl/plz.json").read_text(encoding="utf-8"))["meta"]
    meta_dlde = json.loads((ROOT / "data/dl-de-by-2-0/gemeinden_vg250.json").read_text(encoding="utf-8"))["meta"]
    snapshot = meta_odbl["snapshot_date"]
    attribution = {"odbl": meta_odbl["attribution"], "dl-de-by-2-0": meta_dlde["attribution"]}
    stand = {"odbl": f"OSM-Snapshot {snapshot}", "dl-de-by-2-0": f"VG250 Stand {meta_dlde['snapshot_date']}"}

    a.ziel.mkdir(parents=True, exist_ok=True)
    assets = []
    quellen = [(p, p.stem, schicht) for p, schicht in veroeffentlichte_dateien(ROOT)]
    quellen.append((a.voll, "plz_gebiete_voll", "odbl"))
    for src, stamm, schicht in quellen:
        # je Datei ein Asset mit Datum und eines mit festem Namen (…/releases/latest/download/<name>)
        for name in (asset_name(schicht, stamm, src.suffix, snapshot), asset_name(schicht, stamm, src.suffix)):
            if src.resolve() != (a.ziel / name).resolve():
                shutil.copy(src, a.ziel / name)
            assets.append((name, schicht))

    zeilen = [
        f"# Release-Entwurf {snapshot}",
        "",
        "Entwurf; der Release wird von einem Menschen erstellt.",
        "",
        f"Datenstand: OSM-Snapshot {snapshot}; VG250 Stand {meta_dlde['snapshot_date']}.",
        "",
        "Das Release enthält unabhängige Datenbanken mit getrennten Lizenzen. Jedes Asset enthält Daten aus genau einer Schicht; das Präfix des Dateinamens nennt die Schicht.",
        "",
        "Jede Datei liegt zweimal vor: mit Datum im Namen und mit festem Namen ohne Datum. "
        "Der feste Name ist dauerhaft unter https://github.com/daimpad/PLZ/releases/latest/download/<name> erreichbar.",
        "",
        "| Asset | Schicht | Lizenz | Attribution | Stand | SHA-256 |",
        "|---|---|---|---|---|---|",
    ]
    for name, schicht in sorted(assets):
        zeilen.append(f"| `{name}` | `{schicht}` | {SCHICHTEN[schicht]['lizenz']} | {attribution[schicht]} | "
                      f"{stand[schicht]} | `{_sha256(a.ziel / name)}` |")
    zeilen += ["", "Lizenztexte: `LICENSES/` im Repository. Wer Schichten über AGS/ARS verknüpft, trägt die Pflichten beider Lizenzen.", ""]
    for name in ("kennzahlen_odbl", "pruefbericht"):
        p = ROOT / "reports" / f"{name}_{snapshot}.json"
        if p.exists():
            kz = json.loads(p.read_text(encoding="utf-8"))
            if "diff" in kz:
                zeilen.append(f"Änderungen gegenüber dem vorherigen Stand: `{json.dumps(kz['diff'], ensure_ascii=False)}`")
    (ROOT / "release").mkdir(exist_ok=True)
    (ROOT / "release" / f"entwurf_{snapshot}.md").write_text("\n".join(zeilen) + "\n", encoding="utf-8")
    print("\n".join(zeilen))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
