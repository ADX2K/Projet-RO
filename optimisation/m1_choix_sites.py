"""M1 : quels data centers ouvrir ? (programmation linéaire mixte)

M1 prévoit ensemble la répartition des requêtes (M2) et le planning des entraînements (M3), puis
transmet à M2 la place à garder libre pour les entraînements.

Usage : python -m optimisation.m1_choix_sites [options]
Exemple : python -m optimisation.m1_choix_sites --latence 25 --interdire STO
"""
import argparse
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from . import commun
from . import m3_planification_entrainements as m3
from .chargement_donnees import ErreurDonnees, charger, convertir_parametre

OPTIONS = {"budget": "B_budget_MEUR", "latence": "L_max_ms", "carbone": "lambda_prix_carbone_EUR_par_tonne"}


@dataclass
class ResultatM1:
    ouverts: list                 # sites à ouvrir, transmis à M2
    investissement: float         # euros, montant complet
    investissement_amorti: float  # euros, part imputée à la période étudiée
    cout_electricite: float       # euros, prévision (requêtes et entraînements)
    cout_carbone: float           # euros
    emissions: float              # tonnes de CO2
    flux: dict                    # (i, j, t) -> requêtes, valeurs non nulles
    charge: dict                  # (j, t) -> kW des requêtes
    charge_entrainements: dict    # (j, t) -> kW prévus, place réservée dans M2
    abandonnes: list              # entraînements que M1 prévoit de ne pas réaliser
    objectif: float               # euros, valeur minimisée par M1
    taille: tuple                 # (variables, contraintes)


def part_amortie(d):
    """alpha : fraction de l'investissement imputée à la période étudiée."""
    return len(d.heures) / (24 * 365 * d.params.amortissement_annees)


def heures_critiques(d):
    """Heures dont la demande n'est dépassée par aucune autre : si les sites suffisent à ces heures, ils suffisent à toutes."""
    demande = {t: tuple(d.demande[i, t] for i in d.regions) for t in d.heures}
    retenues = []
    for t in sorted(d.heures, key=lambda heure: -sum(demande[heure])):
        if not any(all(a >= b for a, b in zip(demande[u], demande[t])) for u in retenues):
            retenues.append(t)
    return sorted(retenues)


def _contraintes_panne(m, d, y):
    """Option « résister à une panne » : sans n'importe quel site f, les autres servent toute la demande."""
    heures = heures_critiques(d)
    w = m.addVars(d.sites, d.regions, d.sites, heures, name="w")  # requêtes de i vers j si f est en panne
    for (f, i, j, t), v in w.items():
        if j == f or d.latence[i, j] > d.params.l_max:
            v.UB = 0
    m.addConstrs((w.sum(f, i, "*", t) == d.demande[i, t] for f in d.sites for i in d.regions for t in heures),
                 name="panne_demande")
    m.addConstrs((d.pue[j] * d.params.e * w.sum(f, "*", j, t) <= (1 - d.params.rho) * d.capacite[j] * y[j]
                  for f in d.sites for j in d.sites for t in heures), name="panne_capacite")


def resoudre(d, env, interdits=()):
    """Choisit les sites à ouvrir pour servir toute la demande au moindre coût."""
    inconnus = [j for j in interdits if j not in d.sites]
    if inconnus:
        raise commun.ErreurOptimisation(f"M1 : sites inconnus {inconnus} (choix : {', '.join(d.sites)})")

    m = commun.nouveau_modele("M1", env)
    y = m.addVars(d.sites, vtype=GRB.BINARY, name="y")  # 1 = site ouvert
    for j in interdits:
        y[j].UB = 0
    z, a, entrainements, cout_demarrages, penalite = m3.contraintes_entrainements(m, d)
    m.addConstrs((z[k, j, t] <= y[j] for k in d.jobs for j in d.sites for t in d.heures), name="site_ouvert")
    x, puissance, _ = commun.contraintes_routage(m, d, y, reserve=entrainements)
    # Redondante avec la capacité, mais elle accélère la résolution.
    m.addConstrs((x[i, j, t] <= d.demande[i, t] * y[j] for i in d.regions for j in d.sites for t in d.heures),
                 name="lien")
    investissement = gp.quicksum(d.cout_ouverture[j] * y[j] for j in d.sites)
    m.addConstr(investissement <= d.params.budget, name="budget")
    if d.params.resister_a_une_panne:
        _contraintes_panne(m, d, y)

    # Seule une part de l'investissement s'ajoute à l'électricité ; le budget porte sur le montant complet.
    alpha = part_amortie(d)
    energie = gp.quicksum((puissance[j, t] + entrainements[j, t]) * commun.cout_kwh(d, j, t)
                          for j in d.sites for t in d.heures)
    cout = alpha * investissement + energie + cout_demarrages + penalite
    m.setObjective(cout, GRB.MINIMIZE)
    try:
        commun.resoudre(m, "M1")
    except commun.ErreurOptimisation as erreur:
        option = (" L'option « résister à une panne » exige aussi de tout servir sans l'un des sites."
                  if d.params.resister_a_une_panne else "")
        raise commun.ErreurOptimisation(
            f"{erreur}. Aucun choix de sites ne permet de servir toute la demande avec ce "
            f"budget, cette latence et ces sites autorisés.{option}") from erreur

    # Second temps : à coût égal, le plan de latence moyenne minimale (le placement des entraînements
    # change la place réservée, donc la latence que M2 pourra obtenir).
    objectif = m.ObjVal
    m.addConstr(cout <= objectif + 1e-6 * abs(objectif), name="cout_optimal")
    m.setObjective(commun.latence_totale(d, x), GRB.MINIMIZE)
    commun.resoudre(m, "M1 (latence)")

    charge = {cle: expr.getValue() for cle, expr in puissance.items()}
    # Valeurs arrondies à 0 ou 1 : on transmet des kW exacts à M2.
    prevue = {(j, t): d.pue[j] * sum(d.entrainements[k]["p"] * round(z[k, j, t].X) for k in d.jobs)
              for j in d.sites for t in d.heures}
    totale = {cle: charge[cle] + prevue[cle] for cle in charge}
    emissions = sum(kw * d.carbone[cle] for cle, kw in totale.items()) / 1e6
    return ResultatM1(
        ouverts=[j for j in d.sites if y[j].X > 0.5],
        investissement=investissement.getValue(),
        investissement_amorti=alpha * investissement.getValue(),
        cout_electricite=sum(kw * d.prix[cle] for cle, kw in totale.items()),
        cout_carbone=emissions * d.params.lam,
        emissions=emissions,
        flux={cle: v.X for cle, v in x.items() if v.X > 1e-6},
        charge=charge,
        charge_entrainements=prevue,
        abandonnes=[k for k in d.jobs if a[k].X > 0.5],
        objectif=objectif,
        taille=(m.NumVars, m.NumConstrs),
    )


def _parts(d, r):
    """Part des requêtes servies par chaque site."""
    total = sum(d.demande.values())
    return {j: sum(q for (_, s, _), q in r.flux.items() if s == j) / total for j in d.sites}


def exporter(d, r, dossier):
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    parts = _parts(d, r)
    pd.DataFrame([(j, int(j in r.ouverts), d.cout_ouverture[j], round(100 * parts[j], 2)) for j in d.sites],
                 columns=["site", "ouvert", "cout_ouverture_EUR", "part_requetes_pct"]
                 ).to_csv(dossier / "sites.csv", index=False)


def resume(d, r):
    parts = _parts(d, r)
    lignes = [
        f"Sites à ouvrir      : {', '.join(r.ouverts)}",
        f"Investissement      : {r.investissement / 1e6:,.0f} M EUR (budget {d.params.budget / 1e6:,.0f} M EUR)",
        f"Part sur la période : {r.investissement_amorti:,.0f} EUR",
        f"Coût électricité    : {r.cout_electricite:,.0f} EUR",
        f"Coût carbone        : {r.cout_carbone:,.0f} EUR",
        f"Émissions           : {r.emissions:,.1f} t de CO2",
        "",
        "Site   Décision   Ouverture (M EUR)   Part des requêtes",
    ]
    for j in d.sites:
        lignes.append(f"{j:6} {'OUVRIR' if j in r.ouverts else '-':8} {d.cout_ouverture[j] / 1e6:18,.0f} "
                      f"{100 * parts[j]:17.1f} %")
    if r.abandonnes:
        lignes += ["", "Entraînements impossibles à placer : " + ", ".join(r.abandonnes)]
    return "\n".join(lignes)


def main():
    analyseur = argparse.ArgumentParser(description=__doc__,
                                        formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("--budget", help="budget d'ouverture, en millions d'euros")
    analyseur.add_argument("--latence", help="latence maximale, en millisecondes")
    analyseur.add_argument("--carbone", help="prix du carbone, en euros par tonne")
    analyseur.add_argument("--interdire", nargs="+", default=[], metavar="SITE",
                           help="sites qu'on ne peut pas ouvrir")
    analyseur.add_argument("--resister", action="store_true",
                           help="choisit des sites capables de tout servir si l'un tombe en panne")
    analyseur.add_argument("--donnees", default="data")
    analyseur.add_argument("--sortie", default="resultats/m1")
    args = analyseur.parse_args()
    try:
        d = charger(args.donnees)
        changements = dict(convertir_parametre(parametre, getattr(args, option))
                           for option, parametre in OPTIONS.items() if getattr(args, option) is not None)
        if args.resister:
            changements["resister_a_une_panne"] = True
        d = replace(d, params=replace(d.params, **changements))
        with gp.Env(params={"OutputFlag": 0}) as env:
            r = resoudre(d, env, [s.upper() for s in args.interdire])
    except (ErreurDonnees, commun.ErreurOptimisation) as erreur:
        sys.exit(f"Erreur : {erreur}")
    print(resume(d, r))
    exporter(d, r, args.sortie)
    print(f"\nRésultats écrits dans {args.sortie}/")
    print("Suite : python -m optimisation.m2_routage_requetes " + " ".join(r.ouverts))


if __name__ == "__main__":
    main()
