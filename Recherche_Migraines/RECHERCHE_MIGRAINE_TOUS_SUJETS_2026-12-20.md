# Recherche élargie à la migraine — tous sujets (20 décembre 2026)

**Date :** 20 décembre 2026 · **Statut :** rapport interne de recherche, non validé ; **aucune action n'est lancée** (aucun contact, dépôt, recrutement, pré-criblage ou collecte). Le protocole de revue systématique vivante v1.1 et son manifeste sont inchangés (74 594 octets, SHA-256 `df571152d2948b6e9c5b630c8ad9e0e880595c8a9d4a8ad123e8a01275200f9b`).

**Objet :** répondre à la demande du 20 décembre 2026 de chercher d'autres documents sur la migraine sans se limiter aux règles. Le périmètre de recherche de l'essaim est élargi (`--perimetre migraine`, le périmètre `regles` restant par défaut) et une recherche ponctuelle a été menée sur les API publiques.

## 1. Méthode

- **Périmètre de l'essaim** : `--perimetre migraine` (commandes `run` et `watch`) utilise 7 requêtes (`migraine`, `migraine treatment`, `migraine prevention`, `migraine diagnosis`, `migraine guideline`, `migraine CGRP`, `migraine France`) et retient tout résultat qui parle de migraine ou de céphalée, sans exiger de mot-clé de cycle. En périmètre `migraine`, l'analyse Gemini Neon et la réinjection de ses requêtes sont désactivées : le méga prompt est propre au périmètre `regles`. Voir `research_swarm/README.md`.
- **Recherche ponctuelle du 20/12/2026** : appels publics via les connecteurs de l'essaim, cache dans un dossier temporaire (aucune écriture dans `data/http_cache` ni dans `data/swarm.sqlite`) : PubMed (6 résultats par requête, 7 requêtes), OpenAlex (5 résultats, requêtes `migraine` et `migraine treatment`), Europe PMC préprints (5 résultats, `migraine treatment`), ClinicalTrials.gov (20 essais, requête `migraine`). Filtre migraine/céphalée sans filtre de cycle, puis exclusion des items dont le titre ou le résumé contient cycle/ménstruel/hormonal.
- **Portée** : 11 groupes, 33 items retenus hors cycle, soit 30 références distinctes après dédoublonnage (20 publications PubMed, 2 références OpenAlex, 3 préprints, 5 essais). Les pages n'ont pas été ouvertes ; titres, revues, années, DOI, PMID et statuts viennent des API. Ce sont des **pistes à vérifier par lecture humaine**, pas des preuves validées. Traçabilité : section « 8 tervicies » de `MEMOIRE_RECHERCHE_LIENS.md`.

## 2. Publications (PubMed, repere 20/12/2026)

| Titre | Revue, année | DOI | PMID |
| --- | --- | --- | --- |
| 2025 guideline update to acute treatment of migraine for adults in the emergency department: the American Headache Society evidence assessment of parenteral pharmacotherapies | Headache, 2026 | 10.1111/head.70016 | [41321235](https://pubmed.ncbi.nlm.nih.gov/41321235/) |
| Acute Treatment of Migraine | Continuum, 2024 | 10.1212/CON.0000000000001402 | [38568487](https://pubmed.ncbi.nlm.nih.gov/38568487/) |
| Hallmarks of primary headache: part 1 – migraine | J Headache Pain, 2024 | 10.1186/s10194-024-01889-x | [39482575](https://pubmed.ncbi.nlm.nih.gov/39482575/) |
| CGRP physiology, pharmacology, and therapeutic targets: migraine and beyond | Physiol Rev, 2023 | 10.1152/physrev.00059.2021 | [36454715](https://pubmed.ncbi.nlm.nih.gov/36454715/) |
| Genetics of migraine: where are we now? | J Headache Pain, 2023 | 10.1186/s10194-023-01547-8 | [36800925](https://pubmed.ncbi.nlm.nih.gov/36800925/) |
| The evolutionary meaning of migraine | Cephalalgia, 2023 | 10.1177/03331024231209303 | [38041827](https://pubmed.ncbi.nlm.nih.gov/38041827/) |
| European Headache Federation guideline on the use of monoclonal antibodies targeting the calcitonin gene related peptide pathway for migraine prevention — 2022 update | J Headache Pain, 2022 | 10.1186/s10194-022-01431-x | [35690723](https://pubmed.ncbi.nlm.nih.gov/35690723/) |
| Prevention of Migraine | Semin Neurol, 2022 | 10.1055/s-0042-1758781 | [36513096](https://pubmed.ncbi.nlm.nih.gov/36513096/) |
| Pharmacological treatment of migraine: drug classes, mechanisms of action, clinical trials and new treatments | Br J Pharmacol, 2021 | 10.1111/bph.15657 | [34379793](https://pubmed.ncbi.nlm.nih.gov/34379793/) |
| Vestibular migraine of childhood and recurrent vertigo of childhood: diagnostic criteria consensus (Bárány Society/IHS) | J Vestib Res, 2021 | 10.3233/VES-200003 | [33386837](https://pubmed.ncbi.nlm.nih.gov/33386837/) |
| Practice guideline update summary: acute treatment of migraine in children and adolescents (AAN/AHS) | Neurology, 2019 | 10.1212/WNL.0000000000008095 | [31413171](https://pubmed.ncbi.nlm.nih.gov/31413171/) |
| CGRP and the trigeminal system in migraine | Headache, 2019 | 10.1111/head.13529 | [30982963](https://pubmed.ncbi.nlm.nih.gov/30982963/) |
| Migraine Headache Prophylaxis | Am Fam Physician, 2019 | — | [30600979](https://pubmed.ncbi.nlm.nih.gov/30600979/) |
| CGRP as the target of new migraine therapies — successful translation from bench to clinic | Nat Rev Neurol, 2018 | 10.1038/s41582-018-0003-1 | [29691490](https://pubmed.ncbi.nlm.nih.gov/29691490/) |
| Acute Migraine Headache: Treatment Strategies | Am Fam Physician, 2018 | — | [29671521](https://pubmed.ncbi.nlm.nih.gov/29671521/) |
| Prevention of migraine | Headache, 2013 | 10.1111/head.12192 | [24020956](https://pubmed.ncbi.nlm.nih.gov/24020956/) |
| Migraine diagnosis: screening items, instruments, and scales | Acta Anaesthesiol Taiwan, 2012 | 10.1016/j.aat.2012.05.002 | [22769861](https://pubmed.ncbi.nlm.nih.gov/22769861/) |
| Migraine—diagnosis and treatment | Aust Fam Physician, 2005 | — | [16113698](https://pubmed.ncbi.nlm.nih.gov/16113698/) |
| Diagnosis and treatment of migraine | Mayo Clin Proc, 2002 | 10.4065/77.3.255 | [11888029](https://pubmed.ncbi.nlm.nih.gov/11888029/) |
| Migraine variants | Curr Pain Headache Rep, 2001 | 10.1007/s11916-001-0084-0 | [11252150](https://pubmed.ncbi.nlm.nih.gov/11252150/) |

*Lecture : les requêtes PubMed sont triées par pertinence ; les 6 premiers résultats par requête sont pris en compte. Plusieurs documents sont des revues générales anciennes ou déjà connus du dossier.*

## 3. Publications générales très citées (OpenAlex, repere 20/12/2026)

| Titre | Revue, année | DOI | Citations |
| --- | --- | --- | ---: |
| The International Classification of Headache Disorders, 3rd edition (ICHD-3) | Cephalalgia, 2018 | 10.1177/0333102417738202 | 13 289 |
| Global, regional, and national incidence, prevalence, and years lived with disability for 328 diseases and injuries for 195 countries, 1990–2016 (GBD 2016) | The Lancet, 2017 | 10.1016/S0140-6736(17)32154-2 | 9 519 |

*Ces deux références sont déjà connues du dossier (ICHD-3 et fardeau mondial) ; elles sont renvoyées par les requêtes `migraine` et `migraine treatment`.*

## 4. Préprints (Europe PMC, repere 20/12/2026)

| Titre | Année | DOI | Lien |
| --- | --- | --- | --- |
| Advanced lipid-based nanocarriers for naratriptan hydrochloride: a path to improved migraine treatment | 2025 | 10.21203/rs.3.rs-6029615/v1 | <https://europepmc.org/article/PPR/PPR979368> |
| Enhancing acute migraine treatment: exploring solid lipid nanoparticles and nanostructured lipid carriers for the nose-to-brain route | 2024 | 10.20944/preprints202409.2019.v1 | <https://europepmc.org/article/PPR/PPR916223> |
| Migraine treatment: towards new pharmacological targets | 2023 | 10.20944/preprints202307.0175.v1 | <https://europepmc.org/article/PPR/PPR686369> |

*Préprints non évalués par les pairs.*

## 5. Essais (ClinicalTrials.gov, repere 20/12/2026)

| Identifiant | Titre | Statut | Lien |
| --- | --- | --- | --- |
| NCT06459635 | Migraine Attack Pain Phase Prediction Study | ACTIVE_NOT_RECRUITING | <https://clinicaltrials.gov/study/NCT06459635> |
| NCT00122278 | Headache in the Emergency Department (ED) — multi-center research network | COMPLETED | <https://clinicaltrials.gov/study/NCT00122278> |
| NCT03576820 | Intranasal Lidocaine to Treat Pediatric Migraine in the Emergency Department | UNKNOWN | <https://clinicaltrials.gov/study/NCT03576820> |
| NCT00530517 | Needle-free Intraject® system during acute migraine attack | COMPLETED | <https://clinicaltrials.gov/study/NCT00530517> |
| NCT03465826 | Mobile health pain-coping skills training for chronic migraine (AIM 4) | WITHDRAWN | <https://clinicaltrials.gov/study/NCT03465826> |

*16 des 20 essais renvoyés par la requête `migraine` sont hors cycle.*

## 6. Limites

- **Exploration ponctuelle non systématique** : PubMed trié par pertinence (6 résultats par requête), OpenAlex 5, préprints 5, essais 20 ; pas de recherche exhaustive ni de dépistage formel. Rejouer les requêtes à une autre date donne d'autres résultats.
- **Résultats génériques ou anciens** : les listes PubMed contiennent surtout des revues générales, dont plusieurs antérieures à 2020 ; rien ne remplace une lecture ciblée.
- **Aucun texte intégral lu, aucune conclusion clinique tirée.** Toutes ces références sont des pistes (`repere`) à confirmer avant citation.
- **Aucune donnée de santé, aucune coordonnée, aucun contact, aucune action lancée.** Protocole de revue systématique vivante v1.1 et manifeste inchangés.
