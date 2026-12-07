"""Erzeugt kleine synthetische OSM-Dateien für Tests (keine echten Daten)."""

from pathlib import Path

import osmium

X0, Y0, S = 10.0, 50.0, 0.01
SNAPSHOT_TS = "2026-12-01T20:21:22Z"


class Bauer:
    def __init__(self):
        self.knoten: dict[tuple, int] = {}
        self.nodes, self.ways, self.rels = [], [], []
        self.nid = self.wid = self.rid = 0

    def knoten_id(self, x, y, tags=None):
        if tags is None and (x, y) in self.knoten:
            return self.knoten[(x, y)]
        self.nid += 1
        self.nodes.append(osmium.osm.mutable.Node(id=self.nid, location=(X0 + x * S, Y0 + y * S),
                                                  tags=tags or {}, version=1))
        if tags is None:
            self.knoten[(x, y)] = self.nid
        return self.nid

    def rechteck(self, x1, y1, x2, y2, tags, rel_id=None):
        ecken = [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]
        # Zwischenknoten auf 0,5-Raster, damit Nachbarn gemeinsame Knoten haben
        pts = []
        for (ax, ay), (bx, by) in zip(ecken, ecken[1:]):
            n = int(round(max(abs(bx - ax), abs(by - ay)) * 2))
            for i in range(n):
                pts.append((ax + (bx - ax) * i / n, ay + (by - ay) * i / n))
        pts.append(pts[0])
        self.wid += 1
        self.ways.append(osmium.osm.mutable.Way(id=self.wid, nodes=[self.knoten_id(*p) for p in pts], version=1))
        self.rid = rel_id or self.rid + 1
        self.rels.append(osmium.osm.mutable.Relation(
            id=self.rid, members=[("w", self.wid, "outer")], tags={"type": "boundary", **tags}, version=1))
        return self.rid

    def adresse(self, x, y, plz, ort):
        self.knoten_id(x, y, {"addr:postcode": plz, "addr:city": ort, "addr:housenumber": "1"})

    def schreibe(self, pfad: Path):
        h = osmium.io.Header()
        h.set("osmosis_replication_timestamp", SNAPSHOT_TS)
        with osmium.SimpleWriter(str(pfad), header=h) as w:
            for n in sorted(self.nodes, key=lambda o: o.id):
                w.add_node(n)
            for o in self.ways:
                w.add_way(o)
            for o in self.rels:
                w.add_relation(o)
        return pfad


def baue_de(pfad: Path) -> Path:
    b = Bauer()
    adm = {"boundary": "administrative"}
    b.rechteck(0, 0, 6, 2, {**adm, "admin_level": "4", "name": "Bayern", "de:amtlicher_gemeindeschluessel": "09"})
    b.rechteck(0, 0, 2, 2, {**adm, "admin_level": "6", "name": "Landkreis Beispiel", "de:amtlicher_gemeindeschluessel": "09184"})
    b.rechteck(0, 0, 1, 2, {**adm, "admin_level": "8", "name": "Erstgemeinde",
                            "de:amtlicher_gemeindeschluessel": "09184001", "de:regionalschluessel": "091840001001"})
    b.rechteck(1, 0, 2, 2, {**adm, "admin_level": "8", "name": "Zweitgemeinde",
                            "de:amtlicher_gemeindeschluessel": "09184002"})
    b.rechteck(2, 0, 4, 2, {**adm, "admin_level": "6", "name": "München",
                            "de:amtlicher_gemeindeschluessel": "09162000", "de:regionalschluessel": "091620000000"})
    b.rechteck(4, 0, 6, 2, {**adm, "admin_level": "6", "name": "Augsburg", "de:amtlicher_gemeindeschluessel": "09761000"})
    b.rechteck(4, 0, 6, 2, {**adm, "admin_level": "8", "name": "Augsburg", "de:amtlicher_gemeindeschluessel": "09761000",
                            "de:regionalschluessel": "097610000000"})
    b.rechteck(10, 0, 12, 2, {**adm, "admin_level": "4", "name": "Hamburg",
                              "de:amtlicher_gemeindeschluessel": "02000000", "de:regionalschluessel": "020000000000"})
    # PLZ-Gebiete
    b.rechteck(0, 0, 1.5, 2, {"boundary": "postal_code", "postal_code": "85001"}, rel_id=1001)
    b.rechteck(1.5, 0, 2, 2, {"boundary": "postal_code", "postal_code": "85002"}, rel_id=1002)
    b.rechteck(2, 0, 4, 2, {"boundary": "postal_code", "postal_code": "80331"}, rel_id=1003)
    b.rechteck(2, 0, 4, 2, {"boundary": "administrative", "admin_level": "10", "postal_code": "80331"}, rel_id=1004)
    b.rechteck(4, 0, 6, 2, {"boundary": "postal_code", "postal_code": "86150"}, rel_id=1005)
    b.rechteck(10, 0, 12, 2, {"boundary": "administrative", "admin_level": "9", "postal_code": "20095"}, rel_id=1006)
    b.rechteck(12, 0, 13, 2, {"boundary": "postal_code", "postal_code": "85;86"}, rel_id=1007)
    # Französische Gemeinde im Extrakt (fünfstelliger postal_code, außerhalb Deutschlands)
    b.rechteck(30, 0, 31, 1, {"boundary": "administrative", "admin_level": "8", "name": "Commune",
                              "postal_code": "68490", "ref:INSEE": "68000"}, rel_id=1008)
    # Adressen
    for i in range(3):
        b.adresse(0.2 + i * 0.1, 0.5, "85001", "Aort")
    b.adresse(1.2, 0.5, "85001", "Bort")
    b.adresse(3.0, 1.0, "80331", "München")
    b.adresse(3.1, 1.0, "80333", "München")
    return b.schreibe(pfad)


def baue_at(pfad: Path) -> Path:
    b = Bauer()
    b.nid, b.wid, b.rid = 100000, 100000, 100000
    b.rechteck(20, 0, 21, 1, {"boundary": "postal_code", "postal_code": "6991", "postal_code:DE": "87567"}, rel_id=2001)
    return b.schreibe(pfad)
