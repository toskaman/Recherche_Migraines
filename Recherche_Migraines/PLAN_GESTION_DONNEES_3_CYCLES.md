# Plan de gestion des données — étude sur 3 cycles (v0.1)

**Date :** 19 décembre 2026 · **Statut :** document de travail interne, à adapter avec le promoteur, le data manager, le statisticien, le DPO et le RSSI, puis à intégrer au protocole v1.0. **Aucune donnée réelle n'est collectée ni traitée. Aucun outil n'est développé.** En cas de divergence, la note de concept et le protocole validé prévalent.

## 1. Vue d'ensemble et flux des données

| Étape | Source / support | Données | Stockage |
| --- | --- | --- | --- |
| Pré-criblage | Formulaire en ligne (après autorisations) | Critères d'éligibilité, source de recrutement, acceptation d'être recontactée | Base de pré-criblage séparée, accès coordination, pas de données de santé avant le cadre autorisé |
| Inclusion T0 | eCRF | Information/non-opposition, sociodémographie minimale, migraine et parcours, contraception/cycles, auto-déclaration Q1–Q5 | Base pseudonymisée + table de contact séparée |
| Suivi quotidien | Agenda en ligne | Saignement, J1, migraine/céphalée, intensité, aura, retentissement, traitements, recours, incident | Base pseudonymisée ; une entrée par jour |
| Fin de cycle ×3 | eCRF | Confirmation J1, recours, traitement, arrêt travail/école, difficulté technique | Base pseudonymisée |
| Fin d'étude | eCRF | Rappel rétrospectif, acceptabilité, utilité, intention, commentaires | Base pseudonymisée ; commentaires contrôlés |
| Technique | Journaux applicatifs | Connexions, disponibilité, relances, incidents, durée de complétion | Journaux séparés, accès restreint |
| Analyse | Export pseudonymisé | Variables et `study_id` uniquement | Espace d'analyse verrouillé après gel |

**Principe de séparation :** la table de contact (nom, courriel, téléphone facultatif, préférences) est physiquement et logiquement séparée de la base de recherche. Le code `study_id` est non signifiant. Seule la coordination habilitée accède à la table de contact ; l'équipe d'analyse et le statisticien ne reçoivent que des données pseudonymisées.

## 2. Rôles et responsabilités

| Rôle | Responsabilité données |
| --- | --- |
| Promoteur | Responsable de traitement ; valide le plan, les contrats, la conservation et les demandes de réutilisation |
| Investigateur coordonnateur | Définit les variables et les règles de classement ; valide le rapport de qualité |
| Coordination | Inclut, relance, gère les retraits et les coordonnées ; ne réalise pas les analyses |
| Data manager | Développe/paramètre l'eCRF, contrôle la qualité, gère les requêtes, produit les exports pseudonymisés et le journal des modifications |
| Statisticien | Rédige et gèle le SAP, produit l'analyse en aveugle de Q1–Q5, archive les scripts |
| DPO / RSSI | Valident l'AIPD, la base légale, les accès, la sécurité, la conservation et les incidents |
| Hébergeur / prestataire | Sous-traitant art. 28 RGPD ; ne traite que sur instruction documentée |
| Comité scientifique | Valide protocole, SAP, amendements, publication |

## 3. Standards, dictionnaire et formats

- Dictionnaire des variables : nom court, libellé, type, modalités/unités, champ obligatoire ou facultatif, source, règles de validation, moment de recueil. La base de départ est l'annexe A de la note concept et le §2.3 du cahier des charges agenda/eCRF.
- Formats : dates ISO `AAAA-MM-JJ`, heures avec fuseau Europe/Paris, intensité entière 0–10, modalités codées de façon stable ; valeurs manquantes codées explicitement (jamais de chaîne vide ambiguë).
- Versionnage : chaque version du formulaire, du dictionnaire, du programme de classification et du SAP porte un numéro et une date ; le journal des modifications est conservé.
- Exports d'analyse : CSV UTF-8 avec dictionnaire et empreinte SHA-256, ou format défini avec le statisticien ; un seul `study_id` comme identifiant ; aucun nom, courriel, téléphone ni date de naissance complète.
- Scripts : versionnés (dépôt interne ou archive), commentés, exécutables sur les données pseudonymisées ; environnement et versions des librairies consignés.

## 4. Contrôle qualité et gestion des modifications

- Contrôles à la saisie : champs obligatoires conditionnels, bornes (0–10, dates non futures, un seul J1 par cycle), cohérence saignement/J1, complétude de la fenêtre.
- Requêtes de données : le data manager signale les incohérences à la coordination ; toute correction est tracée (valeur avant/après, auteur, date, motif). Aucune correction silencieuse.
- Verrouillage de l'auto-déclaration : validation et empreinte de verrouillage enregistrées ; toute tentative de modification refusée.
- Classification ICHD-3 : programme en aveugle de Q1–Q5, double lecture indépendante sur un échantillon défini dans le SAP, journal des décisions, troisième lecteur pour les désaccords.
- Suivi mensuel : recrutement, rétention, complétude, incidents ; revue à 2 et 3 mois ; rapport de qualité avant gel.
- Gel des données : décision datée du comité scientifique après revue de qualité ; toute analyse postérieure est identifiée comme post-gel ; les scripts sont figés et archivés.

## 5. Sécurité et accès

- Hébergement HDS ou SI de recherche dédié, stockage exclusivement dans l'UE/EEE ; contrat art. 28 RGPD avec l'hébergeur et le prestataire ; engagements de sécurité, notification d'incident, restitution/suppression en fin de contrat.
- Authentification renforcée (MFA) pour les professionnels ; profils d'accès par rôle (coordination, data manager, DPO/RSSI, analyste) ; revue périodique des habilitations.
- Chiffrement en transit et au repos ; aucune donnée de santé dans les notifications, courriels non chiffrés ou URL ; pas d'analytics tiers ni IA externe.
- Sauvegardes régulières chiffrées et test de restauration documenté ; séparation des environnements de développement, de recette et de production ; **aucune donnée réelle en développement ou recette**.
- Journal d'audit : accès, créations, modifications, exports, incidents ; conservation des journaux selon politique DPO/RSSI.
- Procédure de violation de données : détection, qualification, notification DPO/promoteur, mesures correctives, registre.

## 6. Conservation, archivage et suppression

- Base active : jusqu'à deux ans après la dernière publication des résultats ou la signature du rapport final en l'absence de publication, conformément à MR-003 2026 et à la décision du DPO (durée exacte à valider par le DPO).
- Table de contact : supprimée selon la durée validée par le DPO (au plus tard à la fin de la période de suivi ou de relance).
- Archivage réglementaire après la base active ; purge ou anonymisation documentée ; preuve de suppression conservée.
- Toute prolongation ou modification de durée fait l'objet d'une décision tracée et d'une mise à jour de l'information RGPD.

## 7. Partage, réutilisation et publication

- Aucun accès ouvert direct aux données individuelles. Données pseudonymisées partagées uniquement sur demande encadrée, après avis du comité scientifique et du DPO, avec accord de partage, finalité déterminée, mesures de sécurité et conformité RGPD/CPP/CNIL.
- Aucun transfert à des industriels, assureurs ou tiers commerciaux sans base légale et information des participantes.
- Code et scripts partagés avec le rapport ou sur demande encadrée, sans données identifiantes.
- Publications : rapport complet y compris résultats négatifs, écarts au protocole, limites ; restitution d'un résumé en français aux participantes et associations ; authorship selon règles du comité scientifique.
- Conservation des versions : protocole, SAP, dictionnaire, programmes, rapports de qualité et journal des décisions archivés ensemble.

## 8. Livrables de gestion des données

1. Dictionnaire des variables (v1.0) et formulaire eCRF/agenda gelés avant inclusion.
2. Plan d'analyse statistique (SAP) daté et gelé avant le gel des données.
3. Journal des modifications et journal d'audit.
4. Rapport de qualité et décision de gel des données.
5. Export pseudonymisé avec empreinte et dictionnaire.
6. Attestation de suppression/purge de la table de contact et politique de conservation validée par le DPO.
7. Archive des scripts, versions et documentation de réanalyse.

**Références :** `NOTE_CONCEPT_ETUDE_FAISABILITE_3_CYCLES.md` (§7.3, §8.4–8.5, annexes A–B) ; `CAHIER_DES_CHARGES_AGENDA_ET_SAP_v0.1.md` ; `TRAME_AIPD_v0.1.md` ; CNIL MR-003 2026 et annexe sécurité ; RGPD.
