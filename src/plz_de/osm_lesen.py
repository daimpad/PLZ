"""Lesen der benötigten Objekte aus OSM-PBF-Dateien (pyosmium).

Die großen Extrakte werden vorher mit osmium-tool gefiltert (siehe
`vorfiltern`). Die Lesefunktionen arbeiten auch ohne Vorfilterung, sind
dann aber langsam; die Tests nutzen kleine synthetische Dateien.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import osmium
import shapely

RE_PLZ = re.compile(r"^[0-9]{5}$")

# osmium-tool tags-filter-Ausdrücke je Zweck
FILTER = {
    "plz_de": ["r/boundary=postal_code", "r/postal_code"],
    "plz_at": ["r/postal_code:DE"],
    "verwaltung": ["r/de:amtlicher_gemeindeschluessel", "r/de:regionalschluessel"],
    "adressen": ["nw/addr:postcode"],
}


def vorfiltern(eingabe: Path, ausgabe: Path, ausdruecke: list[str]) -> Path:
    """Filtert eine PBF-Datei mit osmium-tool (inkl. referenzierter Objekte)."""
    if shutil.which("osmium") is None:
        raise RuntimeError("osmium-tool nicht gefunden")
    subprocess.run(
        ["osmium", "tags-filter", "--overwrite", str(eingabe), *ausdruecke, "-o", str(ausgabe)],
        check=True,
    )
    return ausgabe


def snapshot_datum(pfad: Path) -> str:
    """Datenstand des Extrakts (YYYY-MM-DD) aus dem PBF-Header."""
    reader = osmium.io.Reader(str(pfad), osmium.osm.osm_entity_bits.NOTHING)
    try:
        ts = reader.header().get("osmosis_replication_timestamp")
    finally:
        reader.close()
    if not ts:
        raise ValueError(f"{pfad}: kein osmosis_replication_timestamp im Header")
    return datetime.strptime(ts, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).date().isoformat()


@dataclass
class Flaeche:
    osm_relation_id: int
    tags: dict[str, str]
    geometrie: shapely.Geometry


class _FlaechenHandler(osmium.SimpleHandler):
    def __init__(self, auswahl):
        super().__init__()
        self.auswahl = auswahl
        self.wkb = osmium.geom.WKBFactory()
        self.ergebnis: list[Flaeche] = []
        self.fehler: list[tuple[int, str]] = []

    def area(self, a):
        if a.from_way():
            return
        tags = {t.k: t.v for t in a.tags}
        if not self.auswahl(tags):
            return
        try:
            geom = shapely.from_wkb(self.wkb.create_multipolygon(a))
        except Exception as e:  # unvollständige Relation, defekte Ringe
            self.fehler.append((a.orig_id(), str(e)))
            return
        self.ergebnis.append(Flaeche(a.orig_id(), tags, geom))


def lies_flaechen(pfad: Path, auswahl) -> tuple[list[Flaeche], list[tuple[int, str]]]:
    """Liest Relationen als Flächen (WGS84), die `auswahl(tags)` erfüllen.

    Rückgabe: Flächen und Relationen, deren Geometrie nicht gebildet werden konnte.
    Relationen, aus denen libosmium gar keine Fläche baut, erscheinen in keiner Liste;
    sie werden in der Pipeline über den Abgleich mit `lies_relationstags` gezählt.
    """
    h = _FlaechenHandler(auswahl)
    h.apply_file(str(pfad), locations=True)
    return h.ergebnis, h.fehler


class _RelationsHandler(osmium.SimpleHandler):
    def __init__(self, auswahl):
        super().__init__()
        self.auswahl = auswahl
        self.ergebnis: dict[int, dict[str, str]] = {}

    def relation(self, r):
        tags = {t.k: t.v for t in r.tags}
        if self.auswahl(tags):
            self.ergebnis[r.id] = tags


def lies_relationstags(pfad: Path, auswahl) -> dict[int, dict[str, str]]:
    """Alle Relationen (ohne Geometrie), die `auswahl(tags)` erfüllen."""
    h = _RelationsHandler(auswahl)
    h.apply_file(str(pfad))
    return h.ergebnis


@dataclass
class Adressen:
    lon: list[float] = field(default_factory=list)
    lat: list[float] = field(default_factory=list)
    postcode: list[str] = field(default_factory=list)
    city: list[str] = field(default_factory=list)


class _AdressHandler(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()
        self.a = Adressen()

    def _add(self, lon, lat, tags):
        self.a.lon.append(lon)
        self.a.lat.append(lat)
        self.a.postcode.append(tags.get("addr:postcode", ""))
        self.a.city.append(tags.get("addr:city", ""))

    def node(self, n):
        if "addr:postcode" in n.tags and n.location.valid():
            self._add(n.location.lon, n.location.lat, n.tags)

    def way(self, w):
        # Bezugspunkt eines Wegs: Mittel der Knotenkoordinaten (ohne doppelten Schlussknoten)
        if "addr:postcode" not in w.tags:
            return
        pts = [(n.lon, n.lat) for n in w.nodes if n.location.valid()]
        if not pts:
            return
        if len(pts) > 1 and pts[0] == pts[-1]:
            pts = pts[:-1]
        self._add(sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts), w.tags)


def lies_adressen(pfad: Path) -> Adressen:
    """Knoten und Wege mit addr:postcode als Punkte (WGS84).

    Relationen (z. B. Multipolygon-Gebäude) mit Adresse werden nicht gelesen.
    """
    h = _AdressHandler()
    h.apply_file(str(pfad), locations=True)
    return h.a
