"""
Collecte quotidienne des cours sur wafabourse.com avec un navigateur sans ecran
(Playwright / Chromium), une fois par soir de bourse.
Les cours sont affiches par JavaScript : le navigateur attend leur affichage
puis lit les tableaux de la page "Marche actions".
Resultats :
  data/wafabourse/cours.csv          -> lignes lues (ecrase chaque jour)
  data/wafabourse/statut.json        -> date, ok, erreur, journal
  data/wafabourse/page.html / .png   -> copie de la page, pour verifier la lecture
"""
import csv
import json
import os
import re
from datetime import datetime, timezone

from playwright.sync_api import sync_playwright

PAGES = [
    "https://www.wafabourse.com/fr/market-tracking",
    "https://www.wafabourse.com/fr/market-tracking/palmares",
]
DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "wafabourse")


def nombre(texte):
    t = texte.replace(" ", "").replace("\xa0", "").replace(" ", "").replace("%", "")
    t = t.replace(",", ".")
    return t if re.fullmatch(r"[-+]?\d+(\.\d+)?", t) else None


def lire_tableaux(page):
    tableaux = []
    for table in page.query_selector_all("table"):
        entetes = [th.inner_text().strip() for th in table.query_selector_all("thead th")]
        lignes = []
        for tr in table.query_selector_all("tbody tr"):
            cellules = [td.inner_text().strip() for td in tr.query_selector_all("td")]
            if any(nombre(c) for c in cellules):
                lignes.append(cellules)
        if lignes:
            tableaux.append({"entetes": entetes, "lignes": lignes})
    return tableaux


def main():
    os.makedirs(DOSSIER, exist_ok=True)
    statut = {"collecte_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "source": "wafabourse.com", "cours": "differes de 15 minutes", "journal": []}
    resultats = []
    try:
        with sync_playwright() as p:
            navigateur = p.chromium.launch()
            page = navigateur.new_page(locale="fr-FR")
            for url in PAGES:
                try:
                    reponse = page.goto(url, wait_until="networkidle", timeout=60000)
                    page.wait_for_timeout(5000)  # laisse le temps aux cours de s'afficher
                    tableaux = lire_tableaux(page)
                    statut["journal"].append(
                        f"{url} : HTTP {reponse.status if reponse else '?'}, "
                        f"{len(tableaux)} tableau(x), {sum(len(t['lignes']) for t in tableaux)} ligne(s)")
                    nom = url.rstrip("/").split("/")[-1]
                    with open(os.path.join(DOSSIER, f"{nom}.html"), "w", encoding="utf-8") as f:
                        f.write(page.content())
                    page.screenshot(path=os.path.join(DOSSIER, f"{nom}.png"), full_page=True)
                    for t in tableaux:
                        for l in t["lignes"]:
                            resultats.append({"page": nom, "entetes": " | ".join(t["entetes"]),
                                              "ligne": " | ".join(l)})
                except Exception as e:
                    statut["journal"].append(f"{url} : {str(e)[:200]}")
            navigateur.close()
    except Exception as e:
        statut["journal"].append(f"navigateur : {str(e)[:200]}")

    with open(os.path.join(DOSSIER, "cours.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["page", "entetes", "ligne"])
        w.writeheader()
        w.writerows(resultats)
    statut.update(ok=bool(resultats), lignes=len(resultats))
    with open(os.path.join(DOSSIER, "statut.json"), "w", encoding="utf-8") as f:
        json.dump(statut, f, ensure_ascii=False, indent=2)
    print(json.dumps(statut, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
