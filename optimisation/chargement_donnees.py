"""Chargement et validation des données d'entrée.

`charger(dossier)` lit les CSV ; `construire(tables)` accepte des DataFrames (fichiers importés).
Toute donnée invalide provoque une `ErreurDonnees` qui indique où corriger.
"""
import math
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

FICHIERS = {
    "sites": "sites.csv",
    "latence": "latences.csv",
    "demande": "demande.csv",
    "carbone": "intensite_carbone.csv",
    "prix": "prix_electricite.csv",
    "parametres": "parametres.csv",
    "entrainements": "entrainements.csv",
    "batterie": "batteries.csv",
}

COLONNES = {
    "sites": ["site_id", "capacite_K_kW", "PUE", "cout_ouverture_f_MEUR"],
    "latence": ["region_i", "site_j", "latence_RTT_ms_estimee"],
    "demande": ["region_i", "heure_UTC", "requetes_par_heure"],
    "carbone": ["site_j", "heure_UTC", "intensite_c_gCO2_par_kWh"],
    "prix": ["site_j", "heure_UTC", "prix_N_EUR_par_kWh"],
    "parametres": ["parametre", "valeur"],
    "entrainements": ["job_k", "puissance_p_kW", "travail_W_kWh", "heure_debut_a_UTC", "heure_fin_b_UTC"],
    "batterie": ["site_j", "S_max_kWh", "b_max_kW", "S0_kWh", "eta"],
}

# Colonnes qui identifient une ligne (pas de doublon permis).
CLES = {
    "sites": ["site_id"],
    "latence": ["region_i", "site_j"],
    "demande": ["region_i", "heure_UTC"],
    "carbone": ["site_j", "heure_UTC"],
    "prix": ["site_j", "heure_UTC"],
    "parametres": ["parametre"],
    "entrainements": ["job_k"],
    "batterie": ["site_j"],
}
TEXTES = {"site_id", "region_i", "site_j", "job_k", "parametre", "valeur"}  # les autres : nombres >= 0
ENTIERS = {"heure_UTC", "heure_debut_a_UTC", "heure_fin_b_UTC"}

_POSITIF = (lambda v: v >= 0, "doit être positif ou nul")
_NON_NUL = (lambda v: v > 0, "doit être strictement positif")
_OUI_NON = (lambda v: v in (0, 1), "écrire 1 (oui) ou 0 (non)")

# nom dans parametres.csv -> (attribut, (valeur acceptée ?, règle affichée))
PARAMETRES = {
    "e_kWh_par_requete": ("e", _NON_NUL),
    "rho_reserve": ("rho", (lambda v: 0 <= v < 1, "doit être au moins 0 et inférieur à 1")),
    "lambda_prix_carbone_EUR_par_tonne": ("lam", _POSITIF),
    "L_max_ms": ("l_max", _POSITIF),
    "B_budget_MEUR": ("budget", _POSITIF),
    "E_seuil_non_servi": ("seuil_non_servi", (lambda v: 0 <= v <= 1, "doit être entre 0 et 1")),
    "N_max_coupures": ("n_max", (lambda v: v >= 0 and v == int(v), "doit être un entier positif ou nul")),
    "R_cout_redemarrage_EUR": ("cout_redemarrage", _POSITIF),
    "penalite_non_servi_EUR_par_req": ("penalite_non_servi", _POSITIF),
    "amortissement_annees": ("amortissement_annees", _NON_NUL),
    "penalite_entrainement_abandonne_EUR": ("penalite_abandon", _POSITIF),
    "premier_demarrage_facture": ("premier_demarrage_facture", _OUI_NON),
    "resister_a_une_panne": ("resister_a_une_panne", _OUI_NON),
}


class ErreurDonnees(ValueError):
    """Fichier absent, colonne manquante ou valeur incohérente."""


@dataclass(frozen=True)
class Parametres:
    e: float                  # kWh par requête
    rho: float                # réserve de capacité
    lam: float                # prix du carbone, EUR/t
    l_max: float              # latence maximale, ms
    budget: float             # EUR
    seuil_non_servi: float    # E
    n_max: int                # coupures maximales par entraînement
    cout_redemarrage: float   # EUR
    penalite_non_servi: float # EUR par requête non servie
    amortissement_annees: float
    penalite_abandon: float   # EUR par entraînement non réalisé
    premier_demarrage_facture: bool
    resister_a_une_panne: bool


@dataclass(frozen=True)
class Donnees:
    sites: list
    regions: list
    heures: list
    jobs: list
    capacite: dict        # j -> kW
    pue: dict             # j -> -
    cout_ouverture: dict  # j -> EUR
    latence: dict         # (i, j) -> ms
    demande: dict         # (i, t) -> requêtes/h
    carbone: dict         # (j, t) -> gCO2/kWh
    prix: dict            # (j, t) -> EUR/kWh
    entrainements: dict   # k -> dict(p, W, debut, fin)
    batterie: dict        # j -> dict(s_max, b_max, s0, eta)
    params: Parametres


def charger(dossier):
    tables = {}
    for nom, fichier in FICHIERS.items():
        chemin = Path(dossier) / fichier
        if not chemin.is_file():
            raise ErreurDonnees(f"Fichier introuvable : {chemin}")
        try:
            tables[nom] = pd.read_csv(chemin)
        except ValueError as erreur:
            raise ErreurDonnees(f"{fichier} : lecture impossible ({erreur})") from erreur
    return construire(tables)


def _refuser(nom, table, colonne, fautes, raison):
    """Signale la première ligne fautive (la ligne 1 du fichier est l'en-tête)."""
    if fautes.any():
        i = int(fautes.to_numpy().argmax())
        raise ErreurDonnees(f"{FICHIERS[nom]}, ligne {i + 2}, colonne {colonne} : « {table[colonne].iloc[i]} » {raison}")


def _verifier(tables):
    """Contrôle chaque table et renvoie une copie dont les nombres sont convertis."""
    propres = {}
    for nom, colonnes in COLONNES.items():
        if nom not in tables:
            raise ErreurDonnees(f"Table manquante : {nom}")
        table = tables[nom].reset_index(drop=True)  # copie : l'original reste intact
        absentes = [c for c in colonnes if c not in table.columns]
        if absentes:
            raise ErreurDonnees(f"{FICHIERS[nom]} : colonnes manquantes {absentes}")
        if table.empty:
            raise ErreurDonnees(f"{FICHIERS[nom]} : aucune ligne de données")
        for colonne in colonnes:
            vides = table[colonne].isna()
            if vides.any():
                raise ErreurDonnees(f"{FICHIERS[nom]}, ligne {int(vides.argmax()) + 2}, colonne {colonne} : valeur vide")
            if colonne in TEXTES:
                continue
            nombres = pd.to_numeric(table[colonne], errors="coerce")
            _refuser(nom, table, colonne, nombres.isna() | (nombres.abs() == math.inf),
                     "n'est pas un nombre (point décimal, sans espace ni unité)")
            _refuser(nom, table, colonne, nombres < 0, "ne peut pas être négatif")
            if colonne in ENTIERS:
                _refuser(nom, table, colonne, nombres % 1 != 0, "doit être un nombre entier")
                nombres = nombres.astype(int)
            table[colonne] = nombres
        doubles = table.duplicated(CLES[nom])
        if doubles.any():
            raise ErreurDonnees(f"{FICHIERS[nom]}, ligne {int(doubles.argmax()) + 2} : ligne en double pour {CLES[nom]}")
        propres[nom] = table
    return propres


def _serie(table, cles, valeur, attendues, nom):
    """Table -> dictionnaire ; toutes les combinaisons de clés sont exigées."""
    resultat = table.set_index(cles)[valeur].to_dict()
    manquantes = [c for c in attendues if c not in resultat]
    if manquantes:
        raise ErreurDonnees(f"{FICHIERS[nom]} : {len(manquantes)} combinaisons manquantes, par exemple {manquantes[0]}")
    return resultat


def convertir_parametre(nom, valeur):
    """Contrôle un paramètre ; renvoie (attribut, valeur dans l'unité du code)."""
    if nom not in PARAMETRES:
        raise ErreurDonnees(f"Paramètre inconnu : {nom}")
    attribut, (acceptee, regle) = PARAMETRES[nom]
    try:
        nombre = float(valeur)
    except (TypeError, ValueError):
        raise ErreurDonnees(f"Paramètre {nom} : « {valeur} » n'est pas un nombre "
                            "(point décimal, sans espace ni unité)") from None
    if not math.isfinite(nombre) or not acceptee(nombre):
        raise ErreurDonnees(f"Paramètre {nom} = {valeur} : {regle}")
    if nom == "B_budget_MEUR":
        nombre *= 1e6  # M EUR -> EUR
    elif nom == "N_max_coupures":
        nombre = int(nombre)
    elif nom in ("premier_demarrage_facture", "resister_a_une_panne"):
        nombre = bool(nombre)
    return attribut, nombre


def _parametres(table):
    valeurs = table.set_index("parametre")["valeur"].to_dict()
    manquants = [n for n in PARAMETRES if n not in valeurs]
    if manquants:
        raise ErreurDonnees(f"parametres.csv : paramètres manquants {manquants}")
    if pd.to_numeric(valeurs.get("delta_t_h", 1), errors="coerce") != 1:
        raise ErreurDonnees("Les modèles supposent un pas de temps de 1 heure (delta_t_h = 1)")
    return Parametres(**dict(convertir_parametre(n, valeurs[n]) for n in PARAMETRES))


def construire(tables):
    tables = _verifier(tables)
    _refuser("sites", tables["sites"], "PUE", tables["sites"]["PUE"] < 1, "doit être supérieur ou égal à 1")
    entr = tables["entrainements"]
    _refuser("entrainements", entr, "puissance_p_kW", entr["puissance_p_kW"] == 0, "doit être strictement positif")
    _refuser("entrainements", entr, "heure_fin_b_UTC", entr["heure_fin_b_UTC"] < entr["heure_debut_a_UTC"],
             "est avant l'heure de début")

    s = tables["sites"].set_index("site_id")
    sites = list(s.index)
    regions = list(dict.fromkeys(tables["demande"]["region_i"]))
    heures = sorted(int(t) for t in tables["demande"]["heure_UTC"].unique())
    if heures != list(range(heures[0], heures[0] + len(heures))):
        raise ErreurDonnees("demande.csv : les heures doivent être consécutives")

    entrainements = {k: dict(p=float(r.puissance_p_kW), W=float(r.travail_W_kWh),
                             debut=int(r.heure_debut_a_UTC), fin=int(r.heure_fin_b_UTC))
                     for k, r in entr.set_index("job_k").iterrows()}
    bat = tables["batterie"].set_index("site_j")
    sans_batterie = [j for j in sites if j not in bat.index]
    if sans_batterie:
        raise ErreurDonnees(f"batteries.csv : sites absents {sans_batterie}")
    batterie = {j: dict(s_max=float(r.S_max_kWh), b_max=float(r.b_max_kW), s0=float(r.S0_kWh), eta=float(r.eta))
                for j, r in bat.iterrows()}
    for j, b in batterie.items():
        if not (0 < b["eta"] <= 1 and b["s0"] <= b["s_max"]):
            raise ErreurDonnees(f"batteries.csv, site {j} : il faut 0 < eta <= 1 et S0_kWh <= S_max_kWh")

    ij = [(i, j) for i in regions for j in sites]
    it = [(i, t) for i in regions for t in heures]
    jt = [(j, t) for j in sites for t in heures]
    return Donnees(
        sites=sites,
        regions=regions,
        heures=heures,
        jobs=list(entrainements),
        capacite=s["capacite_K_kW"].to_dict(),
        pue=s["PUE"].to_dict(),
        cout_ouverture=(s["cout_ouverture_f_MEUR"] * 1e6).to_dict(),
        latence=_serie(tables["latence"], ["region_i", "site_j"], "latence_RTT_ms_estimee", ij, "latence"),
        demande=_serie(tables["demande"], ["region_i", "heure_UTC"], "requetes_par_heure", it, "demande"),
        carbone=_serie(tables["carbone"], ["site_j", "heure_UTC"], "intensite_c_gCO2_par_kWh", jt, "carbone"),
        prix=_serie(tables["prix"], ["site_j", "heure_UTC"], "prix_N_EUR_par_kWh", jt, "prix"),
        entrainements=entrainements,
        batterie=batterie,
        params=_parametres(tables["parametres"]),
    )
