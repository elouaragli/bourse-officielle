# Bourse officielle

Entrepôt de données de la Bourse de Casablanca, alimenté automatiquement chaque soir de bourse.
La tâche planifiée Claude « Analyste Bourse Casablanca » (jours de semaine, 18h40 heure du Maroc) lit ces fichiers pour mettre à jour la feuille d'analyse.

## Qui écrit quoi

| Source | Quand | Dossier |
|---|---|---|
| Script `collecte-bourse.php` sur l'hébergement miningcenter.ma (lecture de casablanca-bourse.com) | chaque soir de bourse, vers 17h | `data/officiel/` |
| GitHub Actions, `wafabourse.py` (workflow « Collecte Wafabourse ») | jours de semaine, vers 18h20 | `data/wafabourse/` |
| Archivage des PDF (avis de la Bourse, communiqués et états financiers AMMC) | à la demande | Releases + `data/pdf/` |

## Contenu de `data/`

- `officiel/statut.json` : état de la dernière collecte (`ok`, `date_seance`, nombre de lignes).
- `officiel/cours_officiels.csv` : cours de clôture officiels de la dernière séance (83 actions, avec nombre de titres, capitalisation, meilleurs prix achat/vente).
- `officiel/historique/cours_AAAA-MM-JJ.csv` : une copie par séance (depuis le 18/12/2026).
- `officiel/historique_valeurs/TICKER.csv` et `TICKER_ajuste.csv` : historique des cours par société, brut et ajusté des divisions de nominal et attributions gratuites.
- `officiel/carnet/` : carnet d'ordres à 5 niveaux après la clôture (source Wafabourse, différé 15 min).
- `officiel/indices/MASI_historique.csv` : MASI depuis décembre 2023.
- `officiel/avis/` : avis « Détachement du dividende » (index CSV et PDF).
- `wafabourse/` : cours Wafabourse différés (`cours.csv`, `statut.json`) et fiches par société (`valeurs/TICKER.json`, collecte du 19/12/2026).
- `pdf/index_avis.csv`, `index_cp.csv`, `index_ef.csv` : liste des PDF archivés dans les Releases.

## Releases (archives PDF)

- `bvc-avis-AAAA` : avis de la Bourse de Casablanca.
- `ammc-cp-AAAA` : communiqués de presse des émetteurs (AMMC).
- `ammc-ef-AAAA` : états financiers des émetteurs (AMMC).

## Ancien collecteur

`collecte.py` et le workflow « Collecte cours officiels » ne servent plus : casablanca-bourse.com refuse les requêtes venant de GitHub depuis le 15/12/2026. Le workflow est désactivé (réactivable depuis l'onglet Actions). Les cours officiels arrivent désormais par l'hébergement, dans `data/officiel/`.
