"""Un scénario est une liste de changements appliqués aux données avant le calcul.

Exemple : {"parametres": {"L_max_ms": 25}, "sites_en_panne": ["STO"], "facteur_demande": 1.2}
"""
import json
import math
from dataclasses import replace
from pathlib import Path

from .chargement_donnees import ErreurDonnees, convertir_parametre
from .m4_alimentation import ajuster_batteries

CHAMPS = {
    "description",          # texte
    "parametres",           # {nom dans parametres.csv: valeur}
    "facteur_demande",      # 1.3 = demande augmentée de 30 %
    "sites_interdits",      # M1 ne peut pas les ouvrir
    "sites_en_panne",       # ouverts par M1, puis hors service
    "plafond_E",            # false : lève le seuil de requêtes non servies
    "taille_batteries",     # 0 = aucune batterie, 3 = trois fois plus grandes
    "rendement_batteries",  # entre 0 et 1
}


def charger_scenarios(chemin):
    chemin = Path(chemin)
    if not chemin.is_file():
        raise ErreurDonnees(f"Fichier introuvable : {chemin}")
    try:
        scenarios = json.loads(chemin.read_text(encoding="utf-8"))
    except ValueError as erreur:
        raise ErreurDonnees(f"{chemin.name} : lecture impossible ({erreur})") from erreur
    if not isinstance(scenarios, dict) or not scenarios:
        raise ErreurDonnees(f"{chemin.name} : il faut au moins un scénario nommé")
    return scenarios


def _nombre(scenario, champ, defaut):
    valeur = scenario.get(champ, defaut)
    if valeur is defaut:
        return defaut
    if isinstance(valeur, bool) or not isinstance(valeur, (int, float)) or not math.isfinite(valeur) or valeur < 0:
        raise ErreurDonnees(f"{champ} : « {valeur} » doit être un nombre positif ou nul")
    return valeur


def _verifier(d, scenario):
    if not isinstance(scenario, dict):
        raise ErreurDonnees("Un scénario doit être un objet { ... }")
    inconnus = set(scenario) - CHAMPS
    if inconnus:
        raise ErreurDonnees(f"Champs de scénario inconnus : {sorted(inconnus)}")
    for champ in ("sites_interdits", "sites_en_panne"):
        sites = scenario.get(champ, [])
        if not isinstance(sites, list):
            raise ErreurDonnees(f"{champ} : il faut une liste, par exemple [\"STO\"]")
        absents = [j for j in sites if j not in d.sites]
        if absents:
            raise ErreurDonnees(f"{champ} : sites inconnus {absents}")
    if not isinstance(scenario.get("parametres", {}), dict):
        raise ErreurDonnees("parametres : il faut un objet {nom: valeur}")
    if not isinstance(scenario.get("plafond_E", True), bool):
        raise ErreurDonnees("plafond_E : écrire true ou false")


def appliquer(d, scenario):
    """Copie des données modifiée selon le scénario ; l'original reste intact."""
    _verifier(d, scenario)
    changements = dict(convertir_parametre(nom, valeur) for nom, valeur in scenario.get("parametres", {}).items())
    facteur = _nombre(scenario, "facteur_demande", 1)
    d = replace(d, demande={cle: q * facteur for cle, q in d.demande.items()},
                params=replace(d.params, **changements))
    return ajuster_batteries(d, _nombre(scenario, "taille_batteries", 1), _nombre(scenario, "rendement_batteries", None))
