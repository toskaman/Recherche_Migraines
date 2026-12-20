# Trame d'analyse d'impact relative à la protection des données (AIPD) — v0.1

**Date :** 19 décembre 2026 · **Statut :** trame méthodologique interne, à compléter et valider par le DPO et le RSSI du promoteur. **Ce document n'est pas une AIPD signée.** Aucune donnée réelle n'est traitée, aucun traitement n'est mis en œuvre, aucune étude n'est lancée. Il s'appuie sur la note de concept (§5–8), le plan de gestion des données et le cahier des charges agenda/eCRF.

> **Règle :** l'AIPD est pilotée par le DPO. Les niveaux de risque, la nécessité de l'AIPD et les mesures finales sont décidés par le DPO/RSSI ; cette trame fournit une base de travail et une liste de points à compléter.

## 1. Description du traitement

| Rubrique | À compléter / proposition |
| --- | --- |
| Responsable de traitement | [promoteur académique — à désigner] |
| DPO | [nom/fonction, coordonnées — à désigner] |
| Finalité principale | Recherche scientifique : faisabilité et acceptabilité d'un agenda électronique sur 3 cycles ; concordance auto-déclaration/agenda ICHD-3 ; description du parcours de soins |
| Finalités secondaires | Sécurité, traçabilité, gestion des retraits, obligations réglementaires, diffusion de résultats agrégés |
| Base légale | Art. 6(1)(e) et 9(2)(j) RGPD a priori, sous réserve de l'avis du DPO ; MR-003 2026 ; la non-opposition CSP n'est pas un consentement RGPD |
| Personnes concernées | Femmes de 18–50 ans, migraineuses, cycles réguliers, vivant en France ; 200–300 pré-criblées, 100–150 incluses (cible) ; 3 cycles par participante |
| Catégories de données | Éligibilité, sociodémographie minimale, santé (migraine, cycle, contraception, traitements, parcours, retentissement), agenda quotidien, données techniques, coordonnées en table séparée |
| Volume | Environ 80 à 125 jours d'agenda par participante ; base pseudonymisée + table de contact séparée |
| Destinataires | Équipe de recherche habilitée, promoteur, DPO/RSSI, prestataire/hébergeur (art. 28 RGPD), autorités (CPP, CNIL, ANSM le cas échéant) |
| Sous-traitants | Hébergeur HDS/SI de recherche, prestataire de l'agenda, éventuel prestataire de notifications ; contrats et localisation UE/EEE à documenter |
| Transferts hors UE/EEE | Aucun prévu ; à interdire contractuellement |
| Durée de conservation | Base active jusqu'à deux ans après la dernière publication ou le rapport final en l'absence de publication, puis archivage réglementaire ; table de contact supprimée selon décision DPO |
| Droits des personnes | Information, non-opposition recherche, accès, rectification, effacement/limitation dans les limites légales, opposition, portabilité, directives post-mortem |
| Décisions automatisées / profilage | Aucun ; classification ICHD-3 et analyses côté recherche, non renvoyées |

## 2. Nécessité et proportionnalité

- **Minimisation** : ne pas collecter nom, prénom, adresse postale ni date de naissance complète dans la base de recherche ; âge calculé à partir de l'année ou déclaré en années ; région en grande zone ; niveau d'études facultatif ; commentaires libres limités et contrôlés.
- **Finalité déterminée** : chaque variable doit être rattachée à un objectif (éligibilité, faisabilité, concordance, parcours, sécurité) ou être supprimée.
- **Exactitude** : contrôles à la saisie, journal des corrections, revue de cohérence avant analyse.
- **Limitation de la conservation** : durée en base active et purge documentée.
- **Information et droits** : note d'information recherche et information RGPD distinctes ; procédure de non-opposition et de retrait tracée ; point de contact DPO.
- **Sécurité** : pseudonymisation, séparation des tables, chiffrement, MFA, journalisation, sauvegardes testées, accès par profils.
- **Points à documenter** : justification de chaque catégorie sensible (santé, contraception, parcours, retentissement) ; nécessité de conserver les commentaires libres ; base légale exacte ; durée de conservation de la table de contact ; modalités de relance par courriel/SMS ; sous-traitants et localisation.

## 3. Analyse des risques (grille à remplir avec le DPO/RSSI)

| Risque | Source / cause | Probabilité initiale | Gravité initiale | Mesures envisagées | Risque résiduel |
| --- | --- | --- | --- | --- | --- |
| Accès non autorisé aux données de recherche | Compte compromis, droit excessif, mauvaise configuration | [à évaluer] | [à évaluer] | MFA, moindre privilège, revue des accès, chiffrement, journalisation, alerte | [à évaluer] |
| Ré-identification | Recoupement, commentaires libres, petites cellules | [à évaluer] | [à évaluer] | Pseudonymisation, suppression des données identifiantes dans les libres, agrégation des petites catégories, accès restreint | [à évaluer] |
| Fuite de la table de contact | Table non séparée, export erroné, courriel non chiffré | [à évaluer] | [à évaluer] | Table séparée, accès coordination uniquement, aucun export vers l'analyse, suppression planifiée | [à évaluer] |
| Violation de données | Intrusion, erreur humaine, prestataire | [à évaluer] | [à évaluer] | Procédure d'incident, notification DPO, chiffrement, cloisonnement, tests de restauration | [à évaluer] |
| Collecte excessive ou hors finalité | Ajout de variables sans justification, réutilisation commerciale | [à évaluer] | [à évaluer] | Registre des variables, gouvernance comité scientifique, interdiction de transfert commercial | [à évaluer] |
| Défaut d'information ou de droits | Document illisible, procédure de retrait floue | [à évaluer] | [à évaluer] | Information validée, test de lisibilité, procédure tracée, contact DPO | [à évaluer] |
| Indisponibilité ou perte de données | Panne hébergeur, sauvegarde non testée | [à évaluer] | [à évaluer] | Sauvegardes chiffrées, test de restauration, plan de continuité, disponibilité cible ≥ 99 % | [à évaluer] |
| Risque lié aux sous-traitants | Localisation hors UE/EEE, sécurité insuffisante | [à évaluer] | [à évaluer] | Contrat art. 28, audit, clauses UE/EEE, notification d'incident, sort des données | [à évaluer] |
| Stigmatisation ou discrimination | Petits effectifs, données de santé croisées | [à évaluer] | [à évaluer] | Analyses agrégées, pas de résultat individuel, contrôle des publications | [à évaluer] |

**Méthode à fixer :** échelle de probabilité et de gravité (par exemple 1–4), seuil de risque élevé imposant des mesures supplémentaires, validation par le DPO/RSSI.

## 4. Mesures et garanties

- **Organisationnelles** : DPO désigné, registre des activités de traitement, politiques d'accès et de sécurité, organigramme des rôles, formation/sensibilisation, procédure de gestion des incidents, procédure de droits des personnes.
- **Techniques** : hébergement HDS ou SI de recherche dédié UE/EEE, chiffrement au repos et en transit, MFA, cloisonnement, pseudonymisation, séparation contact/recherche, journalisation, sauvegardes testées, suppression sécurisée.
- **Contractuelles** : contrats art. 28 RGPD, engagements de confidentialité, localisation UE/EEE, notification d'incident, audit, restitution/suppression.
- **Lien avec MR-003** : remplir la grille de conformité MR-003 2026 avec le DPO pour choisir entre déclaration de conformité et demande d'autorisation CNIL après avis du CPP ; l'AIPD est requise avant la mise en œuvre.
- **Privacy by design** : aucune interprétation affichée, aucun analytics tiers, aucune IA externe, minimisation des notifications et des champs libres, aucune donnée réelle en développement.

## 5. Consultation, validation et mise à jour

| Étape | Responsable | Date | Statut |
| --- | --- | --- | --- |
| Rédaction de l'AIPD | Data manager / coordination avec DPO | [à compléter] | À faire |
| Avis DPO et RSSI | DPO / RSSI | [à compléter] | À faire |
| Validation du comité scientifique | Comité scientifique | [à compléter] | À faire |
| Dépôt CPP / CNIL | Promoteur / DRCI / DPO | [à compléter] | À faire |
| Revue avant mise en œuvre | DPO | [à compléter] | À faire |
| Mise à jour en cas de changement | DPO / coordination | [à compléter] | À faire |

**Conclusion à compléter par le DPO :** [AIPD requise / non requise — justification] ; [risques résiduels acceptables ou mesures supplémentaires] ; [date et signature].

**Références :** RGPD (art. 5, 6, 9, 24, 25, 28, 32–35) ; CNIL, MR-003 2026 et annexe sécurité ; note de concept §8 ; plan de gestion des données ; cahier des charges agenda/eCRF.
