"""M2 : quel site répond à quelle requête, heure par heure ? (programmation linéaire)

D'abord au moindre coût ; puis, sans payer plus, pertes partagées équitablement et latence minimale.

Usage : python -m optimisation.m2_routage_requetes [SITES ...] [--sans-seuil]
Exemple : python -m optimisation.m2_routage_requetes PAR STO TUN
"""
import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import gurobipy as gp
import pandas as pd
from gurobipy import GRB

from . import commun
from .chargement_donnees import ErreurDonnees, charger

SITES_PAR_DEFAUT = ["PAR", "STO"]  # le choix de M1 sur les données de référence


@dataclass
class ResultatM2:
    sites: list              # sites ouverts utilisés
    flux: dict               # (i, j, t) -> requêtes, valeurs non nulles
    non_servi: dict          # (i, t) -> requêtes
    charge: dict             # (j, t) -> kW
    valeur_capacite: dict    # (j, t) -> euros gagnés avec 1 kW utilisable de plus (prix dual)
    cout_electricite: float  # euros
    cout_carbone: float      # euros
    emissions: float         # tonnes de CO2
    penalite: float          # euros, requêtes non servies
    taille: tuple            # (variables, contraintes)


def _pertes(d, u):
    return {i: sum(u[i, t].X for t in d.heures) for i in d.regions}


def _repartir_les_pertes(m, d, u, cout):
    """À coût égal, répartit les requêtes perdues le plus également possible (max-min).

    On réduit la plus forte part perdue, on fige les régions qui ne peuvent pas faire mieux
    (faute de site assez proche), puis on recommence avec les autres.
    """
    marge = 1e-6
    total = {i: sum(d.demande[i, t] for t in d.heures) for i in d.regions}
    libres = [i for i in d.regions if total[i] > 0]
    if not libres:
        return
    # Parts exprimées en requêtes : de trop petits coefficients passeraient sous la tolérance du solveur.
    reference = sum(total.values()) / len(libres)
    perdu = {i: u.sum(i, "*") for i in d.regions}
    part_max = m.addVar(name="part_max")
    equite = {i: m.addConstr(perdu[i] <= (total[i] / reference) * part_max, name=f"equite[{i}]")
              for i in libres}
    while libres:
        part_max.UB = GRB.INFINITY
        m.setObjective(part_max, GRB.MINIMIZE)
        commun.resoudre(m, "M2 (répartition des pertes)")
        plafond = part_max.X / reference
        part_max.UB = (plafond + marge) * reference
        figees = []
        for i in libres:
            m.setObjective(perdu[i], GRB.MINIMIZE)
            commun.resoudre(m, "M2 (répartition des pertes)")
            if m.ObjVal >= (plafond - 2 * marge) * total[i]:
                figees.append(i)
        for i in figees or list(libres):
            m.remove(equite[i])
            m.addConstr(perdu[i] <= (plafond + marge) * total[i], name=f"figee[{i}]")
            libres.remove(i)
    m.setObjective(1000 * cout, GRB.MINIMIZE)
    commun.resoudre(m, "M2 (répartition des pertes)")


def _rapprocher(m, d, x, u, pertes):
    """À coût égal, envoie chaque requête le plus près possible (latence moyenne minimale)."""
    # Sans cette borne, la latence « baisserait » en refusant du monde.
    m.addConstrs((u.sum(i, "*") <= pertes[i] + 1 for i in d.regions), name="memes_pertes")
    m.setObjective(commun.latence_totale(d, x), GRB.MINIMIZE)
    commun.resoudre(m, "M2 (latence)")


def resoudre(d, env, ouverts, plafond_E=True, reserve=None, equitable=True):
    """Répartit la demande entre les sites ouverts au moindre coût.

    plafond_E=False lève le seuil E (panne) ; reserve[j, t] : kW laissés aux entraînements (M1).
    """
    commun.verifier_ouverts(d, ouverts, "M2")
    m = commun.nouveau_modele("M2", env)
    u = m.addVars(d.regions, d.heures, name="u")  # requêtes non servies
    y = {j: int(j in ouverts) for j in d.sites}
    if reserve is not None:
        reserve = {(j, t): reserve[j, t] if j in ouverts else 0 for j in d.sites for t in d.heures}
    x, puissance, capacite = commun.contraintes_routage(m, d, y, non_servi=u, reserve=reserve)
    if plafond_E:
        m.addConstrs((u.sum(i, "*") <= d.params.seuil_non_servi * sum(d.demande[i, t] for t in d.heures)
                      for i in d.regions), name="seuil_E")

    energie = gp.quicksum(puissance[j, t] * commun.cout_kwh(d, j, t) for j in d.sites for t in d.heures)
    penalite = d.params.penalite_non_servi * u.sum()  # sans elle, ne pas servir serait gratuit
    cout = energie + penalite
    m.setObjective(cout, GRB.MINIMIZE)
    commun.resoudre(m, "M2")
    valeur_capacite = {(j, t): max(0.0, -capacite[j, t].Pi)
                       for j in d.sites if j in ouverts for t in d.heures}
    pertes = _pertes(d, u)

    # Le coût est bloqué à son optimum (multiplié par 1000 pour rester au-dessus de la tolérance).
    optimum = cout.getValue()
    m.addConstr(1000 * cout <= 1000 * optimum + 1e-6 * abs(optimum) + 1, name="cout_optimal")
    if equitable and sum(pertes.values()) > 0.5:
        _repartir_les_pertes(m, d, u, cout)
        pertes = _pertes(d, u)
    _rapprocher(m, d, x, u, pertes)

    charge = {cle: expr.getValue() for cle, expr in puissance.items()}
    emissions = sum(kw * d.carbone[cle] for cle, kw in charge.items()) / 1e6
    return ResultatM2(
        sites=[j for j in d.sites if j in ouverts],
        flux={cle: v.X for cle, v in x.items() if v.X > 1e-6},
        non_servi={cle: v.X for cle, v in u.items()},
        charge=charge,
        valeur_capacite=valeur_capacite,
        cout_electricite=sum(kw * d.prix[cle] for cle, kw in charge.items()),
        cout_carbone=emissions * d.params.lam,
        emissions=emissions,
        penalite=penalite.getValue(),
        taille=(m.NumVars, m.NumConstrs),
    )


def exporter(d, r, dossier):
    dossier = Path(dossier)
    dossier.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([(i, j, t, round(q)) for (i, j, t), q in r.flux.items()],
                 columns=["region", "site", "heure", "requetes"]).to_csv(dossier / "flux.csv", index=False)
    pd.DataFrame([(j, t, round(r.charge[j, t], 1), round((1 - d.params.rho) * d.capacite[j], 1),
                   round(r.valeur_capacite[j, t], 6)) for j in r.sites for t in d.heures],
                 columns=["site", "heure", "charge_kW", "utilisable_kW", "valeur_kW_en_plus_EUR"]
                 ).to_csv(dossier / "charge.csv", index=False)
    pd.DataFrame([(i, t, round(q)) for (i, t), q in r.non_servi.items()],
                 columns=["region", "heure", "requetes_non_servies"]
                 ).to_csv(dossier / "non_servi.csv", index=False)


def resume(d, r):
    demande = sum(d.demande.values())
    non_servi = sum(r.non_servi.values())
    servi = demande - non_servi
    lignes = [
        f"Sites ouverts       : {', '.join(r.sites)}",
        f"Coût électricité    : {r.cout_electricite:,.0f} EUR",
        f"Coût carbone        : {r.cout_carbone:,.0f} EUR",
        f"Émissions           : {r.emissions:,.1f} t de CO2",
        f"Pénalité non servi  : {r.penalite:,.0f} EUR",
        f"Requêtes non servies: {100 * non_servi / demande:.2f} %",
        "",
        "Site   Part des requêtes   Charge max (kW)   Heures saturées",
    ]
    for j in r.sites:
        total = sum(q for (_, site, _), q in r.flux.items() if site == j)
        limite = (1 - d.params.rho) * d.capacite[j]
        saturees = sum(r.charge[j, t] >= limite - 1e-3 for t in d.heures)
        lignes.append(f"{j:6} {100 * total / servi if servi else 0:16.1f} % "
                      f"{max(r.charge[j, t] for t in d.heures):17,.0f} {saturees:17}")
    return "\n".join(lignes)


def main():
    analyseur = argparse.ArgumentParser(description=__doc__,
                                        formatter_class=argparse.RawDescriptionHelpFormatter)
    analyseur.add_argument("sites", nargs="*", default=SITES_PAR_DEFAUT,
                           help=f"sites ouverts (défaut : {' '.join(SITES_PAR_DEFAUT)})")
    analyseur.add_argument("--sans-seuil", action="store_true",
                           help="lève le seuil de requêtes non servies (panne)")
    analyseur.add_argument("--donnees", default="data")
    analyseur.add_argument("--sortie", default="resultats/m2")
    args = analyseur.parse_args()
    try:
        d = charger(args.donnees)
        with gp.Env(params={"OutputFlag": 0}) as env:
            r = resoudre(d, env, [s.upper() for s in args.sites], not args.sans_seuil)
    except (ErreurDonnees, commun.ErreurOptimisation) as erreur:
        sys.exit(f"Erreur : {erreur}")
    print(resume(d, r))
    exporter(d, r, args.sortie)
    print(f"\nRésultats écrits dans {args.sortie}/")


if __name__ == "__main__":
    main()
