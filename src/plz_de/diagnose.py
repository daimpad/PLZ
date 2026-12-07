"""Diagnose: Warum bilden PLZ-Relationen keine Fläche, und wo fehlt PLZ-Abdeckung?

Nur Ausgabe ins Log (OSM-Relations-IDs und Koordinaten als Korrekturkandidaten),
keine Datei im Repository.

    python -m plz_de.diagnose --de germany-latest.osm.pbf --arbeit cache/
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path

import osmium
import shapely
import shapely.ops

from . import odbl
from .osm_lesen import FILTER, lies_flaechen, vorfiltern


class _Bestand(osmium.SimpleHandler):
    """Relationen (Mitglieder), Wege (Knotenreferenzen) und vorhandene Knoten."""

    def __init__(self, auswahl):
        super().__init__()
        self.auswahl = auswahl
        self.rel: dict[int, tuple[dict, list]] = {}
        self.wege: dict[int, tuple[int, int, int]] = {}
        self.knoten: set[int] = set()

    def node(self, n):
        self.knoten.add(n.id)

    def way(self, w):
        refs = [n.ref for n in w.nodes]
        if refs:
            self.wege[w.id] = (refs[0], refs[-1], len(refs))
        self._refs = getattr(self, "_refs", {})
        self._refs[w.id] = refs

    def relation(self, r):
        tags = {t.k: t.v for t in r.tags}
        if self.auswahl(tags):
            self.rel[r.id] = (tags, [(m.type, m.ref, m.role) for m in r.members])


def ursache(rid, b: _Bestand) -> str:
    tags, mitglieder = b.rel[rid]
    wege = [(ref, role) for typ, ref, role in mitglieder if typ == "w"]
    if not wege:
        return "keine_wege_als_mitglieder"
    fehlend = [ref for ref, _ in wege if ref not in b.wege]
    if fehlend:
        return "wege_fehlen_im_extrakt"
    if any(any(k not in b.knoten for k in b._refs[ref]) for ref, _ in wege):
        return "knoten_fehlen_im_extrakt"
    grad = Counter()
    for ref, role in wege:
        a, e, _ = b.wege[ref]
        if a != e:
            grad[a] += 1
            grad[e] += 1
    offen = sum(1 for n in grad.values() if n % 2)
    if offen:
        return "ringe_nicht_geschlossen"
    rollen = Counter(role for _, role in wege)
    if not rollen.get("outer") and not rollen.get(""):
        return "keine_outer_rolle"
    return "sonstige_geometriefehler"


class _AlleRelationen(osmium.SimpleHandler):
    """Alle Relationen des vorgefilterten Extrakts, auch ohne PLZ-Auswahlkriterium."""

    def __init__(self, werte):
        super().__init__()
        self.werte = werte
        self.treffer: dict[int, tuple[dict, list]] = {}

    def relation(self, r):
        tags = {t.k: t.v for t in r.tags}
        if any(w in v for v in tags.values() for w in self.werte):
            self.treffer[r.id] = (tags, [(m.type, m.ref, m.role) for m in r.members])


class _Geometrien(osmium.SimpleHandler):
    """Liniengeometrien ausgewählter Wege."""

    def __init__(self, wege):
        super().__init__()
        self.wege = wege
        self.linien: dict[int, object] = {}
        self._wkb = osmium.geom.WKBFactory()

    def way(self, w):
        if w.id in self.wege:
            try:
                self.linien[w.id] = shapely.from_wkb(self._wkb.create_linestring(w))
            except Exception:  # noqa: BLE001
                pass


_PBF = {}


def _polygonisiert(rid, b) -> str:
    """Versucht, aus den Mitgliedswegen Flächen zu bilden; gibt Kennzahlen aus."""
    wege = {ref for typ, ref, _ in b.rel[rid][1] if typ == "w"}
    h = _Geometrien(wege)
    h.apply_file(_PBF["pfad"], locations=True)
    linien = list(h.linien.values())
    vereint = shapely.union_all(linien)
    flaechen = shapely.get_parts(shapely.polygonize(shapely.get_parts(vereint)))
    import pyproj
    tr = pyproj.Transformer.from_crs(odbl.CRS_WGS84, odbl.CRS_METRISCH, always_xy=True)
    km2 = sum(shapely.ops.transform(tr.transform, f).area for f in flaechen) / 1e6 if len(flaechen) else 0
    ends = shapely.get_parts(shapely.boundary(vereint))
    lon_lat = [(round(e.x, 5), round(e.y, 5)) for e in ends[:6]]
    return f"wege={len(wege)} gelesen={len(linien)} polygone={len(flaechen)} km2={km2:.3f} offene_enden={len(ends)} {lon_lat}"


def details(werte, de_pbf, plz_pbf, flaechen, fehler) -> int:
    """Gibt alle Relationen aus, deren Tag-Werte eine der PLZ enthalten, mit Ursache.

    Gesucht wird im vollständigen Extrakt, damit auch abweichend getaggte
    Relationen (ohne boundary=postal_code/postal_code) gefunden werden.
    """
    alle = _AlleRelationen(werte)
    alle.apply_file(str(de_pbf))
    b = _Bestand(lambda t: True)
    b.apply_file(str(plz_pbf))
    _PBF["pfad"] = str(plz_pbf)
    mit_flaeche = {f.osm_relation_id for f in flaechen}
    fehler_ids = dict(fehler)
    print(f"== Relationen mit {werte} in einem Tag-Wert: {len(alle.treffer)}")
    for rid, (tags, mitglieder) in sorted(alle.treffer.items()):
        if rid in mit_flaeche:
            status = "flaeche"
        elif rid in fehler_ids:
            status = f"fehler:{fehler_ids[rid]}:{ursache(rid, b)}:{_polygonisiert(rid, b)}"
        elif rid in b.rel:
            status = ursache(rid, b)
        else:
            status = "nicht_im_plz_vorfilter"
        rollen = Counter((typ, role) for typ, _, role in mitglieder)
        print(f"r{rid} | {status} | ausgewaehlt={odbl.auswahl_plz_de(tags)} | {dict(rollen)} | {tags}")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--de", type=Path, required=True)
    p.add_argument("--arbeit", type=Path, required=True)
    p.add_argument("--plz", default="", help="kommagetrennte PLZ; nur Detailausgabe zu diesen Werten")
    a = p.parse_args(argv)
    a.arbeit.mkdir(parents=True, exist_ok=True)

    plz_pbf = vorfiltern(a.de, a.arbeit / "plz_de.osm.pbf", FILTER["plz_de"])
    flaechen, fehler = lies_flaechen(plz_pbf, odbl.auswahl_plz_de)
    b = _Bestand(odbl.auswahl_plz_de)
    b.apply_file(str(plz_pbf))
    ohne = sorted(set(b.rel) - {f.osm_relation_id for f in flaechen} - {i for i, _ in fehler})
    plz_mit_flaeche = {f.tags.get("postal_code") for f in flaechen}
    if a.plz:
        return details(a.plz.split(","), a.de, plz_pbf, flaechen, fehler)

    gruppen = defaultdict(list)
    for rid in ohne:
        tags = b.rel[rid][0]
        typ = f"boundary={tags.get('boundary')} admin_level={tags.get('admin_level', '')}"
        gruppen[(typ, ursache(rid, b))].append(rid)
    print("== Relationen ohne Fläche: Typ, Ursache, Anzahl, davon PLZ auch anderweitig als Fläche vorhanden")
    for (typ, u), ids in sorted(gruppen.items(), key=lambda x: -len(x[1])):
        anderweitig = sum(1 for r in ids if b.rel[r][0].get("postal_code") in plz_mit_flaeche)
        print(f"{typ:45} {u:28} {len(ids):5} {anderweitig:5}")
    print("== Beispiele (relation_id postal_code name)")
    for (typ, u), ids in sorted(gruppen.items(), key=lambda x: -len(x[1])):
        for rid in ids[:8]:
            t = b.rel[rid][0]
            print(f"{typ} | {u} | r{rid} | {t.get('postal_code', '')} | {t.get('name', '')}")
    werte = Counter(b.rel[r][0].get("postal_code", "") for r in ohne)
    print("== Häufigste postal_code-Werte ohne Fläche:", werte.most_common(15))

    # Abdeckungslücken
    vw_pbf = vorfiltern(a.de, a.arbeit / "verwaltung.osm.pbf", FILTER["verwaltung"])
    gem, _ = odbl.gemeinden(lies_flaechen(vw_pbf, odbl.auswahl_verwaltung)[0])
    plz, _ = odbl.plz_gebiete(flaechen, [])
    g = gem.to_crs(odbl.CRS_METRISCH)
    de = shapely.union_all(g.geometry.values)
    plz_u = shapely.union_all(plz.to_crs(odbl.CRS_METRISCH).geometry.values)
    teile = sorted((t for t in shapely.get_parts(shapely.difference(de, plz_u)) if not t.is_empty and t.area > 0),
                   key=lambda t: -t.area)
    tree = shapely.STRtree(g.geometry.values)
    print("== Größte Flächen ohne PLZ: km², lon, lat, überlappende Gemeinden (Name, AGS)")
    import pyproj
    tr = pyproj.Transformer.from_crs(odbl.CRS_METRISCH, odbl.CRS_WGS84, always_xy=True)
    for t in teile[:20]:
        pt = t.representative_point()
        lon, lat = tr.transform(pt.x, pt.y)
        idx = tree.query(t, predicate="intersects")
        anteile = sorted(((shapely.intersection(t, g.geometry.iat[i]).area, g["gemeinde_name"].iat[i], g["ags"].iat[i])
                          for i in idx), reverse=True)[:3]
        namen = [(n, ags, round(f / 1e6, 2)) for f, n, ags in anteile]
        print(f"{t.area / 1e6:10.2f} {lon:9.4f} {lat:8.4f} {namen}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
