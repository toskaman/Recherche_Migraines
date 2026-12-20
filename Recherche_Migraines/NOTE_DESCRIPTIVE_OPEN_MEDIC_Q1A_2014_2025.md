# Note descriptive Open Medic 2014–2025 (volet Q1-A) — triptans chez les femmes de 20–59 ans

**Date :** 20 décembre 2026 · **Version :** 1.0 · **Statut :** note documentaire interne, non diffusée.
**Objet :** décrire les délivrances remboursées de triptans (ATC4 N02CC) chez les femmes de 20–59 ans en France de 2014 à 2025, à partir des données agrégées ouvertes Open Medic (Assurance Maladie) : bénéficiaires, boîtes, base de remboursement (BSE), montant remboursé (REM), structure par âge et sexe, régions, prescripteurs et comparaison avec N02CA et N02CX.
**Conformité :** aucune demande d'accès, aucun contact, aucun formulaire, aucun courriel, aucun dépôt ; seules des données agrégées sous licence ouverte ont été téléchargées et analysées localement (dossier temporaire). Aucune donnée individuelle ; aucun fichier protégé G modifié ; protocole verrouillé inchangé. Les analyses ont été faites le 20 décembre 2026 avec Python 3.14 (csv, gzip, zipfile) et matplotlib 3.10.8.

## 1. Messages clés

1. **En 2025, les femmes de 20–59 ans sont le premier groupe traité par triptans :** 590 038 bénéficiaires, soit 62,4 % des 946 027 bénéficiaires N02CC, 58,0 % des 4 814 748 boîtes et 52,9 % des 66,27 M€ de BSE (35,08 M€ de BSE et 24,33 M€ de REM pour ce groupe). Elles représentent 80,1 % des bénéficiaires N02CC de 20–59 ans (590 038 / 736 744).
2. **Entre 2014 et 2025, le nombre de femmes 20–59 bénéficiaires recule de 7,5 %** (638 069 → 590 038 ; minimum de 564 744 en 2022, puis +4,5 % de 2022 à 2025), **les boîtes augmentent de 10,0 %** (2 537 328 → 2 791 548) et **la BSE chute de 57,6 %** (82,75 → 35,08 M€ courants). La BSE par boîte passe de 32,61 à 12,57 € (−61,4 %) et les boîtes par bénéficiaire de 3,98 à 4,73 (+18,9 %).
3. **La baisse de la BSE accompagne surtout celle de la BSE par boîte jusqu'en 2022** (32,61 → 12,43 €), puis la BSE remonte (+7,1 % de 2022 à 2025) avec les boîtes, à BSE par boîte quasi stable (12,57 € en 2025). Ces montants sont en euros courants et non déflatés ; la BSE par boîte est un indicateur composite (prix, conditionnement, mix) qui ne permet pas d'attribuer la baisse à un prix.
4. **En 2025, les hommes de 20–59 ans** (146 706 bénéficiaires ; 15,5 %) pèsent 25,4 % de la BSE (16,81 M€) pour 19,0 % des boîtes, avec une BSE par boîte plus élevée (18,42 € contre 12,57 € chez les femmes 20–59 ans) ; les femmes de 60 ans et plus (131 398 ; 13,9 %) pèsent 14,5 % de la BSE.
5. **En 2025, l'Île-de-France, Auvergne-Rhône-Alpes et les Hauts-de-France** concentrent 39,3 % des bénéficiaires régionaux femmes 20–59 ans (99 712 ; 66 922 ; 66 511). La somme des régions (593 816 bénéficiaires) dépasse de 3 778 (+0,64 %) le total national (590 038) ; les parts régionales sont calculées sur la somme des régions, incluant la région inconnue.
6. **Les prescripteurs sont surtout des médecins généralistes** (74,9 % des boîtes et 72,3 % de la BSE en 2025), devant les prescripteurs salariés (hôpitaux publics) (14,8 % / 16,1 %) et la neurologie (7,0 % / 8,3 %) ; la gynécologie-obstétrique représente 0,6 % des boîtes et de la BSE. De 2014 à 2025, la part des boîtes de la médecine générale recule de 10,0 points (84,9 % → 74,9 %), les hôpitaux publics gagnent 7,5 points (7,3 % → 14,8 %) et la neurologie 3,6 points (3,4 % → 7,0 %).
7. **Parmi les trois classes N02C présentes dans les fichiers** (N02CA, N02CC, N02CX), N02CC représente 91,0 % des boîtes et 98,2 % de la BSE en 2014, 96,6 % et 98,3 % en 2025 chez les femmes 20–59 ans. La hausse de la part des boîtes en 2024 est en partie mécanique : N02CX chute de 35 024 à 21 504 bénéficiaires et de 211 854 à 84 418 boîtes entre 2023 et 2024, sans cause documentée dans les sources consultées.
8. **Portée :** ces chiffres décrivent la migraine *traitée par triptans remboursés en ville*, pas la prévalence de la migraine ni la migraine menstruelle. La classe d'âge publique 20–59 ans ne permet pas d'isoler les 15–49 ans ; aucun taux pour 100 000 n'est calculé faute de dénominateurs de population.

## 2. Méthode en bref

- **Sources.** Fichiers Open Medic 2014–2025 de l'Assurance Maladie (licence ouverte ; sources [S1–S4], cadrage interne [S6]) : bases complémentaires `NB_YYYY_atc4` (totaux), `NB_YYYY_atc4_age_sexe` (âges × sexes), `NB_YYYY_atc4_age_sexe_reg` (âges × sexes × régions) et `NB_YYYY_atc4_age_sexe_spe` (âges × sexes × spécialités du prescripteur) ; pour 2025, la base complète `OPEN_MEDIC_2025.zip` complète les spécialités, absentes des fichiers `NB` 2025. Les fichiers `NB_*_reg` et `NB_*_spe` ont aussi été téléchargés mais ne sont pas utilisés dans les calculs.
- **Définitions.** Filtre `ATC4 = N02CC` (triptans) ; comparateurs `N02CA` et `N02CX`. `nbc` = nombre de bénéficiaires ayant eu au moins une délivrance remboursée dans l'année ; `boites` = nombre de boîtes remboursées ; `BSE` = base de remboursement ; `REM` = montant remboursé. Indicateurs dérivés : `BSE / boîte` et `boîtes / bénéficiaire`.
- **Nomenclatures.** Âge : `0` = 0–19 ans, `20` = 20–59 ans, `60` = 60 ans et plus, `99` = âge inconnu. Sexe : `1` = hommes, `2` = femmes, `9` = inconnu. Régions : codes `11` Île-de-France, `24` Centre-Val de Loire, `27` Bourgogne-Franche-Comté, `28` Normandie, `32` Hauts-de-France, `44` Grand Est, `52` Pays de la Loire, `53` Bretagne, `75` Nouvelle-Aquitaine, `76` Occitanie, `84` Auvergne-Rhône-Alpes, `93` PACA et Corse, `5` régions et départements d'outre-mer, `99` inconnu ; le code `0` (non renseigné, présent certaines années) est regroupé avec `99`. Spécialités : `1` médecine générale, `90` prescripteurs salariés (surtout hôpitaux publics), `32` neurologie, `7` gynécologie-obstétrique, `17` neuropsychiatrie, `99` inconnue, `98` autres prescripteurs de ville non médecins ; les autres codes sont regroupés en « Autres spécialités ».
- **Calculs.** Sommes sur les fichiers agrégés, sans redressement ni extrapolation. Parts calculées sur le total N02CC publié pour les parts nationales ; parts régionales sur la somme des régions (région inconnue incluse) ; parts par spécialité sur le total N02CC des femmes 20–59 ans (les boîtes et la BSE par spécialité sont additives, pas les bénéficiaires). Montants en euros courants, sans déflation ; pourcentages arrondis à une décimale (deux décimaux pour certaines parts régionales). Formules, codes et contrôles en annexe B.

## 3. Évolution 2014–2025 chez les femmes de 20–59 ans

**Tableau 1 — Femmes de 20–59 ans traitées par triptans (N02CC), 2014–2025**

| Année | Bénéficiaires | Part des bénéf. N02CC (%) | Boîtes | BSE (M€ courants) | REM (M€ courants) | BSE / boîte (€) | Boîtes / bénéf. | Part de la BSE N02CC (%) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2014 | 638 069 | 65,8 | 2 537 328 | 82,75 | 55,96 | 32,61 | 3,98 | 59,9 |
| 2015 | 617 991 | 65,2 | 2 519 882 | 67,28 | 45,60 | 26,70 | 4,08 | 58,5 |
| 2016 | 612 463 | 65,1 | 2 521 915 | 58,52 | 39,76 | 23,20 | 4,12 | 57,1 |
| 2017 | 595 468 | 64,7 | 2 484 764 | 53,45 | 36,41 | 21,51 | 4,17 | 55,5 |
| 2018 | 584 253 | 64,2 | 2 502 283 | 45,30 | 30,95 | 18,10 | 4,28 | 55,0 |
| 2019 | 581 325 | 63,8 | 2 525 868 | 38,79 | 26,53 | 15,36 | 4,35 | 53,9 |
| 2020 | 574 987 | 63,9 | 2 541 159 | 36,48 | 25,01 | 14,35 | 4,42 | 54,2 |
| 2021 | 574 464 | 63,4 | 2 613 903 | 34,92 | 23,95 | 13,36 | 4,55 | 53,2 |
| 2022 | 564 744 | 62,8 | 2 633 443 | 32,74 | 22,53 | 12,43 | 4,66 | 52,4 |
| 2023 | 568 394 | 62,6 | 2 668 283 | 33,27 | 22,95 | 12,47 | 4,69 | 52,7 |
| 2024 | 586 724 | 62,5 | 2 777 284 | 34,68 | 23,99 | 12,49 | 4,73 | 52,8 |
| 2025 | 590 038 | 62,4 | 2 791 548 | 35,08 | 24,33 | 12,57 | 4,73 | 52,9 |

*Source : Open Medic, `NB_YYYY_atc4` et `NB_YYYY_atc4_age_sexe`. Parts calculées sur le total N02CC publié (ex. 2025 : 590 038 / 946 027 = 62,37 % ; 35 083 229,16 / 66 271 088,17 = 52,94 %). Montants exacts des années de contrôle (2014, 2025) en annexe B. La cohérence interne des strates âge/sexe 2014–2017 est dégradée (voir § 8).*

![Figure 1 — Évolution 2014–2025 des bénéficiaires et des boîtes/BSE chez les femmes de 20–59 ans](figures/fig1_evolution_2014_2025.png)

*Figure 1 — A. Bénéficiaires N02CC (total, femmes 20–59 ans, hommes 20–59 ans). B. Femmes 20–59 ans : boîtes (barres, axe gauche) et BSE en millions d'euros courants (courbe, axe droit). Sources : `NB_YYYY_atc4` (total) et `NB_YYYY_atc4_age_sexe`.*

Entre 2014 et 2025, le nombre de femmes 20–59 ans bénéficiaires d'au moins un triptan remboursé diminue de 48 031 (−7,5 %), de 638 069 à 590 038. La baisse est continue jusqu'en 2022 (564 744 ; −11,5 % par rapport à 2014), puis le nombre remonte de 4,5 % entre 2022 et 2025. Les boîtes suivent une autre trajectoire : après un minimum en 2017 (2 484 764), elles augmentent de 12,3 % jusqu'en 2025 (2 791 548), soit +10,0 % sur 2014–2025. La BSE et le REM diminuent fortement : la BSE passe de 82,75 à 35,08 M€ (−47,66 M€ ; −57,6 %) et le REM de 55,96 à 24,33 M€ (−31,63 M€ ; −56,5 %). La BSE par boîte chute de 32,61 à 12,43 € entre 2014 et 2022 (−61,9 %), puis reste autour de 12,5 € (12,57 € en 2025 ; +1,1 % depuis 2022). Les boîtes par bénéficiaire augmentent de 18,9 % (3,98 → 4,73).

Le poids des femmes 20–59 ans dans l'ensemble des triptans recule : de 65,8 % à 62,4 % des bénéficiaires, de 61,5 % à 58,0 % des boîtes et de 59,9 % à 52,9 % de la BSE. Sur la même période, le total N02CC passe de 969 927 à 946 027 bénéficiaires (−2,5 %), de 4 126 982 à 4 814 748 boîtes (+16,7 %) et de 138,15 à 66,27 M€ de BSE (−52,0 %). La baisse de la BSE des femmes 20–59 ans est donc plus marquée que celle du total, alors que leurs boîtes augmentent moins que le total.

**Lecture.** La dissociation entre boîtes (en hausse) et BSE (en forte baisse) est portée par la chute de la BSE par boîte jusqu'en 2022 ; depuis 2022, boîtes et BSE progressent ensemble à BSE par boîte quasi stable. Les montants sont en euros courants : l'inflation n'est pas déduite et aucun indice des prix n'est mobilisé. La BSE par boîte dépend du prix, du conditionnement et du mix de molécules ; elle ne permet pas d'isoler un effet prix. Enfin, la somme des strates âge/sexe dépasse le total publié de 7 821 à 8 693 bénéficiaires en 2014–2017, contre 24 à 76 en 2018–2025 : les évolutions autour de 2017–2018 et les comparaisons fines avec 2014–2017 doivent être lues avec prudence (tableau 6).

## 4. Structure par âge et sexe en 2025

**Tableau 2 — Bénéficiaires, boîtes et BSE par âge et sexe, N02CC, 2025**

| Groupe | Bénéficiaires | % du total | Boîtes | % du total | BSE (M€ courants) | % du total | BSE / boîte (€) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Femmes 20–59 ans | 590 038 | 62,4 | 2 791 548 | 58,0 | 35,08 | 52,9 | 12,57 |
| Hommes 20–59 ans | 146 706 | 15,5 | 912 413 | 19,0 | 16,81 | 25,4 | 18,42 |
| Femmes 60 ans et + | 131 398 | 13,9 | 772 415 | 16,0 | 9,63 | 14,5 | 12,46 |
| Hommes 60 ans et + | 35 327 | 3,7 | 234 816 | 4,9 | 3,58 | 5,4 | 15,23 |
| Femmes 0–19 ans | 32 268 | 3,4 | 79 754 | 1,7 | 0,91 | 1,4 | 11,43 |
| Hommes 0–19 ans | 10 207 | 1,1 | 23 547 | 0,5 | 0,26 | 0,4 | 11,04 |
| Sexe inconnu ou âge inconnu | 131 | 0,0 | 255 | 0,0 | 0,003 | 0,0 | 10,96 |
| **Somme des strates** | **946 075** | **100,0** | **4 814 748** | **100,0** | **66,27** | **100,0** | **13,77** |
| **Total publié `NB_2025_atc4`** | **946 027** | — | **4 814 748** | — | **66,27** | — | **13,77** |

*Source : Open Medic, `NB_2025_atc4_age_sexe` et `NB_2025_atc4`. « Sexe inconnu ou âge inconnu » regroupe l'âge inconnu (86 bénéficiaires : 75 femmes, 11 sexe inconnu) et le sexe inconnu à 0–19 ans (12) et 60 ans et plus (33). La somme des strates dépasse le total publié de 48 bénéficiaires (0,005 %) ; boîtes et BSE sont identiques. Écart probablement lié au secret statistique (< 10), sans certitude.*

![Figure 2 — Structure par âge et sexe des bénéficiaires et de la BSE en 2025](figures/fig2_structure_age_sexe_2025.png)

*Figure 2 — A. Bénéficiaires ; B. BSE (M€ courants). Source : `NB_2025_atc4_age_sexe`.*

En 2025, les femmes 20–59 ans concentrent 62,4 % des bénéficiaires, 58,0 % des boîtes et 52,9 % de la BSE. Leur poids en BSE est inférieur de 9,4 points à leur poids en bénéficiaires, en raison d'une BSE par boîte plus faible que celle des hommes 20–59 ans (12,57 € contre 18,42 €) et des hommes de 60 ans et plus (15,23 €). Les hommes 20–59 ans représentent 19,0 % des boîtes mais 25,4 % de la BSE. Les femmes de 60 ans et plus (131 398 bénéficiaires ; 13,9 %) pèsent 14,5 % de la BSE, avec une BSE par boîte proche de celle des femmes 20–59 ans (12,46 €). Les 0–19 ans (42 487 bénéficiaires, 4,5 % du total ; 1,17 M€, 1,8 % de la BSE) et les 60 ans et plus (166 758 ; 17,6 % ; 13,20 M€ ; 19,9 %) incluent respectivement 12 et 33 bénéficiaires de sexe inconnu, regroupés dans la ligne « Sexe inconnu ou âge inconnu » du tableau 2 avec les 86 bénéficiaires d'âge inconnu (soit 131 au total ; 2 795,63 €) ; ces derniers sont marginaux.

## 5. Disparités régionales en 2025 chez les femmes de 20–59 ans

**Tableau 3 — Région de résidence des femmes de 20–59 ans traitées par triptans, N02CC, 2025**

| Région | Bénéficiaires | Part des bénéf. régionales (%) | Boîtes | BSE (M€ courants) | Part de la BSE régionale (%) | BSE / boîte (€) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Île-de-France | 99 712 | 16,8 | 435 077 | 5,36 | 15,3 | 12,31 |
| Auvergne-Rhône-Alpes | 66 922 | 11,3 | 326 580 | 4,05 | 11,6 | 12,41 |
| Hauts-de-France | 66 511 | 11,2 | 309 232 | 3,86 | 11,0 | 12,47 |
| Occitanie | 54 396 | 9,2 | 256 624 | 3,26 | 9,3 | 12,71 |
| Nouvelle-Aquitaine | 53 958 | 9,1 | 259 892 | 3,24 | 9,2 | 12,48 |
| PACA et Corse | 52 823 | 8,9 | 288 634 | 3,80 | 10,8 | 13,16 |
| Grand Est | 52 228 | 8,8 | 244 108 | 3,08 | 8,8 | 12,60 |
| Pays de la Loire | 31 771 | 5,4 | 143 110 | 1,73 | 4,9 | 12,07 |
| Normandie | 29 809 | 5,0 | 139 893 | 1,74 | 5,0 | 12,43 |
| Bretagne | 25 449 | 4,3 | 115 644 | 1,39 | 4,0 | 12,05 |
| Bourgogne-Franche-Comté | 23 600 | 4,0 | 113 840 | 1,45 | 4,1 | 12,72 |
| Centre-Val de Loire | 22 195 | 3,7 | 107 366 | 1,35 | 3,8 | 12,57 |
| Régions et départements d'outre-mer | 13 549 | 2,3 | 49 598 | 0,76 | 2,2 | 15,32 |
| Inconnu | 893 | 0,2 | 1 950 | 0,02 | 0,1 | 11,35 |
| **Somme des régions** | **593 816** | **100,0** | **2 791 548** | **35,08** | **100,0** | **12,57** |
| **Total national femmes 20–59 ans** | **590 038** | — | **2 791 548** | **35,08** | — | **12,57** |

*Source : Open Medic, `NB_2025_atc4_age_sexe_reg` et `NB_2025_atc4_age_sexe`. Parts calculées sur la somme des régions (région inconnue incluse) ; les boîtes et la BSE régionales sont exactement égales au total national (2 791 548 et 35 083 229,16 €), mais la somme des bénéficiaires dépasse le total national de 3 778 (+0,64 %). Sommes arrondies.*

![Figure 3 — Répartition régionale des femmes de 20–59 ans traitées par triptans en 2025](figures/fig3_regions_2025.png)

*Figure 3 — Bénéficiaires femmes 20–59 ans (N02CC) par région de résidence, 2025 ; hors région inconnue. Source : `NB_2025_atc4_age_sexe_reg`.*

Les trois premières régions — Île-de-France, Auvergne-Rhône-Alpes et Hauts-de-France — totalisent 233 145 bénéficiaires, soit 39,3 % de la somme régionale ; suivent l'Occitanie, la Nouvelle-Aquitaine, PACA et Corse et le Grand Est (52 228 à 54 396 chacune). Les régions d'outre-mer représentent 13 549 bénéficiaires (2,3 %) et la région inconnue 893 (0,2 %). Les parts en BSE diffèrent légèrement des parts en bénéficiaires : l'Île-de-France pèse 16,8 % des bénéficiaires mais 15,3 % de la BSE, tandis que la région PACA et Corse pèse 8,9 % des bénéficiaires et 10,8 % de la BSE. Parmi les 13 régions identifiées, la BSE par boîte varie de 12,05 € (Bretagne) à 15,32 € (outre-mer) ; la région inconnue est à 11,35 €. Ces écarts ne sont pas standardisés sur la population, l'âge, le prix ou le mix et ne permettent pas de conclure à des différences de risque ou de prise en charge.

Par rapport à 2014, les bénéficiaires régionaux femmes 20–59 ans diminuent dans 12 régions sur 13 : seule la Bretagne progresse (+1,6 %) ; les baisses les plus fortes concernent le Grand Est (−14,8 %), le Centre-Val de Loire (−14,4 %) et l'Île-de-France (−13,0 %), tandis que les Pays de la Loire (−0,4 %), Auvergne-Rhône-Alpes (−1,0 %) et l'outre-mer (−3,2 %) sont quasi stables. Cette comparaison reste descriptive et approximative, compte tenu de l'écart de cohérence des strates âge/sexe en 2014–2017 et de la somme régionale supérieure au total national.

## 6. Spécialité du prescripteur

**Tableau 4 — Répartition des boîtes et de la BSE par spécialité du prescripteur, femmes 20–59 ans, 2014, 2024 et 2025**

| Catégorie (code) | 2014 % boîtes | 2024 % boîtes | 2025 % boîtes | 2024 % BSE | 2025 % BSE | BSE 2025 (M€) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Médecine générale (1) | 84,9 | 76,7 | 74,9 | 74,3 | 72,3 | 25,37 |
| Hôpitaux publics / prescripteurs salariés (90) | 7,3 | 13,6 | 14,8 | 14,8 | 16,1 | 5,65 |
| Neurologie (32) | 3,4 | 6,3 | 7,0 | 7,5 | 8,3 | 2,91 |
| Spécialité inconnue (99) | 1,6 | 1,8 | 1,7 | 1,8 | 1,7 | 0,61 |
| Gynécologie-obstétrique (7) | 1,5 | 0,7 | 0,6 | 0,6 | 0,6 | 0,20 |
| Neuropsychiatrie (17) | 0,6 | 0,5 | 0,5 | 0,5 | 0,5 | 0,17 |
| Autres spécialités | 0,7 | 0,5 | 0,5 | 0,5 | 0,5 | 0,16 |
| **Total** | **100,0** | **100,0** | **100,0** | **100,0** | **100,0** | **35,08** |

*Sources : 2014–2024, `NB_YYYY_atc4_age_sexe_spe` ; 2025, `OPEN_MEDIC_2025.zip` (filtre ATC4 = N02CC, âge = 20, sexe = 2, agrégation par `PSP_SPE`). En 2014–2024, la somme des boîtes et de la BSE par spécialité est exactement égale au total N02CC des femmes 20–59 ans ; en 2025, la base complète donne les boîtes et la BSE, mais pas de dénombrement de bénéficiaires par spécialité. Sommes arrondies.*

![Figure 4 — Prescripteurs de triptans chez les femmes de 20–59 ans, 2025 et évolution 2014–2025](figures/fig4_prescripteurs_2025.png)

*Figure 4 — A. Part de la BSE 2025 par spécialité (et part des boîtes entre parenthèses). B. Évolution 2014–2025 de la part des boîtes pour les quatre principales catégories. Sources : `NB_YYYY_atc4_age_sexe_spe` (2014–2024) et `OPEN_MEDIC_2025.zip` (2025).*

En 2025, la médecine générale concentre 74,9 % des boîtes et 72,3 % de la BSE, devant les prescripteurs salariés (hôpitaux publics) (14,8 % des boîtes ; 16,1 % de la BSE) et la neurologie (7,0 % ; 8,3 %). La gynécologie-obstétrique reste très minoritaire (0,6 % des boîtes et de la BSE), de même que la neuropsychiatrie (0,5 %) ; la spécialité est inconnue pour 1,7 % des boîtes et des BSE, et les autres spécialités représentent 0,5 %. Entre 2014 et 2025, la part des boîtes de la médecine générale diminue de 10,0 points (84,9 % → 74,9 %), au profit des hôpitaux publics (+7,5 points ; 7,3 % → 14,8 %) et de la neurologie (+3,6 points ; 3,4 % → 7,0 %) ; la gynécologie-obstétrique recule de 0,9 point (1,5 % → 0,6 %). Les parts en BSE suivent la même hiérarchie, avec un poids des hôpitaux publics et de la neurologie légèrement supérieur à leur poids en boîtes.

Le dénombrement des bénéficiaires par spécialité n'est pas additif : une même femme peut recevoir des triptans de plusieurs prescripteurs dans l'année. En 2024, dernière année disponible pour ce dénombrement, 493 014 bénéficiaires avaient au moins une délivrance de médecine générale (84,0 % du total national de 586 724), 111 058 des hôpitaux publics (18,9 %), 43 289 de neurologie (7,4 %), 20 262 une spécialité inconnue (3,5 %), 8 266 de gynécologie-obstétrique (1,4 %), 3 619 de neuropsychiatrie (0,6 %) et 5 929 une autre spécialité (1,0 %) ; la somme (685 437) dépasse le total national de 16,8 %. Ces pourcentages ne s'additionnent donc pas ; seules les parts de boîtes et de BSE le font (somme exacte au total).

Pour 2025, les fichiers `NB_2025_atc4_spe` et `NB_2025_atc4_age_sexe_spe` ne contiennent aucune ligne N02 (394 codes ATC4 présents, aucun N02), alors que N02CC figure dans les fichiers 2014–2024. Les parts 2025 sont donc calculées depuis la base complète `OPEN_MEDIC_2025.zip` (boîtes et BSE uniquement) ; la somme par spécialité y est exactement égale au total des femmes 20–59 ans (2 791 548 boîtes ; 35 083 229,16 €). Le changement de source pour la seule année 2025 et le code 90 (« prescripteurs salariés », majoritairement hôpitaux publics) imposent de lire les évolutions de spécialité comme descriptives.

## 7. Comparaison avec N02CA et N02CX

**Tableau 5 — Comparateurs N02CA et N02CX chez les femmes de 20–59 ans et part de N02CC, années choisies**

| Année | N02CA bénéf. | N02CA boîtes | N02CA BSE (k€) | N02CX bénéf. | N02CX boîtes | N02CX BSE (k€) | N02CC part des boîtes (%) | N02CC part de la BSE (%) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2014 | 11 454 | 49 945 | 207,9 | 43 701 | 202 483 | 1 330,0 | 91,0 | 98,2 |
| 2019 | 5 845 | 25 690 | 79,9 | 41 647 | 223 214 | 1 135,6 | 91,0 | 97,0 |
| 2023 | 3 417 | 14 485 | 45,0 | 35 024 | 211 854 | 1 044,9 | 92,2 | 96,8 |
| 2024 | 3 318 | 13 547 | 42,2 | 21 504 | 84 418 | 560,7 | 96,6 | 98,3 |
| 2025 | 2 938 | 11 777 | 35,7 | 18 881 | 87 878 | 568,8 | 96,6 | 98,3 |

*Source : `NB_YYYY_atc4_age_sexe`. Parts de N02CC calculées sur la somme N02CA + N02CC + N02CX des femmes 20–59 ans, en boîtes et en BSE. BSE en milliers d'euros courants. Les trois classes sont les seules classes N02C présentes dans les fichiers ATC4 téléchargés pour 2014–2025.*

Parmi les trois classes N02C présentes dans les fichiers, N02CC domine largement : 91,0 % des boîtes et 98,2 % de la BSE en 2014, 96,6 % et 98,3 % en 2025. Les volumes de N02CA diminuent fortement (11 454 → 2 938 bénéficiaires ; 49 945 → 11 777 boîtes ; BSE 207,9 → 35,7 k€). N02CX recule aussi (43 701 → 18 881 bénéficiaires ; 202 483 → 87 878 boîtes ; BSE 1 330,0 → 568,8 k€), mais avec une **rupture en 2024** : de 2023 à 2024, ses bénéficiaires passent de 35 024 à 21 504 (−38,6 %), ses boîtes de 211 854 à 84 418 (−60,1 %) et sa BSE de 1 044,9 à 560,7 k€ (−46,3 %). Cette rupture, dont la cause n'est pas documentée dans les sources consultées, fait mécaniquement passer la part de N02CC de 92,2 % à 96,6 % des boîtes entre 2023 et 2024 ; elle ne doit pas être lue comme une évolution thérapeutique. La part de N02CC est calculée parmi ces trois classes seulement : les fichiers ATC4 téléchargés ne contiennent pas d'autre classe N02C, et les antalgiques, AINS, traitements de fond ou anti-CGRP ne sont pas inclus.

## 8. Limites et anomalies

### 8.1 Limites de fond

- **Pas de diagnostic ni de lien au cycle.** Un triptan remboursé est un proxy de migraine *traitée* ; il peut correspondre à une autre céphalée ou à un usage ponctuel. Les données ne renseignent ni la migraine avec/sans aura, ni les jours de crise, ni le cycle menstruel, ni la grossesse, ni la ménopause. Elles ne mesurent donc ni la prévalence de la migraine ni la migraine menstruelle ou périmenstruelle.
- **Pas d'individu ni de suivi.** Les données sont annuelles et agrégées ; un bénéficiaire est une personne ayant eu au moins une délivrance dans l'année. On ne peut pas mesurer l'incidence, la durée du traitement, la persistance, les changements de traitement, ni la répartition des doses ; les analyses sont écologiques et ne permettent aucune inférence causale.
- **Âge et dénominateurs.** La classe publique 20–59 ans agrège les 20–49 et 50–59 ans et exclut les 15–19 ans : elle ne se superpose ni à 15–49 ans ni à 18–50 ans. Aucun taux pour 100 000 n'est calculé dans cette note, faute d'avoir ajouté des dénominateurs de population ; les volumes régionaux et les comparaisons femmes/hommes ne sont pas standardisés sur la population, l'âge ou le prix.
- **Périmètre des données.** Open Medic couvre les remboursements de médicaments délivrés en pharmacie de ville, tous régimes, France entière (DROM inclus) ; il exclut l'hôpital, les médicaments non remboursés et les honoraires de dispensation (depuis 2015). Les « boîtes » sont des conditionnements, pas des doses définies journalières (DDD) ; une hausse des boîtes peut refléter un changement de conditionnement, de durée de prescription ou de mix.
- **Montants.** Tous les montants sont en euros courants ; aucune déflation n'est appliquée (aucun indice INSEE n'a été ajouté). La BSE par boîte est un indicateur composite (prix, conditionnement, mix) et non un prix unitaire ; la baisse de 2014 à 2022 est compatible avec un effet prix majoritaire, sans permettre de l'attribuer.
- **Secret statistique et agrégation.** Les cellules sous le seuil de 10 bénéficiaires sont masquées et les données sont agrégées. Les sommes de strates (âge/sexe, région, spécialité) peuvent différer du total pour les bénéficiaires ; les boîtes et la BSE, elles, sont additives dans les contrôles effectués. Les montants et pourcentages sont arrondis.
- **Ruptures et version des données.** Les séries ne sont pas parfaitement homogènes sur 2014–2025 : cohérence interne des strates âge/sexe dégradée en 2014–2017, rupture de N02CX en 2024, changement de source pour les spécialités 2025, corrections publiées en 2025–2026. Les fichiers utilisés sont ceux téléchargés le 20 décembre 2026 ; une mise à jour ultérieure de l'Assurance Maladie peut modifier les valeurs.

**Tableau 6 — Synthèse des contrôles de cohérence et anomalies**

| Contrôle | Constat | Traitement dans la note |
| --- | --- | --- |
| Somme des strates âge/sexe vs total N02CC (bénéficiaires) | 2014–2017 : +7 821 à +8 693 ; 2018–2025 : +24 à +76 ; 2025 : +48 (946 075 vs 946 027). Boîtes et BSE identiques chaque année. | Parts nationales sur le total publié ; strate femmes 20–59 ans utilisée telle quelle ; prudence autour de 2017–2018. Cause non documentée ; pour +48 en 2025, probable secret statistique (< 10), sans certitude. |
| Somme des régions vs total national (femmes 20–59 ans, bénéficiaires) | Excédent chaque année de +3 775 à +5 608 (+0,6 % à +1,0 %) ; 2025 : 593 816 vs 590 038 (+3 778 ; +0,64 %). Boîtes et BSE exactement égales au total. | Parts régionales calculées sur la somme des régions, région inconnue incluse ; la somme régionale n'est pas présentée comme le total national. |
| Somme des spécialités vs total national (femmes 20–59 ans, bénéficiaires) | Excédent : 2014 +68 702 (706 771 vs 638 069 ; +10,8 %) ; 2024 +98 713 (685 437 vs 586 724 ; +16,8 %). Boîtes et BSE exactement égales au total en 2014–2024. | Aucune part de bénéficiaires par spécialité n'est présentée comme additive ; seules les parts de boîtes et de BSE sont utilisées. |
| Fichiers `NB_2025_atc4_spe` et `NB_2025_atc4_age_sexe_spe` | Aucune ligne N02 sur 394 codes ATC4 (N02CC présent en 2014–2024). | Spécialités 2025 calculées depuis `OPEN_MEDIC_2025.zip` : boîtes et BSE seulement, sans dénombrement de bénéficiaires. |
| N02CX femmes 20–59 ans en 2024 | Bénéficiaires 35 024 → 21 504 ; boîtes 211 854 → 84 418 ; BSE 1 044,9 → 560,7 k€ entre 2023 et 2024. Cause non documentée. | Tableau 5 conservé ; la hausse de la part de N02CC en 2024 (92,2 % → 96,6 %) n'est pas interprétée comme un changement thérapeutique. |
| Total N02CC 2025 publié vs recalculé | Redon et al. (2026) [S5] : 949 639 patients ; fichier `NB_2025_atc4` : 946 027, soit −3 612 (−0,38 %). | Le recalcul 946 027 est utilisé ; l'écart est signalé. |
| REM 2025 base complète vs fichier NB | 46 901 273,62 € vs 46 901 272,17 € (+1,45 €) ; boîtes et BSE identiques. | REM du fichier `NB_2025_atc4` utilisé ; écart d'arrondi négligeable. |
| Code région `0` | Présent certaines années (2017–2020, 2022–2024), volumes faibles ; absent en 2025. | Regroupé avec `99` « inconnu / non renseigné » ; en 2025, région inconnue = 893 bénéficiaires. |
| Corrections officielles | Région 2025 corrigée le 10/07/2026 ; dénombrement ATC5 classe N corrigé le 18/05/2026 ; montants ATC3/ATC4 2023–2024 corrigés le 02/06/2025. | Fichiers téléchargés le 20/12/2026 après corrections ; versions à re-vérifier avant toute réutilisation. |

## 9. Conclusion

Le volet Q1-A est réalisé avec les données ouvertes agrégées, sans contact ni demande d'accès. Il fournit une description reproductible 2014–2025 des femmes de 20–59 ans traitées par triptans : environ 590 000 bénéficiaires en 2025 (62,4 % des bénéficiaires N02CC), 2,79 millions de boîtes (58,0 %) et 35,08 M€ de BSE (52,9 %) ; entre 2014 et 2025, moins de bénéficiaires (−7,5 %), plus de boîtes (+10,0 %) et une BSE en forte baisse (−57,6 %), portée par la BSE par boîte (−61,4 %). Les principaux contrastes descriptifs concernent l'âge et le sexe (BSE par boîte plus élevée chez les hommes 20–59 ans), les régions (Île-de-France, Auvergne-Rhône-Alpes et Hauts-de-France en tête) et les prescripteurs (recul relatif de la médecine générale au profit des hôpitaux publics et de la neurologie).

Ces résultats décrivent la migraine traitée par triptans remboursés en ville ; ils ne mesurent ni la prévalence de la migraine, ni la migraine menstruelle, ni le parcours individuel. Le volet B (MIG-ESND/ESND 2016–2021) et le volet Q2 (recueil prospectif de 3 cycles avec agenda et classification ICHD-3) restent nécessaires pour ces questions ; aucune démarche d'accès n'est engagée dans cette note.

## Annexe A — Sources, fichiers et empreintes

**Sources principales (consultées le 20 décembre 2026)**

- **[S1]** Assurance Maladie, *Open Medic : base complète sur les dépenses de médicaments — 2014 à 2025* (mise à jour 21/04/2026 ; licence ouverte). <https://www.assurance-maladie.ameli.fr/etudes-et-donnees/open-medic-base-complete-depenses-medicaments>
- **[S2]** Assurance Maladie, *Open Medic : bases complémentaires sur les dépenses de médicaments — 2014 à 2025* (mise à jour 21/04/2026 ; corrections 2023–2024, 2025 et ATC5 classe N). <https://www.assurance-maladie.ameli.fr/etudes-et-donnees/open-medic-depenses-beneficiaires-medicaments>
- **[S3]** data.gouv.fr, *Open Medic : base complète sur les dépenses de médicaments interrégimes* (fiche mise à jour le 03/12/2026 ; rappel de l'anomalie régionale 2025 et de sa correction). <https://www.data.gouv.fr/datasets/open-medic-base-complete-sur-les-depenses-de-medicaments-interregimes>
- **[S4]** HAS, *Open SNDS — tableau de bord Open Medic* (classes d'âge 0–19, 20–59, 60 ans et plus, âge inconnu). <https://open-snds.has-sante.fr/dashboard> ; nomenclatures Open SNDS : `PSP_SPE_SNDS.csv`, `BEN_RES_REG.csv`, `IR_SEX_V.csv`, `AGE_BEN_SNDS.csv`, <https://gitlab.has-sante.fr/has-sante/public/open_snds/-/tree/develop/data/nomenclatures>.
- **[S5]** Redon S, Arcani V, Donnet A. *Rev Neurol (Paris)* 2026;182(9):831–839 (PMID 42773051 ; DOI 10.1016/j.neurol.2026.08.003) ; source publiée de référence pour le total 2025 (949 639 patients traités, contre 946 027 recalculés).
- **[S6]** Sources internes : `NOTE_FAISABILITE_DONNEES_FRANCAISES.md` (§3.3, §6 volet Q1-A, annexe B) ; `AUDIT_SCIENTIFIQUE_2026-12-19.md` (§4, recalcul Open Medic 2025) ; `MANUEL_CLASSIFICATION_ICHD-3_3_CYCLES.md` (contexte migraine menstruelle, hors calculs).

**Fichiers téléchargés**

- **Bases complémentaires 2014–2025 (72 fichiers, 6 par année)** depuis `https://open-data-assurance-maladie.ameli.fr/medicaments/download2.php?Dir_Rep=YYYY_ATC4` : `NB_YYYY_atc4.CSV.gz`, `NB_YYYY_atc4_age_sexe.CSV.gz`, `NB_YYYY_atc4_age_sexe_reg.CSV.gz`, `NB_YYYY_atc4_age_sexe_spe.CSV.gz`, `NB_YYYY_atc4_reg.CSV.gz`, `NB_YYYY_atc4_spe.CSV.gz`. Quatre types par année sont utilisés dans les calculs (`atc4`, `age_sexe`, `age_sexe_reg`, `age_sexe_spe`) ; `_reg` et `_spe` ne sont pas utilisés.
- **Base complète 2025 :** `OPEN_MEDIC_2025.zip` (26 746 721 octets ; contient `OPEN_MEDIC_2025.CSV`, 469 117 185 octets ; séparateur `;`), depuis `https://open-data-assurance-maladie.ameli.fr/medicaments/download.php?Dir_Rep=Open_MEDIC_Base_Complete&Annee=2025`.
- Les fichiers sources restent dans le dossier temporaire `C:/Users/TheBox/AppData/Local/Temp/openmedic_q1a` ; ils ne sont pas recopiés dans le projet ni dans `G:/Recherche_Migraines/`.

**Empreintes SHA-256 des fichiers 2025 utilisés**

| Fichier | SHA-256 |
| --- | --- |
| `OPEN_MEDIC_2025.zip` | `4ca3d4b9204c46458014b68a47663028020eb52f50e09b50107ceed4088cceb3` |
| `NB_2025_atc4.CSV.gz` | `334ef5941cb55cef176257977bf3f2b1acc8b9698eaae9a9bab47b484ff223b7` |
| `NB_2025_atc4_age_sexe.CSV.gz` | `e659333066303b07e9f5d8a2eb3e1534d3d403adc895de33b3b91b3de7c4978b` |
| `NB_2025_atc4_age_sexe_reg.CSV.gz` | `08221d4d68a1170b39eae9cf163128de3f981bfaf0c7364281705efd6a16b18d` |
| `NB_2025_atc4_age_sexe_spe.CSV.gz` | `59cc7df2242baefc78cab1de24d12bc83952c9690a5bec50e65fed7457ca32f0` |

*Les trois premières empreintes sont conformes à celles de l'audit du 19/12/2026 ; les deux suivantes ont été calculées sur les fichiers téléchargés le 20/12/2026.*

## Annexe B — Détail des calculs, codes et contrôles

1. **Extraction.** Lecture en flux des fichiers `.CSV.gz` (séparateur `;`, en-têtes ramenés en minuscules car `AGE`/`age` et `L_ATC4`/`l_atc4` varient selon les années) et du CSV 2025 dans le zip. Montants français convertis en décimaux (point = milliers, virgule = décimale). Filtres : `atc4 = N02CC` (et `N02CA`, `N02CX` pour le tableau 5) ; âge `20` et sexe `2` pour les femmes 20–59 ans.
2. **Indicateurs.** `BSE / boîte = BSE / boîtes` ; `boîtes / bénéficiaire = boîtes / nbc` ; `part des bénéficiaires = nbc F20–59 / nbc total N02CC × 100` (idem boîtes, BSE) ; `part régionale = valeur région / somme des régions × 100` (région inconnue incluse) ; `part par spécialité = valeur spécialité / total F20–59 × 100` ; `part N02CC = N02CC / (N02CA + N02CC + N02CX) × 100`. Aucun taux pour 100 000, aucune standardisation, aucune extrapolation.
3. **Codes âge et sexe.** Âge : `0` = 0–19 ans, `20` = 20–59 ans, `60` = 60 ans et plus, `99` = inconnu. Sexe : `1` = hommes, `2` = femmes, `9` = inconnu. Pour 2025, la somme des strates est de 946 075 bénéficiaires (dont 131 d'âge ou de sexe inconnu : 86 d'âge inconnu et 45 de sexe inconnu chez les 0–19 et 60 ans et plus), contre 946 027 au total publié ; boîtes (4 814 748) et BSE (66 271 088,17 €) sont identiques.
4. **Codes région (`BEN_RES_REG`).** `5` = régions et départements d'outre-mer ; `11` = Île-de-France ; `24` = Centre-Val de Loire ; `27` = Bourgogne-Franche-Comté ; `28` = Normandie ; `32` = Hauts-de-France ; `44` = Grand Est ; `52` = Pays de la Loire ; `53` = Bretagne ; `75` = Nouvelle-Aquitaine ; `76` = Occitanie ; `84` = Auvergne-Rhône-Alpes ; `93` = Provence-Alpes-Côte d'Azur et Corse ; `99` = inconnu. Le code `0` (non renseigné, présent certaines années) est regroupé avec `99` ; aucun code `0` en 2025. Somme régionale 2025 : 593 816 bénéficiaires, 2 791 548 boîtes, 35 083 229,16 € ; région inconnue : 893 bénéficiaires, 1 950 boîtes, 22 131,73 €.
5. **Codes spécialité (`PSP_SPE`).** `1` = médecine générale ; `90` = prescripteurs salariés (surtout hôpitaux publics) ; `32` = neurologie ; `7` = gynécologie-obstétrique ; `17` = neuropsychiatrie ; `99` = inconnu ; `98` = autres prescripteurs de ville non médecins ; les autres codes (4, 15, 11, 14, 3, 42, 2, 6, 5, 9, 12, 8, 13, etc.) sont regroupés en « Autres spécialités ».
6. **Valeurs exactes de contrôle.** 2014, femmes 20–59 ans : 638 069 bénéficiaires ; 2 537 328 boîtes ; BSE 82 745 165,02 € ; REM 55 958 058,06 €. Total N02CC 2014 : 969 927 bénéficiaires ; 4 126 982 boîtes ; BSE 138 148 846,03 €. 2025, femmes 20–59 ans : 590 038 bénéficiaires ; 2 791 548 boîtes ; BSE 35 083 229,16 € ; REM 24 332 872,09 €. Total N02CC 2025 : 946 027 bénéficiaires ; 4 814 748 boîtes ; BSE 66 271 088,17 € ; REM 46 901 272,17 € (base complète : REM 46 901 273,62 €, écart +1,45 € ; boîtes et BSE identiques).
7. **Spécialités 2025 depuis la base complète.** Filtre `ATC4 = N02CC`, `age = 20`, `sexe = 2`, agrégation par `PSP_SPE` (et `BEN_REG` pour la région) des colonnes `BOITES`, `REM`, `BSE`. Agrégats 2025 femmes 20–59 ans : médecine générale 2 091 807 boîtes / 25 373 114,59 € ; hôpitaux publics 412 542 / 5 648 039,32 € ; neurologie 194 714 / 2 907 107,44 € ; spécialité inconnue 47 471 / 612 143,42 € ; gynécologie-obstétrique 17 208 / 204 626,02 € ; neuropsychiatrie 14 316 / 174 611,79 € ; autres spécialités 13 490 / 163 586,58 €. Sommes : 2 791 548 boîtes et 35 083 229,16 € (égales au total).
8. **Contrôles de cohérence (2014–2025).** Boîtes et BSE de la somme des régions = total national chaque année ; boîtes et BSE de la somme des spécialités = total national chaque année 2014–2024 ; bénéficiaires de la somme des régions > total national chaque année (+3 775 à +5 608) ; bénéficiaires de la somme des spécialités > total national chaque année 2014–2024 (+68 702 en 2014 à +98 713 en 2024) ; somme des strates âge/sexe > total publié de 7 821 à 8 693 en 2014–2017 et de 24 à 76 en 2018–2025. Les fichiers `NB_2025_atc4_spe` et `NB_2025_atc4_age_sexe_spe` contiennent 394 codes ATC4 et aucune ligne N02 (0 ligne).
9. **Arrondis.** Les calculs sont faits sur les valeurs non arrondies, puis arrondis à une décimale (pourcentages) ou deux décimales (BSE en M€, BSE/boîte, boîtes/bénéficiaire) ; les sommes de lignes arrondies peuvent différer du total de 0,01 à 0,02 unité. Les montants exacts au centime sont ceux des fichiers sources.
10. **Reproductibilité.** Les données étant publiques, les tableaux et figures peuvent être recalculés à partir des URL de l'annexe A, des filtres et formules ci-dessus et des empreintes SHA-256 des fichiers 2025. Le code d'analyse n'est pas joint ; le fichier intermédiaire d'agrégation (`openmedic_summary.json`) reste dans le dossier temporaire avec les sources et n'est pas un livrable.

## Annexe C — Conformité et fichiers produits

- **Aucun contact, aucune demande d'accès.** Aucun courriel, formulaire, appel, compte ou dossier n'a été adressé ou déposé ; aucune donnée individuelle n'a été demandée ni obtenue ; seules les données agrégées ouvertes de l'Assurance Maladie et les nomenclatures publiques HAS/Open SNDS ont été utilisées.
- **Fichiers produits.** `NOTE_DESCRIPTIVE_OPEN_MEDIC_Q1A_2014_2025.md` (UTF-8/LF) ; `figures/fig1_evolution_2014_2025.png`, `figures/fig2_structure_age_sexe_2025.png`, `figures/fig3_regions_2025.png`, `figures/fig4_prescripteurs_2025.png` (PNG). Mise à jour de `PAQUET_PREPARATION_2027.md` (§6) et de `MEMOIRE_RECHERCHE_LIENS.md` (section 8 septdecies, CRLF pur conservé).
- **Synchronisation G.** Copies synchronisées vers `G:/Recherche_Migraines/` (note, dossier `figures/`, paquet, mémoire) et comparées octet par octet.
- **Fichiers protégés G intacts.** `RAPPORT_ESSAIM.md`, `etat_veille.json`, `research_swarm/data/swarm.sqlite`, `research_swarm/output/` ne sont ni copiés ni modifiés.
- **Protocole verrouillé inchangé.** `PROTOCOLE_REVUE_SYSTEMATIQUE_VIVANTE.md` : 74 594 octets, SHA-256 `df571152d2948b6e9c5b630c8ad9e0e880595c8a9d4a8ad123e8a01275200f9b` ; manifeste cohérent (`protocol_version` 1.1, PROSPERO `a_deposer_avant_selection`, identifiant null).
- **Aucun commit ni push** ; aucune modification de la base de veille ou des fichiers de données du projet.

