"""Abruf der Quelldaten (Phase 1).

Lädt nur Quellen, die in sources/quellen_lizenzmatrix.tsv als
`veroeffentlichen` oder `validieren` markiert sind (R1), und nur, wenn
in sources/abruf.tsv eine Lizenzprüfung eingetragen ist (R3).
Jeder Download wird in audit/quellen_abruf.tsv protokolliert.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import shutil
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MATRIX = ROOT / "sources" / "quellen_lizenzmatrix.tsv"
ABRUF = ROOT / "sources" / "abruf.tsv"
AUDIT = ROOT / "audit" / "quellen_abruf.tsv"
AUDIT_SPALTEN = [
    "zeitpunkt_utc", "quelle_id", "url", "datei", "sha256", "bytes",
    "lizenz_spdx", "lizenz_url", "lizenz_geprueft_am", "verwendung",
]
ERLAUBT = {"veroeffentlichen", "validieren"}


def lies_tsv(pfad: Path) -> dict[str, dict[str, str]]:
    with pfad.open(encoding="utf-8", newline="") as f:
        return {z["quelle_id"]: z for z in csv.DictReader(f, delimiter="\t")}


def pruefe(quelle_id: str, matrix: dict, abruf: dict) -> tuple[dict, dict]:
    if quelle_id not in matrix:
        raise SystemExit(f"{quelle_id}: nicht in der Lizenzmatrix")
    m = matrix[quelle_id]
    verwendung = set(m["verwendung"].split(";"))
    if not verwendung & ERLAUBT or "ausgeschlossen" in verwendung:
        raise SystemExit(f"{quelle_id}: Verwendung '{m['verwendung']}' erlaubt keinen Abruf (R1/R2)")
    if quelle_id not in abruf or not abruf[quelle_id]["lizenz_geprueft_am"]:
        raise SystemExit(f"{quelle_id}: keine Lizenzprüfung eingetragen (R3)")
    a = abruf[quelle_id]
    if a["lizenz_spdx"] != m["lizenz_spdx"]:
        raise SystemExit(
            f"{quelle_id}: geprüfte Lizenz {a['lizenz_spdx']} weicht von Matrix "
            f"{m['lizenz_spdx']} ab (R3)"
        )
    return m, a


class UnvollstaendigerAbruf(OSError):
    """Die Zahl der empfangenen Bytes weicht von Content-Length ab."""


def _lade_einmal(url: str, tmp: Path) -> tuple[str, int]:
    h = hashlib.sha256()
    n = 0
    with urllib.request.urlopen(url, timeout=120) as r, tmp.open("wb") as f:
        erwartet = r.headers.get("Content-Length")
        while block := r.read(1 << 20):
            h.update(block)
            f.write(block)
            n += len(block)
    if erwartet is not None and int(erwartet) != n:
        raise UnvollstaendigerAbruf(f"{url}: {n} von {erwartet} Bytes empfangen")
    return h.hexdigest(), n


def lade(url: str, ziel: Path, versuche: int = 3) -> tuple[str, int]:
    """Lädt url nach ziel; bei abgebrochener Übertragung bis zu `versuche` Mal."""
    tmp = ziel.with_suffix(ziel.suffix + ".part")
    for versuch in range(1, versuche + 1):
        try:
            sha, n = _lade_einmal(url, tmp)
            break
        except (UnvollstaendigerAbruf, urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if versuch == versuche:
                raise
            print(f"Versuch {versuch} fehlgeschlagen ({e}); neuer Versuch in {30 * versuch} s", flush=True)
            time.sleep(30 * versuch)
    shutil.move(tmp, ziel)
    return sha, n


def protokolliere(zeile: dict) -> None:
    neu = not AUDIT.exists()
    AUDIT.parent.mkdir(parents=True, exist_ok=True)
    with AUDIT.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=AUDIT_SPALTEN, delimiter="\t", lineterminator="\n")
        if neu:
            w.writeheader()
        w.writerow(zeile)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("quellen", nargs="*", help="quelle_id; Standard: alle in sources/abruf.tsv")
    p.add_argument("--ziel", type=Path, default=ROOT / "cache")
    args = p.parse_args(argv)

    matrix, abruf = lies_tsv(MATRIX), lies_tsv(ABRUF)
    quellen = args.quellen or list(abruf)
    # Erst alle prüfen, dann laden: ein Regelverstoß bricht vor jedem Download ab.
    geprueft = [(q, *pruefe(q, matrix, abruf)) for q in quellen]

    args.ziel.mkdir(parents=True, exist_ok=True)
    for quelle_id, m, a in geprueft:
        zeitpunkt = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        print(f"{quelle_id}: lade {a['url']}", file=sys.stderr)
        sha, n = lade(a["url"], args.ziel / a["datei"])
        protokolliere({
            "zeitpunkt_utc": zeitpunkt, "quelle_id": quelle_id, "url": a["url"],
            "datei": a["datei"], "sha256": sha, "bytes": n,
            "lizenz_spdx": a["lizenz_spdx"], "lizenz_url": a["lizenz_url"],
            "lizenz_geprueft_am": a["lizenz_geprueft_am"], "verwendung": m["verwendung"],
        })
        print(f"{quelle_id}: {n} Bytes, sha256 {sha}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
