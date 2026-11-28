"""Éléments partagés par les modèles : modèle Gurobi, routage des requêtes, coût d'un kWh."""
import gurobipy as gp
from gurobipy import GRB

LIMITE_TEMPS_S = 60
ECART_RELATIF = 1e-4


class ErreurOptimisation(RuntimeError):
    """Le solveur n'a trouvé aucune solution."""


def cout_kwh(d, j, t):
    """Coût complet d'un kWh : prix + CO₂ valorisé, en euros."""
    return d.prix[j, t] + d.params.lam * d.carbone[j, t] / 1e6


def latence_totale(d, x):
    """Latence de toutes les requêtes servies : sert à départager des solutions de même coût."""
    return gp.quicksum(d.latence[i, j] * 1e-6 * v for (i, j, _), v in x.items())


def verifier_ouverts(d, ouverts, nom):
    if not ouverts or any(j not in d.sites for j in ouverts):
        raise ErreurOptimisation(
            f"{nom} : sites ouverts invalides {list(ouverts)} (choix : {', '.join(d.sites)})")


def nouveau_modele(nom, env):
    m = gp.Model(nom, env=env)
    m.Params.TimeLimit = LIMITE_TEMPS_S
    m.Params.MIPGap = ECART_RELATIF
    return m


def resoudre(m, nom):
    try:
        m.optimize()
    except gp.GurobiError as erreur:  # par exemple un modèle trop grand pour la licence
        raise ErreurOptimisation(f"{nom} : Gurobi a refusé le modèle ({erreur})") from erreur
    if m.SolCount == 0:
        if m.Status in (GRB.INFEASIBLE, GRB.INF_OR_UNBD):
            raise ErreurOptimisation(f"{nom} : modèle infaisable avec ces données")
        raise ErreurOptimisation(f"{nom} : aucune solution (statut Gurobi {m.Status})")


def contraintes_routage(m, d, ouvert, non_servi=None, reserve=None):
    """Variables x[i, j, t] et règles communes à M1 et M2 : latence, demande, capacité.

    ouvert[j] : 0/1 connu (M2) ou variable binaire (M1) ; reserve[j, t] : kW laissés aux
    entraînements. Renvoie x, la puissance de chaque site et les contraintes de capacité.
    """
    x = m.addVars(d.regions, d.sites, d.heures, name="x")
    for (i, j, t), v in x.items():
        if d.latence[i, j] > d.params.l_max:
            v.UB = 0
    puissance = {(j, t): d.pue[j] * d.params.e * x.sum("*", j, t) for j in d.sites for t in d.heures}
    m.addConstrs((x.sum(i, "*", t) + (non_servi[i, t] if non_servi is not None else 0) == d.demande[i, t]
                  for i in d.regions for t in d.heures), name="demande")
    capacite = m.addConstrs(
        (puissance[j, t] + (reserve[j, t] if reserve is not None else 0)
         <= (1 - d.params.rho) * d.capacite[j] * ouvert[j] for j in d.sites for t in d.heures),
        name="capacite")
    return x, puissance, capacite
