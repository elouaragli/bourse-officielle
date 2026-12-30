"""
Collecte web quotidienne (navigateur sans ecran Playwright / Chromium), un soir de bourse.
Elle remplace la lecture web faite par l'analyste du soir, refusee pendant
les executions planifiees depuis le 28/12/2026.

Pages lues :
  - casablancabourse.com : page d'accueil (cours, MASI) et classement des dividendes
  - marocboursier.com : page d'accueil (Fear & Greed) et notes /note/
  - ammc.ma : communiques des emetteurs, actualites, etats financiers

Resultats (dossier data/web/) :
  NOM.txt          -> texte visible de la page (ecrase chaque jour)
  NOM_tableaux.csv -> lignes des tableaux de la page
  ammc_liens.csv   -> liens PDF trouves sur les pages AMMC (texte, url, page)
  statut.json      -> date, ok, journal par page, MASI lu
  historique/AAAA-MM-JJ/ -> copie datee des fichiers .txt et .csv
Et, si le MASI du jour est lu avec certitude, une ligne ajoutee a
data/officiel/indices/MASI_historique.csv (date, valeur, variation_pct ; autres colonnes vides).
"""
import csv
import json
import os
import re
import shutil
from datetime import datetime, timedelta, timezone

from playwright.sync_api import sync_playwright

PAGES = [
    ("casablancabourse_accueil", "https://www.casablancabourse.com/"),
    ("casablancabourse_dividendes",
     "https://www.casablancabourse.com/classement-entreprises-marocaines-par-dividendes-yield-2026/"),
    ("marocboursier_accueil", "https://marocboursier.com/"),
    ("marocboursier_notes", "https://marocboursier.com/note/"),
    ("ammc_communiques", "https://www.ammc.ma/fr/communiques-presse-emetteurs"),
    ("ammc_actualites", "https://www.ammc.ma/fr/actualites"),
    ("ammc_etats_financiers", "https://www.ammc.ma/fr/liste-etats-financiers-emetteurs"),
]
RACINE = os.path.dirname(os.path.abspath(__file__))
DOSSIER = os.path.join(RACINE, "data", "web")
MASI_CSV = os.path.join(RACINE, "data", "officiel", "indices", "MASI_historique.csv")
ESPACES = "\u00a0\u202f\u2009 "


def nombre_fr(texte):
    t = texte
    for e in ESPACES:
        t = t.replace(e, "")
    t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def lire_tableaux(page):
    lignes = []
    for i, table in enumerate(page.query_selector_all("table")):
        for tr in table.query_selector_all("tr"):
            cellules = [c.inner_text().strip().replace("\n", " ")
                        for c in tr.query_selector_all("th, td")]
            if any(cellules):
                lignes.append([i] + cellules)
    return lignes


def chercher_masi(texte):
    """Cherche 'MASI' suivi d'une valeur entre 5 000 et 50 000 et d'une variation en %."""
    motif = re.compile(
        r"MASI(?![\w.-])[^\d]{0,40}?(\d{1,2}[\s\u00a0\u202f.]?\d{3}(?:[.,]\d{1,2})?)"
        r"(?:[^\d%]{0,30}?([-+−]?\s?\d{1,2}[.,]\d{1,2})\s?%)?")
    for m in motif.finditer(texte):
        brut = m.group(1).replace(".", "") if re.search(r"\.\d{3}", m.group(1)) else m.group(1)
        valeur = nombre_fr(brut)
        if valeur and 5000 <= valeur <= 50000:
            var = nombre_fr(m.group(2).replace("−", "-")) if m.group(2) else None
            return valeur, var, m.group(0)[:120]
    return None


def ajouter_masi(date_txt, valeur, variation):
    if not os.path.exists(MASI_CSV):
        return "fichier MASI absent"
    with open(MASI_CSV, encoding="utf-8") as f:
        lignes = list(csv.reader(f))
    if any(l and l[0] == date_txt for l in lignes[1:]):
        return f"MASI du {date_txt} deja present"
    derniere = next((l for l in reversed(lignes[1:]) if l and l[0] < date_txt), None)
    if derniere and derniere[1]:
        ecart = abs(valeur / float(derniere[1]) - 1)
        if ecart > 0.08:
            return f"MASI {valeur} ignore : ecart de {ecart:.1%} avec la derniere valeur connue"
    with open(MASI_CSV, "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerow([date_txt, valeur, "" if variation is None else variation, "", "", ""])
    return f"MASI {valeur} ({variation} %) ajoute pour le {date_txt}"


def main():
    os.makedirs(DOSSIER, exist_ok=True)
    maintenant = datetime.now(timezone.utc)
    jour_maroc = (maintenant + timedelta(hours=1)).strftime("%Y-%m-%d")  # Maroc = UTC+1
    statut = {"collecte_utc": maintenant.isoformat(timespec="seconds"), "jour_maroc": jour_maroc,
              "pages": {}, "masi": None}
    liens_ammc = []
    textes = {}
    try:
        with sync_playwright() as p:
            navigateur = p.chromium.launch()
            contexte = navigateur.new_context(
                locale="fr-FR",
                user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                            "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"))
            page = contexte.new_page()
            for nom, url in PAGES:
                info = {"url": url}
                try:
                    reponse = page.goto(url, wait_until="domcontentloaded", timeout=60000)
                    try:
                        page.wait_for_load_state("networkidle", timeout=20000)
                    except Exception:
                        pass
                    page.wait_for_timeout(4000)
                    texte = page.inner_text("body")
                    tableaux = lire_tableaux(page)
                    textes[nom] = texte
                    with open(os.path.join(DOSSIER, f"{nom}.txt"), "w", encoding="utf-8") as f:
                        f.write(f"Source : {url}\nCollecte (UTC) : {statut['collecte_utc']}\n\n{texte}")
                    with open(os.path.join(DOSSIER, f"{nom}_tableaux.csv"), "w", newline="",
                              encoding="utf-8") as f:
                        csv.writer(f).writerows([["tableau", "cellules..."]] + tableaux)
                    if nom.startswith("ammc"):
                        for a in page.query_selector_all("a[href]"):
                            href = a.get_attribute("href") or ""
                            if ".pdf" in href.lower():
                                if href.startswith("/"):
                                    href = "https://www.ammc.ma" + href
                                liens_ammc.append([nom, a.inner_text().strip().replace("\n", " "), href])
                    info.update(http=reponse.status if reponse else None, caracteres=len(texte),
                                lignes_tableaux=len(tableaux), ok=len(texte) > 500)
                except Exception as e:
                    info.update(ok=False, erreur=str(e)[:300])
                statut["pages"][nom] = info
            navigateur.close()
    except Exception as e:
        statut["erreur_navigateur"] = str(e)[:300]

    with open(os.path.join(DOSSIER, "ammc_liens.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["page", "texte", "url"])
        vus = set()
        for l in liens_ammc:
            if l[2] not in vus:
                vus.add(l[2])
                w.writerow(l)

    # MASI : seulement apres la cloture (15h30 heure du Maroc) et un jour de semaine
    for nom in ("casablancabourse_accueil", "marocboursier_accueil"):
        trouve = chercher_masi(textes.get(nom, ""))
        if trouve:
            valeur, variation, extrait = trouve
            statut["masi"] = {"source": nom, "valeur": valeur, "variation_pct": variation,
                              "extrait": extrait}
            heure_maroc = (maintenant + timedelta(hours=1)).hour
            if maintenant.weekday() < 5 and heure_maroc >= 16:
                statut["masi"]["historique"] = ajouter_masi(jour_maroc, valeur, variation)
            else:
                statut["masi"]["historique"] = "non ajoute (hors soir de bourse)"
            break

    statut["ok"] = any(p.get("ok") for p in statut["pages"].values())
    statut["liens_pdf_ammc"] = len(set(l[2] for l in liens_ammc))
    with open(os.path.join(DOSSIER, "statut.json"), "w", encoding="utf-8") as f:
        json.dump(statut, f, ensure_ascii=False, indent=2)

    archive = os.path.join(DOSSIER, "historique", jour_maroc)
    os.makedirs(archive, exist_ok=True)
    for fichier in os.listdir(DOSSIER):
        if fichier.endswith((".txt", ".csv", ".json")):
            shutil.copy(os.path.join(DOSSIER, fichier), archive)
    print(json.dumps(statut, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
