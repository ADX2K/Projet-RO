"""Fonctions de l'interface qui n'affichent rien : import des fichiers, réglages, tableaux."""
import io
import math
from pathlib import Path

import pandas as pd

from optimisation import m3_planification_entrainements as m3
from optimisation.chargement_donnees import FICHIERS, ErreurDonnees

LECTEURS = {"csv": pd.read_csv, "xlsx": pd.read_excel,
            "json": lambda f: pd.read_json(f, precise_float=True)}  # sans precise_float : 0.00024000000000000003
NOMS = {Path(fichier).stem: cle for cle, fichier in FICHIERS.items()}  # "latences" -> "latence"

LIBELLES_PARAMETRES = {
    "B_budget_MEUR": "Budget (millions €)",
    "L_max_ms": "Latence maximale (ms)",
    "lambda_prix_carbone_EUR_par_tonne": "Prix du carbone (€/t)",
    "rho_reserve": "Réserve de capacité",
    "E_seuil_non_servi": "Seuil de requêtes non servies",
    "N_max_coupures": "Coupures maximales",
    "R_cout_redemarrage_EUR": "Coût d'un démarrage (€)",
    "premier_demarrage_facture": "Premier démarrage facturé",
    "amortissement_annees": "Amortissement (années)",
    "penalite_non_servi_EUR_par_req": "Pénalité par requête non servie (€)",
    "penalite_entrainement_abandonne_EUR": "Pénalité d'abandon (€)",
    "resister_a_une_panne": "Résister à la panne d'un site",
}
OUI_NON = ("premier_demarrage_facture", "resister_a_une_panne")  # 1 = oui, 0 = non

# indicateur -> (libellé, nombre de décimales)
INDICATEURS = {
    "cout_total_EUR": ("Coût total (€)", 0),
    "investissement_amorti_EUR": ("Part de l'investissement (€)", 0),
    "electricite_EUR": ("Électricité (€)", 0),
    "carbone_EUR": ("Carbone (€)", 0),
    "demarrages_EUR": ("Démarrages (€)", 0),
    "penalite_non_servi_EUR": ("Pénalité non servi (€)", 0),
    "penalite_abandon_EUR": ("Pénalité d'abandon (€)", 0),
    "emissions_tCO2": ("Émissions (t de CO₂)", 1),
    "investissement_MEUR": ("Investissement (millions €)", 0),
    "sites_ouverts": ("Sites ouverts", None),
    "sites_en_service": ("Sites en service", None),
    "non_servi_pct": ("Requêtes non servies (%)", 2),
    "latence_moyenne_ms": ("Latence moyenne (ms)", 1),
    "entrainements_abandonnes": ("Entraînements abandonnés", 0),
    "gain_batterie_EUR": ("Gain des batteries (€)", 0),
}


def nombre(valeur, decimales=0):
    """Écriture française : 150 469 ou 31,84."""
    return f"{valeur:,.{decimales}f}".replace(",", " ").replace(".", ",")


def lire_tables(dossier, fichiers=()):
    """Tables du dossier, remplacées par les fichiers importés [(nom, octets)] ; renvoie aussi les clés importées."""
    importees = {}
    for nom, contenu in fichiers:
        chemin = Path(nom)
        cle = NOMS.get(chemin.stem.lower())
        extension = chemin.suffix.lower().lstrip(".")
        if cle is None or extension not in LECTEURS:
            raise ErreurDonnees(f"{nom} : nom non reconnu. Noms attendus : {', '.join(NOMS)} "
                                "(en .csv, .xlsx ou .json)")
        if cle in importees:
            raise ErreurDonnees(f"{nom} : ce tableau est importé deux fois")
        try:
            importees[cle] = LECTEURS[extension](io.BytesIO(contenu))
        except Exception as erreur:  # chaque format a ses propres erreurs
            raise ErreurDonnees(f"{nom} : lecture impossible ({erreur})") from erreur

    tables = {}
    for cle, fichier in FICHIERS.items():
        try:
            tables[cle] = importees[cle] if cle in importees else pd.read_csv(Path(dossier) / fichier)
        except (OSError, ValueError) as erreur:
            raise ErreurDonnees(f"{fichier} : lecture impossible ({erreur})") from erreur
    return tables, sorted(importees)


def reglages_par_defaut(d):
    """Valeurs de départ des réglages, dans les unités de parametres.csv."""
    p = d.params
    return {
        "B_budget_MEUR": p.budget / 1e6,
        "L_max_ms": p.l_max,
        "lambda_prix_carbone_EUR_par_tonne": p.lam,
        "rho_reserve": p.rho,
        "E_seuil_non_servi": p.seuil_non_servi,
        "N_max_coupures": p.n_max,
        "R_cout_redemarrage_EUR": p.cout_redemarrage,
        "premier_demarrage_facture": int(p.premier_demarrage_facture),
        "amortissement_annees": p.amortissement_annees,
        "penalite_non_servi_EUR_par_req": p.penalite_non_servi,
        "penalite_entrainement_abandonne_EUR": p.penalite_abandon,
        "resister_a_une_panne": int(p.resister_a_une_panne),
    }


def construire_scenario(d, parametres, demande_pct=0, interdits=(), pannes=(), taille_batteries=1.0, rendement=None):
    """Scénario contenant uniquement ce qui diffère de la situation de départ."""
    defauts = reglages_par_defaut(d)
    modifies = {nom: v for nom, v in parametres.items() if not math.isclose(v, defauts[nom], rel_tol=1e-9, abs_tol=1e-12)}
    champs = {
        "parametres": modifies,
        "facteur_demande": 1 + demande_pct / 100 if demande_pct else None,
        "sites_interdits": list(interdits),
        "sites_en_panne": list(pannes),
        "taille_batteries": taille_batteries if taille_batteries != 1 else None,
        "rendement_batteries": rendement,
    }
    return {cle: v for cle, v in champs.items() if v not in (None, {}, [])}


def decrire(scenario):
    """Liste lisible des changements d'un scénario."""
    textes = [f"{LIBELLES_PARAMETRES.get(nom, nom)} = " + (("oui" if v else "non") if nom in OUI_NON else f"{v:g}")
              for nom, v in scenario.get("parametres", {}).items()]
    if "facteur_demande" in scenario:
        textes.append(f"Demande {100 * (scenario['facteur_demande'] - 1):+.0f} %")
    if scenario.get("sites_interdits"):
        textes.append("Sites interdits : " + ", ".join(scenario["sites_interdits"]))
    if scenario.get("sites_en_panne"):
        textes.append("Sites en panne : " + ", ".join(scenario["sites_en_panne"]))
    if "taille_batteries" in scenario:
        textes.append(f"Batteries × {scenario['taille_batteries']:g}")
    if "rendement_batteries" in scenario:
        textes.append(f"Rendement des batteries = {scenario['rendement_batteries']:g}")
    return textes


def table_couts(r):
    cles = ["investissement_amorti_EUR", "electricite_EUR", "carbone_EUR", "demarrages_EUR",
            "penalite_non_servi_EUR", "penalite_abandon_EUR", "cout_total_EUR"]
    return pd.DataFrame([(INDICATEURS[c][0].replace(" (€)", ""), nombre(r.indicateurs[c])) for c in cles],
                        columns=["Poste", "Montant (€)"])


def table_sites(r, villes):
    d = r.donnees
    demande = sum(d.demande.values())
    lignes = []
    for j in d.sites:
        etat = "Ouvert" if j in r.sites_en_service else "En panne" if j in r.m1.ouverts else "Fermé"
        servies = sum(q for (_, site, _), q in r.m2.flux.items() if site == j)
        lignes.append((j, villes.get(j, j), etat, nombre(d.cout_ouverture[j] / 1e6),
                       nombre(100 * servies / demande if demande else 0, 1)))
    return pd.DataFrame(lignes, columns=["Site", "Ville", "Décision", "Ouverture (millions €)", "Part des requêtes (%)"])


def table_flux(r):
    """Pour chaque région : la part de ses requêtes envoyée à chaque site."""
    d = r.donnees
    lignes = []
    for i in d.regions:
        demande = sum(d.demande[i, t] for t in d.heures) or 1
        ligne = {"Région": i}
        for j in r.sites_en_service:
            ligne[f"vers {j} (%)"] = round(100 * sum(r.m2.flux.get((i, j, t), 0) for t in d.heures) / demande, 1)
        ligne["non servi (%)"] = round(100 * sum(r.m2.non_servi[i, t] for t in d.heures) / demande, 1)
        lignes.append(ligne)
    return pd.DataFrame(lignes)


def table_planning(r):
    lignes = []
    for k in r.donnees.jobs:
        job = r.donnees.entrainements[k]
        planning = ("Abandonné : pas assez de place" if k in r.m3.abandonnes else
                    " puis ".join(f"{debut}h-{fin}h à {site}" for site, debut, fin in m3.blocs(r.m3.planning[k])))
        lignes.append((k, f"{job['debut']}h à {job['fin'] + 1}h", r.m3.demarrages[k], planning))
    return pd.DataFrame(lignes, columns=["Calcul", "Fenêtre autorisée", "Démarrages", "Planning"])


def table_batterie(r, site):
    m4 = r.m4
    return pd.DataFrame([(t, m4.consommation[site, t], m4.reseau[site, t], m4.entree[site, t],
                          m4.sortie[site, t], m4.stock[site, t]) for t in r.donnees.heures],
                        columns=["Heure", "Consommation (kW)", "Réseau (kW)", "Charge (kW)",
                                 "Décharge (kW)", "Stock (kWh)"]).round(0)


def table_comparaison(indicateurs_par_nom):
    """Une colonne par situation, une ligne par indicateur."""
    return pd.DataFrame(
        {nom: [str(ind[cle]) if dec is None else nombre(ind[cle], dec) for cle, (_, dec) in INDICATEURS.items()]
         for nom, ind in indicateurs_par_nom.items()},
        index=[libelle for libelle, _ in INDICATEURS.values()])
