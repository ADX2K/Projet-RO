"""M4 : électricité du réseau ou de la batterie ? (programmation linéaire mixte)

M4 reçoit la consommation de chaque site (requêtes de M2 + entraînements de M3). Un modèle
indépendant est résolu pour chaque site ouvert.

Usage : python -m optimisation.m4_alimentation [SITES ...] [options]
Exemple : python -m optimisation.m4_alimentation STO TUN --batterie 3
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
from . import m3_planification_entrainements as m3
from .chargement_donnees import ErreurDonnees, charger, convertir_parametre


@dataclass
class ResultatM4:
    sites: list                 # sites ouverts
    consommation: dict          # (j, t) -> kW demandés par le site
    reseau: dict                # (j, t) -> kW achetés au réseau
    entree: dict                # (j, t) -> kW mis dans la batterie
    sortie: dict                # (j, t) -> kW fournis par la batterie
    stock: dict                 # (j, t) -> kWh stockés au début de l'heure t
    stock_final: dict           # j -> kWh stockés à la fin
    cout_electricite: float     # euros
    cout_carbone: float         # euros
    emissions: float            # tonnes de CO2
    cout_sans_batterie: float   # euros, électricité et carbone
    emissions_sans_batterie: float
    taille_par_site: tuple      # (variables, contraintes)


def resoudre(d, env, ouverts, consommation):
    """Achète l'électricité de chaque site au moindre coût, avec l'aide de sa batterie.

    consommation[j, t] : puissance (kW) dont le site j a besoin à l'heure t.
    """
    commun.verifier_ouverts(d, ouverts, "M4")
    sites = [j for j in d.sites if j in ouverts]
    heures, fin = d.heures, d.heures[-1] + 1
    reseau, entree, sortie, stock, stock_final = {}, {}, {}, {}, {}

    for j in sites:
        b = d.batterie[j]
        m = commun.nouveau_modele(f"M4_{j}", env)
        g = m.addVars(heures, name="g")                    # achat au réseau
        c = m.addVars(heures, name="b_plus")               # charge
        dec = m.addVars(heures, name="b_moins")            # décharge
        v = m.addVars(heures, vtype=GRB.BINARY, name="v")  # 1 = la batterie se charge
        niveau = m.addVars(heures + [fin], ub=b["s_max"], name="S")
        niveau[heures[0]].LB = niveau[heures[0]].UB = b["s0"]
        m.addConstrs((g[t] + dec[t] == consommation[j, t] + c[t] for t in heures), name="bilan")
        # Une partie de l'énergie est perdue à la charge comme à la décharge.
        m.addConstrs((niveau[t + 1] == niveau[t] + b["eta"] * c[t] - dec[t] / b["eta"] for t in heures),
                     name="stock")
        m.addConstrs((c[t] <= b["b_max"] * v[t] for t in heures), name="p_charge")
        m.addConstrs((dec[t] <= b["b_max"] * (1 - v[t]) for t in heures), name="p_decharge")
        m.addConstr(niveau[fin] >= b["s0"], name="fin")  # la batterie ne finit pas plus vide
        m.setObjective(gp.quicksum(g[t] * commun.cout_kwh(d, j, t) for t in heures), GRB.MINIMIZE)
        commun.resoudre(m, f"M4 ({j})")
        for t in heures:
            reseau[j, t], entree[j, t], sortie[j, t], stock[j, t] = g[t].X, c[t].X, dec[t].X, niveau[t].X
        stock_final[j] = niveau[fin].X
        taille = (m.NumVars, m.NumConstrs)

    besoin = {(j, t): consommation[j, t] for j in sites for t in heures}
    emissions = sum(kw * d.carbone[cle] for cle, kw in reseau.items()) / 1e6
    return ResultatM4(
        sites=sites,
        consommation=besoin,
        reseau=reseau,
        entree=entree,
        sortie=sortie,
        stock=stock,
        stock_final=stock_final,
        cout_electricite=sum(kw * d.prix[cle] for cle, kw in reseau.items()),
        cout_carbone=emissions * d.params.lam,
        emissions=emissions,
        cout_sans_batterie=sum(kw * commun.cout_kwh(d, *cle) for cle, kw in besoin.items()),
        emissions_sans_batterie=sum(kw * d.carbone[cle] for cle, kw in besoin.items()) / 1e6,
        taille_par_site=taille,
    )


def ajuster_batteries(d, taille=1.0, rendement=None):
    """Copie des données avec des batteries `taille` fois plus grandes (0 = aucune)."""
    if taille < 0:
        raise ErreurDonnees("La taille des batteries ne peut pas être négative")
    if rendement is not None and not 0 < rendement <= 1:
        raise ErreurDonnees("Le rendement doit être supérieur à 0 et au plus égal à 1")
    return replace(d, batterie={
        j: dict(s_max=b["s_max"] * taille, b_max=b["b_max"] * taille, s0=b["s0"] * taille,
                eta=b["eta"] if rendement is None else rendement)
        for j, b in d.batterie.items()})


def exporter(r, dossier):
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([(j, t, round(r.consommation[j, t], 1), round(r.reseau[j, t], 1), round(r.entree[j, t], 1),
                   round(r.sortie[j, t], 1), round(r.stock[j, t], 1)) for j, t in r.reseau],
                 columns=["site", "heure", "consommation_kW", "reseau_kW", "charge_kW",
                          "decharge_kW", "stock_kWh"]).to_csv(dossier / "alimentation.csv", index=False)


def _heures(puissances, j):
    actives = [f"{t}h" for (site, t), kw in puissances.items() if site == j and kw > 1e-3]
    return " ".join(actives) if actives else "jamais"


def resume(r):
    cout = r.cout_electricite + r.cout_carbone
    lignes = [
        f"Sites ouverts            : {', '.join(r.sites)}",
        f"Coût électricité         : {r.cout_electricite:,.0f} EUR",
        f"Coût carbone             : {r.cout_carbone:,.0f} EUR",
        f"Facture totale           : {cout:,.0f} EUR",
        f"Facture sans batterie    : {r.cout_sans_batterie:,.0f} EUR",
        f"Gain grâce aux batteries : {r.cout_sans_batterie - cout:,.0f} EUR",
        f"Émissions                : {r.emissions:,.1f} t de CO2 "
        f"(sans batterie : {r.emissions_sans_batterie:,.1f} t)",
    ]
    for j in r.sites:
        lignes += ["", j, f"  se charge   : {_heures(r.entree, j)}", f"  se décharge : {_heures(r.sortie, j)}"]
    return "\n".join(lignes)


def main():
    analyseur = argparse.ArgumentParser(description=__doc__,
                                        formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("sites", nargs="*", default=m2.SITES_PAR_DEFAUT,
                           help=f"sites ouverts (défaut : {' '.join(m2.SITES_PAR_DEFAUT)})")
    analyseur.add_argument("--batterie", type=float, default=1.0, metavar="FACTEUR",
                           help="taille des batteries : 0 = aucune, 2 = deux fois plus grandes")
    analyseur.add_argument("--rendement", type=float, help="rendement des batteries (0 à 1)")
    analyseur.add_argument("--carbone", help="prix du carbone, en euros par tonne")
    analyseur.add_argument("--sans-seuil", action="store_true",
                           help="lève le seuil de requêtes non servies de M2 (panne)")
    analyseur.add_argument("--donnees", default="data")
    analyseur.add_argument("--sortie", default="resultats/m4")
    args = analyseur.parse_args()
    sites = [x.upper() for x in args.sites]
    try:
        d = ajuster_batteries(charger(args.donnees), args.batterie, args.rendement)
        if args.carbone is not None:
            attribut, valeur = convertir_parametre("lambda_prix_carbone_EUR_par_tonne", args.carbone)
            d = replace(d, params=replace(d.params, **{attribut: valeur}))
        with gp.Env(params={"OutputFlag": 0}) as env:
            requetes = m2.resoudre(d, env, sites, not args.sans_seuil)
            calculs = m3.resoudre(d, env, sites, requetes.charge)
            consommation = {(j, t): requetes.charge[j, t] + calculs.charge[j, t]
                            for j in sites for t in d.heures}
            r = resoudre(d, env, sites, consommation)
    except (ErreurDonnees, commun.ErreurOptimisation) as erreur:
        sys.exit(f"Erreur : {erreur}")
    print(resume(r))
    if calculs.abandonnes:
        print(f"\nAttention : entraînements abandonnés par M3 : {', '.join(calculs.abandonnes)}")
    exporter(r, args.sortie)
    print(f"\nRésultats écrits dans {args.sortie}/")


if __name__ == "__main__":
    main()
