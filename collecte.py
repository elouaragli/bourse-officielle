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


def bundle_avec_intermediaires():
    """Le site officiel n'envoie pas son certificat intermediaire.
    On lit dans son certificat l'adresse officielle de l'autorite emettrice (AIA),
    on telecharge le ou les intermediaires, puis on les ajoute aux autorites de
    confiance habituelles (certifi). La verification HTTPS de la requete reste
    complete : seules les racines de certifi sont considerees comme sures."""
    import ssl
    import certifi
    from cryptography import x509
    from cryptography.hazmat.primitives.serialization import Encoding, pkcs7
    from cryptography.x509.oid import AuthorityInformationAccessOID, ExtensionOID

    def url_emetteur(cert):
        try:
            aia = cert.extensions.get_extension_for_oid(
                ExtensionOID.AUTHORITY_INFORMATION_ACCESS).value
        except x509.ExtensionNotFound:
            return None
        for d in aia:
            if d.access_method == AuthorityInformationAccessOID.CA_ISSUERS:
                return d.access_location.value
        return None

    def charger(url):
        r = requests.get(url, timeout=30)
        donnees = r.content
        essais = [
            lambda d: [x509.load_der_x509_certificate(d)],
            lambda d: [x509.load_pem_x509_certificate(d)],
            lambda d: pkcs7.load_der_pkcs7_certificates(d),
            lambda d: pkcs7.load_pem_pkcs7_certificates(d),
        ]
        for essai in essais:
            try:
                certs = essai(donnees)
                if certs:
                    return certs
            except Exception:
                pass
        raise RuntimeError(
            f"certificat illisible depuis {url} (HTTP {r.status_code}, "
            f"type {r.headers.get('content-type')}, debut {donnees[:40]!r})")

    # Certificat public du site (simple lecture, sert seulement a trouver l'AIA)
    feuille = x509.load_pem_x509_certificate(
        ssl.get_server_certificate(("www.casablanca-bourse.com", 443)).encode())

    intermediaires = []
    cert = feuille
    for _ in range(3):
        url = url_emetteur(cert)
        if not url:
            break
        trouves = [c for c in charger(url) if c.issuer != c.subject]  # jamais de racine
        if not trouves:
            break
        for c in trouves:
            intermediaires.append(c.public_bytes(Encoding.PEM).decode("ascii"))
        cert = trouves[-1]

    if not intermediaires:
        raise RuntimeError("aucun certificat intermediaire trouve")
    chemin = os.path.join(DATA, "..", "ca_bundle.pem")
    with open(certifi.where(), encoding="ascii") as f:
        racines = f.read()
    with open(chemin, "w", encoding="ascii") as f:
        f.write(racines + "\n" + "\n".join(intermediaires))
    return chemin


def recuperer():
    derniere_erreur = None
    verifier = True
    for essai in range(3):
        try:
            r = requests.get(URL, params=PARAMS, headers=HEADERS, timeout=30, verify=verifier)
            if r.status_code == 200:
                return r.json()["data"]["values"]
            derniere_erreur = f"HTTP {r.status_code}"
        except requests.exceptions.SSLError as e:
            derniere_erreur = str(e)
            if verifier is True:
                try:
                    verifier = bundle_avec_intermediaires()
                    continue
                except Exception as e2:
                    derniere_erreur = f"{e} / AIA : {e2}"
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
