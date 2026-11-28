"""M3 : quand et où faire les entraînements ? (programmation linéaire en nombres entiers)

M3 utilise la capacité laissée libre par M2, calculé d'abord.

Usage : python -m optimisation.m3_planification_entrainements [SITES ...] [options]
Exemple : python -m optimisation.m3_planification_entrainements PAR STO TUN --coupures 0
"""
import argparse
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from . import commun
from . import m2_routage_requetes as m2
from .chargement_donnees import ErreurDonnees, charger, convertir_parametre

OPTIONS = {"redemarrage": "R_cout_redemarrage_EUR", "coupures": "N_max_coupures"}  # option -> paramètre


@dataclass
class ResultatM3:
    sites: list              # sites ouverts utilisés
    planning: dict           # k -> liste de (heure, site), dans l'ordre
    demarrages: dict         # k -> nombre de démarrages
    abandonnes: list         # entraînements non réalisés
    charge: dict             # (j, t) -> kW, PUE inclus
    cout_electricite: float  # euros
    cout_carbone: float      # euros
    emissions: float         # tonnes de CO2
    cout_redemarrage: float  # euros
    penalite: float          # euros, entraînements abandonnés
    taille: tuple            # (variables, contraintes)


def contraintes_entrainements(m, d):
    """Variables et règles des entraînements, communes à M1 et M3 (hors capacité des sites).

    Renvoie z (le calcul tourne), a (abandon), la puissance par site et heure, et les coûts
    des démarrages et des abandons.
    """
    z = m.addVars(d.jobs, d.sites, d.heures, vtype=GRB.BINARY, name="z")  # k tourne sur j à t
    s = m.addVars(d.jobs, d.sites, d.heures, vtype=GRB.BINARY, name="s")  # k démarre sur j à t
    a = m.addVars(d.jobs, vtype=GRB.BINARY, name="a")                     # k est abandonné
    for k in d.jobs:
        job = d.entrainements[k]
        for j in d.sites:
            for t in d.heures:
                if not job["debut"] <= t <= job["fin"]:
                    z[k, j, t].UB = 0
                avant = z[k, j, t - 1] if t > d.heures[0] else 0
                m.addConstr(s[k, j, t] >= z[k, j, t] - avant, name=f"demarrage[{k},{j},{t}]")
        m.addConstr(job["p"] * z.sum(k, "*", "*") >= job["W"] * (1 - a[k]), name=f"travail[{k}]")
        m.addConstrs((z.sum(k, "*", t) <= 1 for t in d.heures), name=f"un_site[{k}]")
        m.addConstr(s.sum(k, "*", "*") <= d.params.n_max + 1, name=f"coupures[{k}]")  # N_max coupures

    charge = {(j, t): d.pue[j] * gp.quicksum(d.entrainements[k]["p"] * z[k, j, t] for k in d.jobs)
              for j in d.sites for t in d.heures}
    payes = s.sum()
    if not d.params.premier_demarrage_facture:
        # Un calcul réalisé a au moins un démarrage : c'est celui qui est offert.
        m.addConstrs((s.sum(k, "*", "*") >= 1 - a[k] for k in d.jobs), name="premier")
        payes = s.sum() - gp.quicksum(1 - a[k] for k in d.jobs)
    return z, a, charge, d.params.cout_redemarrage * payes, d.params.penalite_abandon * a.sum()


def resoudre(d, env, ouverts, charge_m2):
    """Place les entraînements au moindre coût dans la capacité laissée libre par M2 (kW)."""
    commun.verifier_ouverts(d, ouverts, "M3")
    m = commun.nouveau_modele("M3", env)
    z, a, charge, cout_demarrages, penalite = contraintes_entrainements(m, d)
    for k in d.jobs:
        for j in d.sites:
            if j not in ouverts:
                for t in d.heures:
                    z[k, j, t].UB = 0
    m.addConstrs((charge_m2[j, t] + charge[j, t] <= (1 - d.params.rho) * d.capacite[j]
                  for j in ouverts for t in d.heures), name="capacite")
    energie = gp.quicksum(charge[j, t] * commun.cout_kwh(d, j, t) for j in d.sites for t in d.heures)
    m.setObjective(energie + cout_demarrages + penalite, GRB.MINIMIZE)
    commun.resoudre(m, "M3")

    planning = {k: [(t, j) for t in d.heures for j in d.sites if z[k, j, t].X > 0.5] for k in d.jobs}
    demarrages = {k: len(blocs(creneaux)) for k, creneaux in planning.items()}  # exact même à coût nul
    abandonnes = [k for k in d.jobs if a[k].X > 0.5]
    valeurs = {cle: expr.getValue() for cle, expr in charge.items()}
    emissions = sum(kw * d.carbone[cle] for cle, kw in valeurs.items()) / 1e6
    offerts = 0 if d.params.premier_demarrage_facture else 1
    payes = sum(max(n - offerts, 0) for n in demarrages.values())
    return ResultatM3(
        sites=[j for j in d.sites if j in ouverts],
        planning=planning,
        demarrages=demarrages,
        abandonnes=abandonnes,
        charge=valeurs,
        cout_electricite=sum(kw * d.prix[cle] for cle, kw in valeurs.items()),
        cout_carbone=emissions * d.params.lam,
        emissions=emissions,
        cout_redemarrage=d.params.cout_redemarrage * payes,
        penalite=d.params.penalite_abandon * len(abandonnes),
        taille=(m.NumVars, m.NumConstrs),
    )


def blocs(creneaux):
    """Regroupe des (heure, site) consécutifs en blocs [site, début, fin exclue]."""
    resultat = []
    for t, j in sorted(creneaux):
        if resultat and resultat[-1][0] == j and resultat[-1][2] == t:
            resultat[-1][2] = t + 1
        else:
            resultat.append([j, t, t + 1])
    return resultat


def exporter(d, charge_m2, r, dossier):
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([(k, t, j, d.entrainements[k]["p"]) for k, creneaux in r.planning.items() for t, j in creneaux],
                 columns=["entrainement", "heure", "site", "puissance_serveurs_kW"]
                 ).to_csv(dossier / "planning.csv", index=False)
    pd.DataFrame([(j, t, round(charge_m2[j, t], 1), round(r.charge[j, t], 1),
                   round((1 - d.params.rho) * d.capacite[j], 1)) for j in r.sites for t in d.heures],
                 columns=["site", "heure", "requetes_kW", "entrainements_kW", "utilisable_kW"]
                 ).to_csv(dossier / "charge.csv", index=False)


def resume(d, r):
    lignes = [
        f"Sites ouverts       : {', '.join(r.sites)}",
        f"Coût électricité    : {r.cout_electricite:,.0f} EUR",
        f"Coût carbone        : {r.cout_carbone:,.0f} EUR",
        f"Émissions           : {r.emissions:,.1f} t de CO2",
        f"Coût des démarrages : {r.cout_redemarrage:,.0f} EUR",
        f"Pénalité d'abandon  : {r.penalite:,.0f} EUR",
        "",
        "Calcul   Démarrages   Planning (début-fin, site)",
    ]
    for k in d.jobs:
        detail = ("ABANDONNÉ : pas assez de place dans la fenêtre horaire" if k in r.abandonnes else
                  " ; ".join(f"{debut}h-{fin}h {site}" for site, debut, fin in blocs(r.planning[k])))
        lignes.append(f"{k:8} {r.demarrages[k]:10}   {detail}")
    return "\n".join(lignes)


def main():
    analyseur = argparse.ArgumentParser(description=__doc__,
                                        formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("sites", nargs="*", default=m2.SITES_PAR_DEFAUT,
                           help=f"sites ouverts (défaut : {' '.join(m2.SITES_PAR_DEFAUT)})")
    analyseur.add_argument("--redemarrage", help="coût d'un démarrage, en euros")
    analyseur.add_argument("--coupures", help="nombre maximal de coupures par calcul")
    analyseur.add_argument("--sans-seuil", action="store_true",
                           help="lève le seuil de requêtes non servies de M2 (panne)")
    analyseur.add_argument("--donnees", default="data")
    analyseur.add_argument("--sortie", default="resultats/m3")
    args = analyseur.parse_args()
    sites = [x.upper() for x in args.sites]
    try:
        d = charger(args.donnees)
        changements = dict(convertir_parametre(parametre, getattr(args, option))
                           for option, parametre in OPTIONS.items() if getattr(args, option) is not None)
        d = replace(d, params=replace(d.params, **changements))
        with gp.Env(params={"OutputFlag": 0}) as env:
            requetes = m2.resoudre(d, env, sites, not args.sans_seuil)
            r = resoudre(d, env, sites, requetes.charge)
    except (ErreurDonnees, commun.ErreurOptimisation) as erreur:
        sys.exit(f"Erreur : {erreur}")
    print(resume(d, r))
    exporter(d, requetes.charge, r, args.sortie)
    print(f"\nRésultats écrits dans {args.sortie}/")


if __name__ == "__main__":
    main()
