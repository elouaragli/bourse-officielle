"""
Collecte quotidienne des cours officiels de la Bourse de Casablanca.
Source : casablanca-bourse.com (donnees publiques, cours differes de 15 min).
Resultats :
  data/cours_officiels.csv   -> derniers cours (ecrase chaque jour)
  data/cours_officiels.json  -> meme contenu + date et statut de la collecte
  data/historique/AAAA-MM-JJ.csv -> archive du jour
"""
import csv
import json
import os
import sys
import time
from datetime import datetime, timezone

import requests

URL = "https://www.casablanca-bourse.com/api/proxy/fr/api/bourse/dashboard/ticker"
PARAMS = {"marche": 59, "class[]": 50}
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36",
    "Accept": "application/json",
    "Referer": "https://www.casablanca-bourse.com/fr/live-market/marche-actions-listing",
}

COLONNES = {
    "ticker": "ticker",
    "label": "nom",
    "sous_secteur": "secteur",
    "field_cours_courant": "cours",
    "field_closing_price": "cloture",
    "field_static_reference_price": "reference",
    "field_var_veille": "variation_pct",
    "field_opening_price": "ouverture",
    "field_high_price": "plus_haut",
    "field_low_price": "plus_bas",
    "field_cumul_titres_echanges": "quantite",
    "field_cumul_volume_echange": "volume_mad",
    "field_total_trades": "transactions",
    "field_capitalisation": "capitalisation",
    "field_etat_cot_val": "statut",
}

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def recuperer():
    derniere_erreur = None
    for essai in range(3):
        try:
            r = requests.get(URL, params=PARAMS, headers=HEADERS, timeout=30)
            if r.status_code == 200:
                return r.json()["data"]["values"]
            derniere_erreur = f"HTTP {r.status_code}"
        except Exception as e:  # reseau, JSON, structure modifiee
            derniere_erreur = str(e)
        time.sleep(10 * (essai + 1))
    raise RuntimeError(derniere_erreur)


def nettoyer(valeur):
    if isinstance(valeur, dict):
        return valeur.get("label") or valeur.get("name") or json.dumps(valeur, ensure_ascii=False)
    return valeur


def main():
    os.makedirs(os.path.join(DATA, "historique"), exist_ok=True)
    maintenant = datetime.now(timezone.utc)
    statut = {"collecte_utc": maintenant.isoformat(timespec="seconds"),
              "source": URL, "cours": "differes de 15 minutes"}
    try:
        valeurs = recuperer()
    except Exception as e:
        statut.update(ok=False, erreur=str(e), lignes=0)
        with open(os.path.join(DATA, "statut.json"), "w", encoding="utf-8") as f:
            json.dump(statut, f, ensure_ascii=False, indent=2)
        print("ECHEC :", e)
        sys.exit(0)  # le statut est quand meme enregistre pour Claude

    lignes = [{nom: nettoyer(v.get(cle)) for cle, nom in COLONNES.items()} for v in valeurs]
    lignes.sort(key=lambda l: str(l["ticker"]))

    for chemin in (os.path.join(DATA, "cours_officiels.csv"),
                   os.path.join(DATA, "historique", maintenant.strftime("%Y-%m-%d") + ".csv")):
        with open(chemin, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(COLONNES.values()))
            w.writeheader()
            w.writerows(lignes)

    statut.update(ok=True, lignes=len(lignes))
    with open(os.path.join(DATA, "cours_officiels.json"), "w", encoding="utf-8") as f:
        json.dump({**statut, "valeurs": lignes}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(DATA, "statut.json"), "w", encoding="utf-8") as f:
        json.dump(statut, f, ensure_ascii=False, indent=2)
    print(f"OK : {len(lignes)} valeurs enregistrees")


if __name__ == "__main__":
    main()
