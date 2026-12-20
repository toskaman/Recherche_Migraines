# Manuel opérationnel de classification ICHD-3 sur 3 cycles — v0.1

**Date :** 19 décembre 2026 · **Statut :** document de travail interne, à valider par le comité scientifique, le statisticien et le neurologue référent, puis à figer dans le protocole v1.0 et le SAP. **Aucune étude lancée, aucune donnée réelle traitée.** Ce manuel met en œuvre l'annexe B de `NOTE_CONCEPT_ETUDE_FAISABILITE_3_CYCLES.md` (qui fait foi) et les critères ICHD-3 (appendice A1.1.1, A1.1.2, A1.2.0.1, A1.2.0.2 ; A1.1.3/A1.2.0.3). En cas de divergence, la classification ICHD-3 officielle et le protocole validé prévalent.

## 1. Définitions opérationnelles

- **J1** : premier jour des règles ou du saignement de privation sous contraception hormonale stable, confirmé par la participante (ou proposé par l'algorithme à partir des jours de saignement, puis confirmé par revue manuelle en cas de doute). Le spotting isolé n'est pas J1 par défaut.
- **Fenêtre périmenstruelle** : **J−2, J−1, J1, J2, J3** (5 jours ; il n'y a pas de J0).
- **Cycle évaluable (classification binaire)** : J1 identifié et les **5 jours de la fenêtre documentés** (règle principale). Règle de sensibilité : 4 jours sur 5 documentés.
- **Cycle positif** : au moins **1 jour de migraine** dans la fenêtre. Un jour de migraine hors fenêtre est enregistré de la même façon.
- **Distinction pure / liée aux règles** : nécessite que **≥ 80 % des jours du cycle hors fenêtre** soient documentés ; sinon la forme est « menstruelle de sous-type indéterminé ».
- **Fenêtre documentée** : jour validé dans les **72 h** suivant la date concernée. Une saisie initiale plus tardive est conservée mais marquée `tardive` et analysée séparément. Un jour manquant n'est jamais imputé « sans migraine » dans l'analyse principale.

## 2. Algorithme de classement (à l'aveugle de l'auto-déclaration Q1–Q5)

1. Identifier les cycles et confirmer chaque J1 par revue manuelle en cas d'ambiguïté (spotting, saignement prolongé, changement de contraception).
2. Marquer la fenêtre J−2 à J+3 pour chaque cycle ; vérifier la documentation quotidienne.
3. Compter les **cycles évaluables positifs** (≥ 1 jour de migraine dans la fenêtre) et vérifier la documentation hors fenêtre.
4. Appliquer la règle des 3 cycles :
   - **≥ 2 cycles sur 3 positifs** + aucun jour de migraine hors fenêtre + ≥ 80 % des jours hors fenêtre documentés → **migraine menstruelle pure (PMM)** ;
   - **≥ 2 cycles sur 3 positifs** + au moins un jour de migraine hors fenêtre → **migraine menstruelle liée aux règles (MRM)** ;
   - **≥ 2 cycles sur 3 positifs** mais données hors fenêtre insuffisantes → **migraine menstruelle de sous-type indéterminé** ;
   - **moins de 2 cycles sur 3 positifs** → **migraine non menstruelle**.
5. Si seulement **2 cycles évaluables** :
   - 2/2 positifs → classable « menstruelle » (PMM, MRM ou sous-type indéterminé selon documentation hors fenêtre) ;
   - 2/2 négatifs → migraine non menstruelle ;
   - 1 positif / 1 négatif → **non classable** ;
   - moins de 2 cycles évaluables → **non classable**.
6. **Avec aura** : appliquer les mêmes règles avec les critères A1.2.0.1/A1.2.0.2 (avec aura) ou A1.1.1/A1.1.2 (sans aura). Une participante peut présenter plusieurs formes ; l'analyse principale combine « migraine menstruelle » (PMM ou MRM, avec ou sans aura) vs « migraine non menstruelle » ; les sous-types sont rapportés séparément.
7. **Concordance primaire** : Q1 `oui` vs `non` (les `ne sait pas` sont décrits et testés en sensibilité) contre la classification binaire par agenda. Les non classables sont exclus de l'analyse principale, comptés dans le flux et décrits.

## 3. Table de décision synthétique

| Cycles évaluables | Cycles positifs | Hors fenêtre | Classe retenue |
| --- | ---: | --- | --- |
| 3 | ≥ 2 | ≥ 80 % documenté, aucun jour de migraine | PMM |
| 3 | ≥ 2 | Au moins un jour de migraine hors fenêtre | MRM |
| 3 | ≥ 2 | < 80 % documenté | Menstruelle, sous-type indéterminé |
| 3 | < 2 | Sans objet | Non menstruelle |
| 2 | 2 | ≥ 80 % documenté, aucun jour de migraine | PMM (si 2/2 positifs) |
| 2 | 2 | Au moins un jour de migraine hors fenêtre | MRM (si 2/2 positifs) |
| 2 | 2 | < 80 % documenté | Menstruelle, sous-type indéterminé |
| 2 | 0 | Sans objet | Non menstruelle |
| 2 | 1 | Sans objet | Non classable |
| < 2 | Sans objet | Sans objet | Non classable |

Les fractions ci-dessus supposent la règle principale (5 jours de fenêtre documentés). En analyse de sensibilité, refaire le classement avec 4 jours sur 5 documentés et avec les jours manquants classés « sans migraine ».

## 4. Cas limites et règles de revue

| Situation | Règle opérationnelle |
| --- | --- |
| Spotting isolé | Pas J1 par défaut ; revue manuelle si doute ou saignement prolongé |
| Saignement de privation sous contraception stable | Considéré comme menstruation au sens ICHD-3 ; documenté séparément |
| Changement de contraception ou cycle irrégulier | Critère de non-inclusion en principe ; si survient en cours d'étude, documenter et analyser en sensibilité selon protocole |
| Grossesse ou allaitement | Arrêt du suivi ; données antérieures conservées selon protocole et information validée |
| Cycle long ou court | Signalement automatique ; revue de cohérence ; ne pas modifier les données sans trace |
| Aura et migraine sans aura coexistent | Classer chaque crise selon ses critères ; rapporter les formes séparément |
| Migraine chronique ou risque d'abus médicamenteux | Non exclue d'emblée si décision du comité scientifique ; analyse de sensibilité dédiée |
| Journée manquante | Non imputée « sans migraine » en analyse principale ; scénarios de sensibilité |
| Retrait ou arrêt | Données déjà recueillies traitées selon information validée ; pas de nouvelle saisie |

## 5. Contrôles qualité et gouvernance

- Classification produite par programme versionné, sans utiliser Q1–Q5, puis **double lecture indépendante** d'un échantillon aléatoire (par exemple 20 % des cycles ou 30 participantes, taille à fixer dans le SAP) par deux lecteurs en aveugle ; les désaccords sont résolus par un troisième lecteur.
- Journal des décisions de classification (date, lecteur, règle appliquée, justification) ; aucune correction manuelle silencieuse.
- Contrôles automatiques : un seul J1 par cycle, fenêtre de 5 jours, dates cohérentes, cycles de 21–35 jours en principe, absence de date future, cohérence saignement/J1.
- Revue de cohérence avant gel des données : cycles anormaux, données manquantes, doublons, cas limites ; décisions consignées.
- **Aucune classification n'est renvoyée à la participante.** Ce manuel sert uniquement l'analyse de recherche ; il ne constitue pas un outil de diagnostic individuel.

## 6. Points à figer dans le protocole/SAP

1. Taille et méthode d'échantillonnage de la double lecture, définition exacte du désaccord.
2. Règle précise de confirmation du J1 et de traitement du spotting et des saignements prolongés.
3. Traitement des cycles sous contraception hormonale et des changements de contraception.
4. Définition de « migraine » dans l'agenda quotidien et articulation avec « céphalée non migraineuse ».
5. Scénarios de sensibilité à rapporter (4 jours sur 5, jours manquants, `ne sait pas`).
6. Version du manuel et du programme de classification archivée avec le SAP.
