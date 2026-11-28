"""Fichiers téléchargeables : classeur Excel et archive de CSV."""
import io
import tempfile
import zipfile
from pathlib import Path

import pandas as pd

from interface.carte import etat
from interface.outils import INDICATEURS, decrire
from optimisation.commun import cout_kwh
from optimisation.pipeline import exporter


def _texte_sur(valeur):
    """Empêche un tableur d'interpréter un texte comme une formule."""
    return "'" + valeur if isinstance(valeur, str) and valeur.startswith(("=", "+", "-", "@")) else valeur


def _classeur(feuilles):
    tampon = io.BytesIO()
    with pd.ExcelWriter(tampon, engine="openpyxl") as ecrivain:
        for nom, table in feuilles.items():
            table = table.map(_texte_sur)
            table.columns = [_texte_sur(c) for c in table.columns]
            table.to_excel(ecrivain, sheet_name=nom, index=False)
            feuille = ecrivain.sheets[nom]
            for colonne in feuille.columns:
                largeur = max(len(str(cellule.value or "")) for cellule in colonne)
                feuille.column_dimensions[colonne[0].column_letter].width = min(largeur + 2, 60)
    return tampon.getvalue()


def feuilles(r, scenario):
    """Les tableaux du résultat, avec de vrais nombres pour pouvoir recalculer."""
    d = r.donnees
    heures = [(j, t) for j in r.sites_en_service for t in d.heures]
    return {
        "Indicateurs": pd.DataFrame(
            [(libelle, r.indicateurs[cle]) for cle, (libelle, _) in INDICATEURS.items()],
            columns=["Indicateur", "Valeur"]),
        "Reglages": pd.DataFrame({"Réglage modifié": decrire(scenario) or ["aucun"]}),
        "Sites": pd.DataFrame(
            [(j, etat(r, j), d.cout_ouverture[j],
              sum(q for (_, s, _), q in r.m2.flux.items() if s == j)) for j in d.sites],
            columns=["site", "etat", "cout_ouverture_EUR", "requetes_traitees"]),
        "Flux": pd.DataFrame(
            [(i, j, t, round(q)) for (i, j, t), q in r.m2.flux.items()],
            columns=["region", "site", "heure", "requetes"]),
        "Non_servi": pd.DataFrame(
            [(i, t, round(q)) for (i, t), q in r.m2.non_servi.items()],
            columns=["region", "heure", "requetes_non_servies"]),
        "Entrainements": pd.DataFrame(
            [(k, t, j) for k, creneaux in r.m3.planning.items() for t, j in creneaux],
            columns=["entrainement", "heure", "site"]),
        "Electricite": pd.DataFrame(
            [(j, t, r.m2.charge[j, t], r.m3.charge[j, t], r.m4.reseau[j, t],
              r.m4.entree[j, t], r.m4.sortie[j, t], r.m4.stock[j, t], cout_kwh(d, j, t))
             for j, t in heures],
            columns=["site", "heure", "requetes_kW", "entrainements_kW", "reseau_kW",
                     "charge_batterie_kW", "decharge_batterie_kW", "stock_kWh",
                     "cout_EUR_par_kWh"]),
    }


def classeur_resultats(r, scenario):
    return _classeur(feuilles(r, scenario))


def archive_csv(r):
    """Les mêmes fichiers que la ligne de commande, dans une archive."""
    tampon = io.BytesIO()
    with tempfile.TemporaryDirectory() as dossier:
        exporter(r, dossier)
        with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as archive:
            for fichier in sorted(Path(dossier).rglob("*.csv")):
                archive.write(fichier, fichier.relative_to(dossier).as_posix())
    return tampon.getvalue()


def classeur_comparaison(indicateurs_par_nom):
    lignes = {"Indicateur": [libelle for libelle, _ in INDICATEURS.values()]}
    lignes.update({nom: [ind[cle] for cle in INDICATEURS] for nom, ind in indicateurs_par_nom.items()})
    return _classeur({"Comparaison": pd.DataFrame(lignes)})
