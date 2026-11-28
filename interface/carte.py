"""Carte des sites et des flux de requêtes (Folium)."""
from html import escape

import folium
import pandas as pd

from interface.graphiques import CRITIQUE, GRIS, couleurs_sites
from interface.outils import nombre
from optimisation.chargement_donnees import ErreurDonnees

# Fond Esri sans clé (OpenStreetMap refuse la carte exportée ouverte depuis un fichier : erreur 403).
FOND = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}"
ATTRIBUTION = "Tiles &copy; Esri &mdash; Source: Esri, HERE, Garmin, USGS, Intermap, NRCAN"


def positions(table_sites):
    """site -> (latitude, longitude), à partir de sites.csv."""
    if not {"site_id", "lat", "lon"} <= set(table_sites.columns):
        raise ErreurDonnees("sites.csv : la carte a besoin des colonnes lat et lon")
    lat, lon = (pd.to_numeric(table_sites[c], errors="coerce") for c in ("lat", "lon"))
    if not (lat.between(-90, 90).all() and lon.between(-180, 180).all()):
        raise ErreurDonnees("sites.csv : coordonnées lat et lon invalides")
    return {j: (float(a), float(o)) for j, a, o in zip(table_sites["site_id"], lat, lon)}


def volumes(r, heure=None):
    """(région, site) -> requêtes sur la journée, ou pendant une heure."""
    total = {}
    for (i, j, t), q in r.m2.flux.items():
        if heure is None or t == heure:
            total[i, j] = total.get((i, j), 0) + q
    return total


def etat(r, j):
    return "ouvert" if j in r.sites_en_service else "en panne" if j in r.m1.ouverts else "fermé"


def _courbe(a, b, courbure=0.12, pas=24):
    """Points d'un arc de a vers b : l'aller et le retour ne se superposent pas."""
    milieu = ((a[0] + b[0]) / 2 + courbure * (b[1] - a[1]),
              (a[1] + b[1]) / 2 - courbure * (b[0] - a[0]))
    return [tuple((1 - u) ** 2 * a[c] + 2 * u * (1 - u) * milieu[c] + u ** 2 * b[c] for c in (0, 1))
            for u in (k / pas for k in range(pas + 1))]


def construire_carte(r, coordonnees, villes, heure=None, sombre=False):
    d = r.donnees
    couleurs = couleurs_sites(d.sites, sombre)
    carte = folium.Map(tiles=FOND, attr=ATTRIBUTION, control_scale=True)
    flux = volumes(r, heure)
    maximum = max((q for (i, j), q in flux.items() if i != j), default=1)
    demande = {}
    for (i, _), q in flux.items():
        demande[i] = demande.get(i, 0) + q

    # Lignes : requêtes d'une ville vers un autre site (couleur du site receveur).
    for (i, j), q in sorted(flux.items(), key=lambda element: element[1]):
        if i == j or q < 1 or i not in coordonnees:
            continue
        texte = (f"{escape(str(i))} → {escape(str(j))} : {nombre(q / 1e6, 1)} millions de "
                 f"requêtes ({nombre(100 * q / demande[i])} % de {escape(str(i))})")
        folium.PolyLine(_courbe(coordonnees[i], coordonnees[j]), color=couleurs[j],
                        weight=2 + 8 * q / maximum, opacity=0.75, tooltip=texte).add_to(carte)

    # Les sites ouverts sont dessinés en dernier : leur étiquette reste au premier plan.
    for j in sorted(d.sites, key=lambda site: etat(r, site) == "ouvert"):
        situation = etat(r, j)
        recues = sum(q for (_, site), q in flux.items() if site == j)
        locales = flux.get((j, j), 0)
        couleur = {"ouvert": couleurs[j], "en panne": CRITIQUE, "fermé": GRIS}[situation]
        details = [
            f"<b>{escape(str(villes.get(j, j)))} ({escape(str(j))})</b>",
            f"Site {situation}",
            f"Requêtes traitées ici : {nombre(recues / 1e6, 1)} millions",
            f"dont celles de la ville : {nombre(locales / 1e6, 1)} millions",
            f"Capacité : {nombre(d.capacite[j])} kW",
            f"Coût d'ouverture : {nombre(d.cout_ouverture[j] / 1e6)} millions €",
            f"Prix moyen : {nombre(sum(d.prix[j, t] for t in d.heures) / len(d.heures), 3)}"
            " € par kWh",
            f"CO₂ moyen : {nombre(sum(d.carbone[j, t] for t in d.heures) / len(d.heures))}"
            " g par kWh",
        ]
        folium.CircleMarker(
            coordonnees[j], radius=14 if situation == "ouvert" else 8, color=couleur,
            fill=True, fill_color=couleur, fill_opacity=0.9, weight=3,
            popup=folium.Popup("<br>".join(details), max_width=320),
            tooltip=folium.Tooltip(
                f"{escape(str(j))} · {situation}", permanent=True,
                direction="left" if situation == "ouvert" else "top"),
        ).add_to(carte)

    latitudes, longitudes = zip(*(coordonnees[j] for j in d.sites))
    carte.fit_bounds([[min(latitudes), min(longitudes)], [max(latitudes), max(longitudes)]], padding=(40, 40))
    return carte
