"""Fachlogik der ODbL-Schicht. Alle Eingaben stammen ausschließlich aus OSM (R4)."""

from __future__ import annotations

import re
from collections import Counter

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

from .osm_lesen import RE_PLZ, Adressen, Flaeche

CRS_WGS84 = "EPSG:4326"
CRS_METRISCH = "EPSG:25832"
RE_AGS = re.compile(r"^[0-9]{8}$")
RE_ARS = re.compile(r"^[0-9]{12}$")
GEMEINDE_EBENEN = {"4", "6", "8"}

# Schwellwerte für Kleinstüberschneidungen (Entscheidung 2026-12-07)
SCHWELLE_ANTEIL = 0.01
SCHWELLE_FLAECHE_M2 = 10_000.0


# --------------------------------------------------------------------------
# PLZ-Gebiete
# --------------------------------------------------------------------------

def auswahl_plz_de(tags: dict) -> bool:
    b = tags.get("boundary")
    return "postal_code" in tags and b in ("postal_code", "administrative")


def auswahl_plz_at(tags: dict) -> bool:
    return "postal_code:DE" in tags


def plz_gebiete(flaechen_de: list[Flaeche], flaechen_at: list[Flaeche]):
    """Bildet die PLZ-Gebietstabelle.

    Regeln:
    - DE: `boundary=postal_code` mit `postal_code`, sowie `boundary=administrative`
      mit `postal_code`. AT: Relationen mit `postal_code:DE`.
    - Werte, die nicht ^[0-9]{5}$ entsprechen (z. B. Listen "12345;12347"), werden
      nicht übernommen und protokolliert.
    - Ungültige Geometrien werden mit make_valid repariert und protokolliert.
    - Gibt es eine PLZ sowohl als `boundary=postal_code` als auch als
      `boundary=administrative`, gilt `boundary=postal_code`; der Fall wird
      protokolliert. Mehrere Relationen gleichen Typs mit derselben PLZ bleiben
      alle erhalten und werden als Duplikat protokolliert.

    Rückgabe: GeoDataFrame (WGS84) und Protokoll-DataFrame.
    """
    zeilen, protokoll = [], []
    for herkunft, flaechen, schluessel in (
        ("de", flaechen_de, "postal_code"),
        ("at", flaechen_at, "postal_code:DE"),
    ):
        for f in flaechen:
            wert = f.tags.get(schluessel, "").strip()
            typ = "postal_code" if herkunft == "at" else f.tags.get("boundary")
            if not RE_PLZ.match(wert):
                protokoll.append((f.osm_relation_id, wert, "plz_ungueltiges_format", herkunft))
                continue
            geom = f.geometrie
            if not shapely.is_valid(geom):
                protokoll.append((f.osm_relation_id, wert, "geometrie_repariert", shapely.is_valid_reason(geom)))
                geom = shapely.make_valid(geom)
                geom = _nur_flaechen(geom)
            if geom is None or geom.is_empty:
                protokoll.append((f.osm_relation_id, wert, "geometrie_leer", herkunft))
                continue
            zeilen.append({
                "plz": wert, "osm_relation_id": f.osm_relation_id, "typ": typ,
                "herkunft": herkunft, "geometry": geom,
            })
    gdf = gpd.GeoDataFrame(zeilen, columns=["plz", "osm_relation_id", "typ", "herkunft", "geometry"],
                           geometry="geometry", crs=CRS_WGS84)

    behalten = np.ones(len(gdf), dtype=bool)
    for plz, gruppe in gdf.groupby("plz"):
        if len(gruppe) < 2:
            continue
        hat_postal = (gruppe["typ"] == "postal_code").any()
        for idx, z in gruppe.iterrows():
            if hat_postal and z["typ"] == "administrative":
                behalten[gdf.index.get_loc(idx)] = False
                protokoll.append((z["osm_relation_id"], plz, "verdraengt_durch_postal_code", "administrative"))
        rest = gruppe[~((gruppe["typ"] == "administrative") & hat_postal)]
        if len(rest) > 1:
            for _, z in rest.iterrows():
                protokoll.append((z["osm_relation_id"], plz, "plz_doppelt", z["typ"]))
    gdf = gdf[behalten].sort_values(["plz", "osm_relation_id"]).reset_index(drop=True)
    prot = pd.DataFrame(protokoll, columns=["osm_relation_id", "wert", "befund", "detail"])
    return gdf, prot


def _nur_flaechen(geom):
    """Behält nach make_valid nur Polygon-Anteile."""
    if geom.geom_type in ("Polygon", "MultiPolygon"):
        return geom
    teile = [g for g in shapely.get_parts(geom) if g.geom_type in ("Polygon", "MultiPolygon")]
    if not teile:
        return None
    return shapely.union_all(teile)


# --------------------------------------------------------------------------
# Verwaltungsgrenzen
# --------------------------------------------------------------------------

def auswahl_verwaltung(tags: dict) -> bool:
    return tags.get("boundary") == "administrative" and (
        "de:amtlicher_gemeindeschluessel" in tags or "de:regionalschluessel" in tags
    )


def _schluessel(tags: dict) -> tuple[str, str]:
    ags = tags.get("de:amtlicher_gemeindeschluessel", "").strip()
    ars = tags.get("de:regionalschluessel", "").strip()
    return ags, ars


def gemeinden(flaechen: list[Flaeche]):
    """Ermittelt die Gemeindeebene aus OSM-Verwaltungsgrenzen.

    Gemeinde-Kandidaten sind Relationen mit admin_level 4, 6 oder 8 und einem
    8-stelligen `de:amtlicher_gemeindeschluessel`. Ebene 4 und 6 zählen nur als
    Gemeinde, wenn es keine Gemeinde tieferer Ebene mit demselben Land- bzw.
    Kreispräfix gibt. Damit gelten Berlin und Hamburg (Ebene 4) sowie kreisfreie
    Städte (Ebene 6) als Gemeinden, Landkreise und Bremen (Land) aber nicht.

    Kreis- und Landesnamen kommen aus Relationen der Ebene 6 bzw. 4, deren
    Schlüssel-Präfix passt. Fehlt ein Wert, bleibt das Feld leer.

    Rückgabe: GeoDataFrame (WGS84) und Protokoll-DataFrame.
    """
    protokoll = []
    kand = []
    kreise: dict[str, str] = {}
    laender: dict[str, str] = {}
    for f in flaechen:
        lvl = f.tags.get("admin_level", "")
        ags, ars = _schluessel(f.tags)
        name = f.tags.get("name", "")
        schluessel = ags or ars
        if lvl == "4" and len(schluessel) >= 2:
            laender.setdefault(schluessel[:2], name)
        if lvl == "6" and len(schluessel) >= 5:
            kreise.setdefault(schluessel[:5], name)
        if lvl not in GEMEINDE_EBENEN:
            if RE_AGS.match(ags):
                protokoll.append((f.osm_relation_id, ags, "ags_auf_anderer_ebene", lvl))
            continue
        if not RE_AGS.match(ags):
            continue
        geom = f.geometrie
        if not shapely.is_valid(geom):
            protokoll.append((f.osm_relation_id, ags, "geometrie_repariert", shapely.is_valid_reason(geom)))
            geom = _nur_flaechen(shapely.make_valid(geom))
            if geom is None:
                continue
        kand.append({"osm_relation_id": f.osm_relation_id, "admin_level": int(lvl), "ags": ags,
                     "ars": ars if RE_ARS.match(ars) else "", "gemeinde_name": name, "geometry": geom})
        if ars and not RE_ARS.match(ars):
            protokoll.append((f.osm_relation_id, ars, "ars_ungueltiges_format", lvl))

    df = pd.DataFrame(kand, columns=["osm_relation_id", "admin_level", "ags", "ars", "gemeinde_name", "geometry"])
    ebene8 = df[df["admin_level"] == 8]
    praefix5 = set(ebene8["ags"].str[:5])
    praefix2 = set(df[df["admin_level"] >= 6]["ags"].str[:2])
    praefix5_6 = set(df[df["admin_level"] == 6]["ags"].str[:5]) | praefix5

    def ist_gemeinde(z) -> bool:
        if z.admin_level == 8:
            return True
        if z.admin_level == 6:
            return z.ags[:5] not in praefix5
        return z.ags[:2] not in praefix2 and z.ags[:5] not in praefix5_6

    df = df[[ist_gemeinde(z) for z in df.itertuples()]]
    # Gleiche AGS mehrfach: tiefste Ebene behalten, Fall protokollieren
    df = df.sort_values(["ags", "admin_level", "osm_relation_id"], ascending=[True, False, True])
    doppelt = df[df.duplicated("ags", keep="first")]
    for z in doppelt.itertuples():
        protokoll.append((z.osm_relation_id, z.ags, "ags_doppelt_verworfen", str(z.admin_level)))
    df = df.drop_duplicates("ags", keep="first").copy()

    df["kreis_schluessel"] = df["ags"].str[:5]
    df["land_schluessel"] = df["ags"].str[:2]
    kreis_name = []
    for z in df.itertuples():
        if z.admin_level in (4, 6):  # Stadtstaat bzw. kreisfreie Stadt: Kreis ist die Gemeinde selbst
            kreis_name.append(kreise.get(z.kreis_schluessel) or z.gemeinde_name)
        else:
            kreis_name.append(kreise.get(z.kreis_schluessel, ""))
    df["kreis_name"] = kreis_name
    df["land_name"] = [laender.get(k, "") for k in df["land_schluessel"]]
    for z in df.itertuples():
        if not z.ars:
            protokoll.append((z.osm_relation_id, z.ags, "ars_fehlt", ""))
        if not z.kreis_name:
            protokoll.append((z.osm_relation_id, z.ags, "kreis_name_fehlt", z.kreis_schluessel))
        if not z.land_name:
            protokoll.append((z.osm_relation_id, z.ags, "land_name_fehlt", z.land_schluessel))

    gdf = gpd.GeoDataFrame(df.reset_index(drop=True), geometry="geometry", crs=CRS_WGS84)
    return gdf, pd.DataFrame(protokoll, columns=["osm_relation_id", "wert", "befund", "detail"])


def nur_deutschland(plz: gpd.GeoDataFrame, gem: gpd.GeoDataFrame, min_anteil: float = 0.5):
    """Entfernt DE-Relationen, deren Fläche überwiegend außerhalb der OSM-Gemeinden liegt.

    Hintergrund: Der Deutschland-Extrakt enthält Grenzrelationen der Nachbarstaaten
    (z. B. französische Gemeinden mit fünfstelligem `postal_code`). Relationen aus dem
    Österreich-Extrakt (`postal_code:DE`) sind ausgenommen.
    """
    p = plz.to_crs(CRS_METRISCH)
    de = shapely.union_all(gem.to_crs(CRS_METRISCH).geometry.values)
    shapely.prepare(de)
    flaeche = shapely.area(p.geometry.values)
    innen = shapely.area(shapely.intersection(p.geometry.values, de))
    anteil = np.divide(innen, flaeche, out=np.zeros_like(flaeche), where=flaeche > 0)
    raus = (plz["herkunft"].values == "de") & (anteil < min_anteil)
    prot = pd.DataFrame({"osm_relation_id": plz["osm_relation_id"].values[raus], "wert": plz["plz"].values[raus],
                         "befund": "ausserhalb_deutschlands",
                         "detail": [f"anteil_in_de={x:.3f}" for x in anteil[raus]]})
    return plz[~raus].reset_index(drop=True), prot


# --------------------------------------------------------------------------
# Verschneidung und Adressen
# --------------------------------------------------------------------------

def verschneide(plz: gpd.GeoDataFrame, gem: gpd.GeoDataFrame) -> pd.DataFrame:
    """Schnittfläche und Anteile je Paar (PLZ-Relation, Gemeinde) in EPSG:25832."""
    p = plz.to_crs(CRS_METRISCH).reset_index(drop=True)
    g = gem.to_crs(CRS_METRISCH).reset_index(drop=True)
    pa = shapely.area(p.geometry.values)
    ga = shapely.area(g.geometry.values)
    tree = shapely.STRtree(g.geometry.values)
    ip, ig = tree.query(p.geometry.values, predicate="intersects")
    schnitt = shapely.area(shapely.intersection(p.geometry.values[ip], g.geometry.values[ig]))
    m = schnitt > 0
    ip, ig, schnitt = ip[m], ig[m], schnitt[m]
    df = pd.DataFrame({
        "_ip": ip, "_ig": ig,
        "plz": p["plz"].values[ip], "osm_relation_id": p["osm_relation_id"].values[ip],
        "ags": g["ags"].values[ig],
        "flaeche_schnitt_m2": schnitt,
        "anteil_an_plz": schnitt / pa[ip],
        "anteil_an_gemeinde": schnitt / ga[ig],
    })
    df["unter_schwelle"] = (
        (df["anteil_an_plz"] < SCHWELLE_ANTEIL)
        & (df["anteil_an_gemeinde"] < SCHWELLE_ANTEIL)
        & (df["flaeche_schnitt_m2"] < SCHWELLE_FLAECHE_M2)
    )
    return df


def adressen_zuordnen(adr: Adressen, plz: gpd.GeoDataFrame, gem: gpd.GeoDataFrame,
                      blockgroesse: int = 2_000_000) -> pd.DataFrame:
    """Ordnet jede Adresse per Point-in-Polygon einer PLZ-Fläche und einer Gemeinde zu.

    Rückgabe: je Adresse Index der PLZ-Fläche (`_ip`), der Gemeinde (`_ig`),
    addr:postcode und addr:city. Liegt ein Punkt in mehreren Flächen derselben
    Ebene (Überlappung), zählt er für jede.
    """
    p = plz.to_crs(CRS_METRISCH).geometry.values
    g = gem.to_crs(CRS_METRISCH).geometry.values
    tp, tg = shapely.STRtree(p), shapely.STRtree(g)
    lon = np.asarray(adr.lon, dtype=float)
    lat = np.asarray(adr.lat, dtype=float)
    postcode = np.asarray(adr.postcode, dtype=object)
    city = np.asarray(adr.city, dtype=object)
    from pyproj import Transformer
    tr = Transformer.from_crs(CRS_WGS84, CRS_METRISCH, always_xy=True)
    teile = []
    for start in range(0, len(lon), blockgroesse):
        sl = slice(start, start + blockgroesse)
        x, y = tr.transform(lon[sl], lat[sl])
        pts = shapely.points(x, y)
        a_p, i_p = tp.query(pts, predicate="within")
        a_g, i_g = tg.query(pts, predicate="within")
        dp = pd.DataFrame({"_a": a_p + start, "_ip": i_p})
        dg = pd.DataFrame({"_a": a_g + start, "_ig": i_g})
        teile.append(dp.merge(dg, on="_a", how="left"))
    df = pd.concat(teile, ignore_index=True) if teile else pd.DataFrame(columns=["_a", "_ip", "_ig"])
    df["postcode"] = postcode[df["_a"].to_numpy(dtype=int)] if len(df) else []
    df["city"] = city[df["_a"].to_numpy(dtype=int)] if len(df) else []
    return df


def haeufigster_ort(staedte: pd.Series) -> str:
    """Häufigster addr:city-Wert; bei Gleichstand alphabetisch erster."""
    c = Counter(s.strip() for s in staedte if isinstance(s, str) and s.strip())
    if not c:
        return ""
    maxn = max(c.values())
    return sorted(k for k, n in c.items() if n == maxn)[0]


def baue_tabellen(plz: gpd.GeoDataFrame, gem: gpd.GeoDataFrame, paare: pd.DataFrame,
                  adr_zuordnung: pd.DataFrame):
    """Erzeugt die Tabellen `plz` und `plz_gemeinde` sowie Kennzahlen."""
    # Adressen je Paar
    a = adr_zuordnung.dropna(subset=["_ig"])
    a = a.assign(_ig=a["_ig"].astype(int))
    anz = a.groupby(["_ip", "_ig"]).size().rename("adressen_anzahl").reset_index()
    pg = paare.merge(anz, on=["_ip", "_ig"], how="left")
    pg["adressen_anzahl"] = pg["adressen_anzahl"].fillna(0).astype(int)

    g = gem.reset_index(drop=True)
    for spalte in ("ars", "gemeinde_name", "kreis_schluessel", "kreis_name", "land_schluessel", "land_name"):
        pg[spalte] = g[spalte].values[pg["_ig"].to_numpy()]
    pg["ist_hauptgemeinde"] = False
    haupt = pg.sort_values(["_ip", "anteil_an_plz", "ags"], ascending=[True, False, True]).drop_duplicates("_ip")
    pg.loc[haupt.index, "ist_hauptgemeinde"] = True

    # Ortsnamen
    zeilen = []
    staedte = adr_zuordnung.groupby("_ip")["city"].apply(haeufigster_ort)
    hg = haupt.set_index("_ip")["gemeinde_name"]
    for ip, z in plz.reset_index(drop=True).iterrows():
        ort = staedte.get(ip, "")
        quelle = "addr_city"
        if not ort:
            ort, quelle = hg.get(ip, ""), "gemeinde_name"
        if not ort:
            quelle = ""
        zeilen.append({"plz": z["plz"], "ort": ort, "ort_quelle": quelle,
                       "osm_relation_id": int(z["osm_relation_id"])})
    plz_tab = pd.DataFrame(zeilen, columns=["plz", "ort", "ort_quelle", "osm_relation_id"])

    spalten = ["plz", "ags", "ars", "gemeinde_name", "kreis_schluessel", "kreis_name",
               "land_schluessel", "land_name", "flaeche_schnitt_m2", "anteil_an_plz",
               "anteil_an_gemeinde", "adressen_anzahl", "ist_hauptgemeinde", "unter_schwelle"]
    pg = pg.sort_values(["plz", "ags"])
    pg["flaeche_schnitt_m2"] = pg["flaeche_schnitt_m2"].round(1)
    pg["anteil_an_plz"] = pg["anteil_an_plz"].round(6)
    pg["anteil_an_gemeinde"] = pg["anteil_an_gemeinde"].round(6)

    # Kennzahlen
    mit_plz = adr_zuordnung.dropna(subset=["_ip"])
    plz_der_flaeche = plz["plz"].values[mit_plz["_ip"].to_numpy(dtype=int)]
    kz = {
        "adressen_in_plz_flaeche": int(mit_plz["_a"].nunique()),
        "adressen_postcode_abweichend": int((mit_plz["postcode"].values != plz_der_flaeche).sum()),
        "plz_ohne_gemeinde": int(len(set(range(len(plz))) - set(paare["_ip"]))),
        "plz_ort_quelle_addr_city": int((plz_tab["ort_quelle"] == "addr_city").sum()),
        "plz_ort_quelle_gemeinde_name": int((plz_tab["ort_quelle"] == "gemeinde_name").sum()),
        "plz_ohne_ort": int((plz_tab["ort"] == "").sum()),
        "paare": int(len(pg)),
        "paare_unter_schwelle": int(pg["unter_schwelle"].sum()),
        "paare_ohne_ars": int((pg["ars"] == "").sum()),
    }
    return plz_tab, pg[spalten].reset_index(drop=True), kz
