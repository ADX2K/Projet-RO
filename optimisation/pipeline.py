"""Enchaîne les quatre modules : M1 -> M2 -> M3 -> M4.

Usage : python -m optimisation.pipeline [--scenario NOM | --tous | --liste]
"""
import argparse
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import gurobipy as gp
import pandas as pd

from . import m1_choix_sites as m1
from . import m2_routage_requetes as m2
from . import m3_planification_entrainements as m3
from . import m4_alimentation as m4
from .chargement_donnees import Donnees, ErreurDonnees, charger
from .commun import ErreurOptimisation
from .scenarios import appliquer, charger_scenarios


@dataclass
class ResultatChaine:
    donnees: Donnees        # données après application du scénario
    m1: m1.ResultatM1
    m2: m2.ResultatM2
    m3: m3.ResultatM3
    m4: m4.ResultatM4
    sites_en_service: list  # sites ouverts par M1, sans ceux en panne
    indicateurs: dict


def executer(d, scenario=None):
    """Résout la chaîne complète pour un scénario (point d'entrée de l'interface)."""
    scenario = scenario or {}
    d = appliquer(d, scenario)
    pannes = scenario.get("sites_en_panne", [])
    plafond_E = scenario.get("plafond_E", not pannes)  # panne : seuil E levé

    with gp.Env(params={"OutputFlag": 0}) as env:
        r1 = m1.resoudre(d, env, scenario.get("sites_interdits", []))
        # La panne suit l'investissement : M1 n'est pas recalculé.
        en_service = [j for j in r1.ouverts if j not in pannes]
        if not en_service:
            raise ErreurOptimisation("Aucun site ouvert n'est en service")
        # Après une panne, la place réservée aux entraînements n'a plus de sens : les requêtes passent d'abord.
        r2 = m2.resoudre(d, env, en_service, plafond_E, None if pannes else r1.charge_entrainements)
        r3 = m3.resoudre(d, env, en_service, r2.charge)
        r4 = m4.resoudre(d, env, en_service,
                         {(j, t): r2.charge[j, t] + r3.charge[j, t] for j in en_service for t in d.heures})
    return ResultatChaine(d, r1, r2, r3, r4, en_service, _indicateurs(d, r1, r2, r3, r4, en_service))


def executer_plusieurs(d, scenarios, travailleurs=4):
    """Résout {nom: scénario} en parallèle (environ 2× plus vite, mêmes résultats qu'en série).

    Renvoie {nom: résultat, ou l'erreur rencontrée}.
    """
    def un(scenario):
        try:
            return executer(d, scenario)
        except (ErreurDonnees, ErreurOptimisation) as erreur:
            return erreur

    if not scenarios:
        return {}
    with ThreadPoolExecutor(min(travailleurs, len(scenarios))) as pool:
        return dict(zip(scenarios, pool.map(un, scenarios.values())))


def _indicateurs(d, r1, r2, r3, r4, en_service):
    """Bilan du système ; l'énergie n'est comptée qu'une fois, par la facture de M4."""
    demande, servies = sum(d.demande.values()), sum(r2.flux.values())
    latence = sum(q * d.latence[i, j] for (i, j, _), q in r2.flux.items())
    facture = r4.cout_electricite + r4.cout_carbone
    return {
        "cout_total_EUR": r1.investissement_amorti + facture + r3.cout_redemarrage + r2.penalite + r3.penalite,
        "investissement_amorti_EUR": r1.investissement_amorti,
        "electricite_EUR": r4.cout_electricite,
        "carbone_EUR": r4.cout_carbone,
        "demarrages_EUR": r3.cout_redemarrage,
        "penalite_non_servi_EUR": r2.penalite,
        "penalite_abandon_EUR": r3.penalite,
        "emissions_tCO2": r4.emissions,
        "investissement_MEUR": r1.investissement / 1e6,
        "sites_ouverts": " ".join(r1.ouverts),
        "sites_en_service": " ".join(en_service),
        "non_servi_pct": 100 * sum(r2.non_servi.values()) / demande if demande else 0.0,
        "latence_moyenne_ms": latence / servies if servies else 0.0,
        "entrainements_abandonnes": len(r3.abandonnes),
        "gain_batterie_EUR": r4.cout_sans_batterie - facture,
    }


def exporter(r, dossier):
    """Écrit les indicateurs et le détail de chaque module."""
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(r.indicateurs.items(), columns=["indicateur", "valeur"]).to_csv(
        dossier / "indicateurs.csv", index=False)
    m1.exporter(r.donnees, r.m1, dossier / "m1")
    m2.exporter(r.donnees, r.m2, dossier / "m2")
    m3.exporter(r.donnees, r.m2.charge, r.m3, dossier / "m3")
    m4.exporter(r.m4, dossier / "m4")


def _format(valeur):
    if isinstance(valeur, float):
        return f"{valeur:,.0f}" if abs(valeur) >= 1000 else f"{valeur:,.2f}"
    return str(valeur)


def tableau(indicateurs_par_scenario):
    """Tableau comparatif : une colonne par scénario."""
    return pd.DataFrame({nom: {cle: _format(v) for cle, v in ind.items()}
                         for nom, ind in indicateurs_par_scenario.items()})


def main():
    analyseur = argparse.ArgumentParser(description=__doc__,
                                        formatter_class=argparse.RawDescriptionHelpFormatter)
    choix = analyseur.add_mutually_exclusive_group()
    choix.add_argument("--scenario", default="reference", help="nom d'un scénario")
    choix.add_argument("--tous", action="store_true", help="calcule et compare tous les scénarios")
    choix.add_argument("--liste", action="store_true", help="affiche les scénarios disponibles")
    analyseur.add_argument("--donnees", default="data")
    analyseur.add_argument("--sortie", default="resultats")
    args = analyseur.parse_args()
    try:
        d = charger(args.donnees)
        scenarios = charger_scenarios(Path(args.donnees) / "scenarios.json")
    except ErreurDonnees as erreur:
        sys.exit(f"Erreur : {erreur}")
    if args.liste:
        for nom, scenario in scenarios.items():
            print(f"{nom:18} {scenario.get('description', '')}")
        return
    if not args.tous and args.scenario not in scenarios:
        sys.exit(f"Scénario inconnu : {args.scenario}. Disponibles : {', '.join(scenarios)}")

    choisis = scenarios if args.tous else {args.scenario: scenarios[args.scenario]}
    resolus, echecs = {}, []
    for nom, r in executer_plusieurs(d, choisis).items():
        if isinstance(r, Exception):
            echecs.append(f"{nom} : {r}")
            continue
        exporter(r, Path(args.sortie) / nom)
        resolus[nom] = r.indicateurs

    if resolus:
        noms = list(resolus)
        for debut in range(0, len(noms), 3):  # trois scénarios par bloc : le tableau tient à l'écran
            print(tableau({n: resolus[n] for n in noms[debut:debut + 3]}).to_string(), end="\n\n")
        if args.tous:
            pd.DataFrame(resolus).to_csv(Path(args.sortie) / "comparaison.csv", index_label="indicateur")
        print(f"Résultats écrits dans {args.sortie}/")
    if echecs:
        sys.exit("\n".join(["Scénarios sans solution :", *echecs]))


if __name__ == "__main__":
    main()
