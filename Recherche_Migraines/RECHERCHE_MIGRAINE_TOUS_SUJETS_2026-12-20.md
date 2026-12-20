# Recherche élargie à la migraine — tous sujets (20 décembre 2026)

**Date :** 20 décembre 2026 · **Statut :** rapport public de recherche, non validé ; **aucune action n'est lancée** (aucun contact, dépôt, recrutement ni pré-criblage). Le protocole de revue systématique vivante v1.1 et son manifeste sont inchangés (74 594 octets, SHA-256 `df571152d2948b6e9c5b630c8ad9e0e880595c8a9d4a8ad123e8a01275200f9b`).

**Objet :** répondre à la demande du 20 décembre 2026 de chercher d'autres documents sur la migraine sans se limiter aux règles. Le périmètre de recherche de l'essaim est élargi (`--perimetre migraine`, le périmètre `regles` restant par défaut) et une recherche ponctuelle a été menée sur les API publiques. Un cycle complet de l'essaim a ensuite été lancé le même jour avec ce périmètre et sans Gemini Neon (section 7).

## 1. Méthode

- **Périmètre de l'essaim** : `--perimetre migraine` (commandes `run` et `watch`) utilise 7 requêtes (`migraine`, `migraine treatment`, `migraine prevention`, `migraine diagnosis`, `migraine guideline`, `migraine CGRP`, `migraine France`) et retient tout résultat qui parle de migraine ou de céphalée, sans exiger de mot-clé de cycle. En périmètre `migraine`, l'analyse Gemini Neon et la réinjection de ses requêtes sont désactivées : le méga prompt est propre au périmètre `regles`. Voir `research_swarm/README.md`.
- **Recherche ponctuelle du 20/12/2026** : appels publics via les connecteurs de l'essaim, cache dans un dossier temporaire (aucune écriture dans `data/http_cache` ni dans `data/swarm.sqlite`) : PubMed (6 résultats par requête, 7 requêtes), OpenAlex (5 résultats, requêtes `migraine` et `migraine treatment`), Europe PMC préprints (5 résultats, `migraine treatment`), ClinicalTrials.gov (20 essais, requête `migraine`). Filtre migraine/céphalée sans filtre de cycle, puis exclusion des items dont le titre ou le résumé contient cycle/ménstruel/hormonal.
- **Portée** : 11 groupes, 33 items retenus hors cycle, soit 30 références distinctes après dédoublonnage (20 publications PubMed, 2 références OpenAlex, 3 préprints, 5 essais). Les pages n'ont pas été ouvertes ; titres, revues, années, DOI, PMID et statuts viennent des API. Ce sont des **pistes à vérifier par lecture humaine**, pas des preuves validées. Traçabilité : section « 8 tervicies » de `MEMOIRE_RECHERCHE_LIENS.md`.
- **Cycle de l'essaim (section 7)** : `python swarm.py run --perimetre migraine --no-neon --refresh` (cycle 33, statut `partial`) a ajouté 129 publications et 241 essais à la base locale ; les 25 références déjà citées ici et les 5 essais déjà cités en section 5 ne sont pas répétés dans la section 7, qui liste 104 nouvelles publications, 236 nouveaux essais et 15 nouvelles thèses.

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

## 7. Cycle de l'essaim du 20 décembre 2026 (périmètre migraine, sans Neon)

**Commande :** `python swarm.py run --perimetre migraine --no-neon --refresh` (cycle 33, 20/12/2026 de 15 h 43 à 15 h 57 UTC, 804 s, statut `partial`). Gemini Neon est désactivé (`--no-neon`) et aucune requête Neon n'est réinjectée en périmètre `migraine`.

**Collecte :** 7 requêtes générales ; 517 résultats reçus, 79 écartés par le filtre migraine/céphalée, **129 nouvelles publications** et **241 nouveaux essais** ajoutés à la base locale (`data/swarm.sqlite`), ainsi que **15 nouveaux éléments de veille française** (15 thèses theses.fr) et **3 ressources Open Medic déjà connues**, marquées doublons. La base passe de 182 à 311 publications et de 45 à 286 essais. Les exports complets sont dans `research_swarm/output/latest/` et le rapport de l'essaim dans `RAPPORT_ESSAIM.md`.

- **Publications** : PubMed 84, Europe PMC 40 (préprints), OpenAlex 5.
- **Essais** : ClinicalTrials.gov 177, CTIS 49, OMS ICTRP 15 ; 51 des 241 nouveaux essais déclarent un site en France et 73 sont actifs, autorisés ou en recrutement.
- **Veille française** : 12 sources joignables sur 13, 57 éléments reçus, 15 nouveaux, 3 doublons ; EndoFrance en erreur réseau (délai dépassé) ; 3 sources sans élément (ANSM, SFETD, HAS), dont deux en silence prolongé ; 109 éléments uniques au total.
- **Vérifications** : agent `verify` en échec partiel (1 lien cassé sur 218, 11 erreurs réseau ; 7 affirmations en erreur, 1 confirmée, 1 introuvable ; 14 chiffres du benchmark confirmés) ; agent `test` : 266 tests OK ; agent `critic` : 0 problème. Le statut `partial` du cycle vient de `verify`. Alertes locales de santé : quota ou accès limité pour Crossref (22 réponses 429) et pour le site de la HAS (1 réponse 403).
- **Limite** : titres, revues, statuts, DOI et identifiants viennent des API ; aucun texte intégral n'a été lu et aucune conclusion clinique n'est tirée. Les 25 références déjà citées dans les sections 2 à 5 (20 publications PubMed, 2 références OpenAlex, 3 préprints) et les 5 essais déjà cités en section 5 ne sont pas répétés ci-dessous ; les tableaux listent les 104 nouvelles publications et les 236 nouveaux essais restants. Aucune inclusion ou exclusion n'est décidée automatiquement.

### 7.1 Nouvelles publications PubMed (64)

| Titre | Revue, année | DOI | PMID |
| --- | --- | --- | --- |
| Pharmacologic Treatment for Migraine Prevention in Adults Practice Guideline Recommendations: Report of the AAN Guidelines Subcommittee and the American Headache Society. | Headache, 2026 | 10.1111/head.70199 | [42673606](https://pubmed.ncbi.nlm.nih.gov/42673606/) |
| Pharmacologic Treatment for Migraine Prevention in Adults Practice Guideline Recommendations: Report of the AAN Guidelines Subcommittee and the American Headache Society. | Neurology, 2026 | 10.1212/WNL.0000000000214881 | [42673560](https://pubmed.ncbi.nlm.nih.gov/42673560/) |
| Advances in Migraine Treatment: A Comprehensive Clinical Review. | Current protein & peptide science, 2025 | 10.2174/0113892037329429241123095325 | [39810518](https://pubmed.ncbi.nlm.nih.gov/39810518/) |
| CGRP-Targeted Migraine Therapies in Patients With Vascular Risk Factors or Stroke: A Review. | Neurology, 2025 | 10.1212/WNL.0000000000213852 | [40537071](https://pubmed.ncbi.nlm.nih.gov/40537071/) |
| Early treatment in migraine - A call to shift prevention from attacks to disease progression: A position statement from the International Headache Society. | Cephalalgia : an international journal of headache, 2025 | 10.1177/03331024251387721 | [41134822](https://pubmed.ncbi.nlm.nih.gov/41134822/) |
| Evidence-based guidelines for the pharmacological treatment of migraine, summary version. | Cephalalgia : an international journal of headache, 2025 | 10.1177/03331024251321500 | [40277321](https://pubmed.ncbi.nlm.nih.gov/40277321/) |
| Migraine Headache Prophylaxis. | American family physician, 2025 | — | [40378325](https://pubmed.ncbi.nlm.nih.gov/40378325/) |
| Migraine management in France: Practices of general practitioners and neurologists. | Revue neurologique, 2025 | 10.1016/j.neurol.2025.06.006 | [40681456](https://pubmed.ncbi.nlm.nih.gov/40681456/) |
| PACAP versus CGRP in migraine: From mouse models to clinical translation. | Cephalalgia : an international journal of headache, 2025 | 10.1177/03331024251364242 | [40931761](https://pubmed.ncbi.nlm.nih.gov/40931761/) |
| Pharmacologic Treatments of Acute Episodic Migraine Headache in Outpatient Settings: A Clinical Guideline From the American College of Physicians. | Annals of internal medicine, 2025 | 10.7326/ANNALS-24-03095 | [40096690](https://pubmed.ncbi.nlm.nih.gov/40096690/) |
| Prevention of Episodic Migraine Headache Using Pharmacologic Treatments in Outpatient Settings: A Clinical Guideline From the American College of Physicians. | Annals of internal medicine, 2025 | 10.7326/ANNALS-24-01052 | [39899861](https://pubmed.ncbi.nlm.nih.gov/39899861/) |
| Should CBD be used for migraine? | JAAPA : official journal of the American Academy of Physician Assistants, 2025 | 10.1097/01.JAA.0000000000000234 | [40729106](https://pubmed.ncbi.nlm.nih.gov/40729106/) |
| The Role of Magnesium in Depression, Migraine, Alzheimer's Disease, and Cognitive Health: A Comprehensive Review. | Nutrients, 2025 | 10.3390/nu17132216 | [40647320](https://pubmed.ncbi.nlm.nih.gov/40647320/) |
| Updated Canadian Headache Society Migraine Prevention Guideline with Systematic Review and Meta-analysis. | The Canadian journal of neurological sciences. Le journal canadien des sciences neurologiques, 2025 | 10.1017/cjn.2024.285 | [39506371](https://pubmed.ncbi.nlm.nih.gov/39506371/) |
| CGRP monoclonal antibodies and CGRP receptor antagonists (Gepants) in migraine prevention. | Handbook of clinical neurology, 2024 | 10.1016/B978-0-12-823357-3.00024-0 | [38307640](https://pubmed.ncbi.nlm.nih.gov/38307640/) |
| International Headache Society global practice recommendations for the acute pharmacological treatment of migraine. | Cephalalgia : an international journal of headache, 2024 | 10.1177/03331024241252666 | [39133176](https://pubmed.ncbi.nlm.nih.gov/39133176/) |
| Migraine treatment: Position paper of the French Headache Society. | Revue neurologique, 2024 | 10.1016/j.neurol.2024.09.008 | [39406556](https://pubmed.ncbi.nlm.nih.gov/39406556/) |
| Onabotulinumtoxina in the Prevention of Migraine in Pediatric Population: A Systematic Review. | Toxins, 2024 | 10.3390/toxins16070295 | [39057935](https://pubmed.ncbi.nlm.nih.gov/39057935/) |
| [Anti-calcitonin generelated peptide (CGRP) therapies for migraine]. | La Revue du praticien, 2023 | — | [36916250](https://pubmed.ncbi.nlm.nih.gov/36916250/) |
| A Multimodal Conservative Approach to Treating Migraine: A Physical Therapist's Perspective. | Current pain and headache reports, 2023 | 10.1007/s11916-023-01140-3 | [37515744](https://pubmed.ncbi.nlm.nih.gov/37515744/) |
| Rimegepant: A Review in the Acute Treatment and Preventive Treatment of Migraine. | CNS drugs, 2023 | 10.1007/s40263-023-00988-8 | [36739335](https://pubmed.ncbi.nlm.nih.gov/36739335/) |
| CGRP in Childhood and Adolescence Migraine: (Patho)physiological and Clinical Aspects. | Current pain and headache reports, 2022 | 10.1007/s11916-022-01047-5 | [35353359](https://pubmed.ncbi.nlm.nih.gov/35353359/) |
| CGRP receptor antagonists for migraine. Are they also AMY1 receptor antagonists? | British journal of pharmacology, 2022 | 10.1111/bph.15585 | [34076887](https://pubmed.ncbi.nlm.nih.gov/34076887/) |
| Functional MRI in migraine. | Current opinion in neurology, 2022 | 10.1097/WCO.0000000000001060 | [35674076](https://pubmed.ncbi.nlm.nih.gov/35674076/) |
| Role of Omics in Migraine Research and Management: A Narrative Review. | Molecular neurobiology, 2022 | 10.1007/s12035-022-02930-3 | [35796901](https://pubmed.ncbi.nlm.nih.gov/35796901/) |
| Vestibular migraine. | Arquivos de neuro-psiquiatria, 2022 | 10.1590/0004-282X-ANP-2022-S111 | [35976301](https://pubmed.ncbi.nlm.nih.gov/35976301/) |
| Genetics of migraine. | Revue neurologique, 2021 | 10.1016/j.neurol.2021.06.002 | [34304862](https://pubmed.ncbi.nlm.nih.gov/34304862/) |
| The American Headache Society Consensus Statement: Update on integrating new migraine treatments into clinical practice. | Headache, 2021 | 10.1111/head.14153 | [34160823](https://pubmed.ncbi.nlm.nih.gov/34160823/) |
| [Novel migraine treatment with CGRP-related monoclonal antibodies]. | Rinsho shinkeigaku = Clinical neurology, 2020 | 10.5692/clinicalneurol.cn-001469 | [32893246](https://pubmed.ncbi.nlm.nih.gov/32893246/) |
| Calcitonin gene-related peptide (CGRP): role in migraine pathophysiology and therapeutic targeting. | Expert opinion on therapeutic targets, 2020 | 10.1080/14728222.2020.1724285 | [32003253](https://pubmed.ncbi.nlm.nih.gov/32003253/) |
| Exercise and Migraine Prevention: a Review of the Literature. | Current pain and headache reports, 2020 | 10.1007/s11916-020-00868-6 | [32529311](https://pubmed.ncbi.nlm.nih.gov/32529311/) |
| Neuroimaging for Migraine: The American Headache Society Systematic Review and Evidence-Based Guideline. | Headache, 2020 | 10.1111/head.13720 | [31891197](https://pubmed.ncbi.nlm.nih.gov/31891197/) |
| Pharmacological options for the treatment of chronic migraine pain. | Best practice & research. Clinical anaesthesiology, 2020 | 10.1016/j.bpa.2020.08.002 | [33004155](https://pubmed.ncbi.nlm.nih.gov/33004155/) |
| Pharmacological treatment of migraine: CGRP and 5-HT beyond the triptans. | Pharmacology & therapeutics, 2020 | 10.1016/j.pharmthera.2020.107528 | [32173558](https://pubmed.ncbi.nlm.nih.gov/32173558/) |
| Safety and efficacy of galcanezumab in patients for whom previous migraine preventive medication from two to four categories had failed (CONQUER): a multicentre, randomised, double-blind, placebo-controlled, phase 3b trial. | The Lancet. Neurology, 2020 | 10.1016/S1474-4422(20)30279-9 | [32949542](https://pubmed.ncbi.nlm.nih.gov/32949542/) |
| Targeting CGRP for migraine treatment: mechanisms, antibodies, small molecules, perspectives. | Expert review of neurotherapeutics, 2020 | 10.1080/14737175.2020.1772758 | [32434430](https://pubmed.ncbi.nlm.nih.gov/32434430/) |
| Acute Treatment of Migraine. | Neurologic clinics, 2019 | 10.1016/j.ncl.2019.07.006 | [31563229](https://pubmed.ncbi.nlm.nih.gov/31563229/) |
| CGRP in Animal Models of Migraine. | Handbook of experimental pharmacology, 2019 | 10.1007/164_2018_187 | [30689086](https://pubmed.ncbi.nlm.nih.gov/30689086/) |
| Migraine burden and costs in France: a nationwide claims database analysis of triptan users. | Journal of medical economics, 2019 | 10.1080/13696998.2019.1590841 | [30836035](https://pubmed.ncbi.nlm.nih.gov/30836035/) |
| Migraine overview and summary of current and emerging treatment options. | The American journal of managed care, 2019 | — | [30681821](https://pubmed.ncbi.nlm.nih.gov/30681821/) |
| Phytomedicines in the Treatment of Migraine. | CNS drugs, 2019 | 10.1007/s40263-018-0597-2 | [30627973](https://pubmed.ncbi.nlm.nih.gov/30627973/) |
| Practice guideline update summary: Pharmacologic treatment for pediatric migraine prevention: Report of the Guideline Development, Dissemination, and Implementation Subcommittee of the American Academy of Neurology and the American Headache Society. | Neurology, 2019 | 10.1212/WNL.0000000000008105 | [31413170](https://pubmed.ncbi.nlm.nih.gov/31413170/) |
| Migraine Variants in Children. | Pediatric annals, 2018 | 10.3928/19382359-20180126-02 | [29446794](https://pubmed.ncbi.nlm.nih.gov/29446794/) |
| Reconsideration of the diagnosis and treatment of childhood migraine: A practical review of clinical experiences. | Brain & development, 2017 | 10.1016/j.braindev.2016.11.011 | [27993427](https://pubmed.ncbi.nlm.nih.gov/27993427/) |
| Vestibular migraine: who is the patient? | Neurological sciences : official journal of the Italian Neurological Society and of the Italian Society of Clinical Neurophysiology, 2017 | 10.1007/s10072-017-2882-0 | [28527080](https://pubmed.ncbi.nlm.nih.gov/28527080/) |
| Migraine management in pregnancy. | Clinical and experimental obstetrics & gynecology, 2016 | — | [30074315](https://pubmed.ncbi.nlm.nih.gov/30074315/) |
| Managing childhood migraine. | Australian family physician, 2015 | — | [26209983](https://pubmed.ncbi.nlm.nih.gov/26209983/) |
| Triptans in the Acute Treatment of Migraine: A Systematic Review and Network Meta-Analysis. | Headache, 2015 | 10.1111/head.12601 | [26178694](https://pubmed.ncbi.nlm.nih.gov/26178694/) |
| [Migraine and hypothalamus]. | Revue neurologique, 2013 | 10.1016/j.neurol.2013.03.005 | [23602116](https://pubmed.ncbi.nlm.nih.gov/23602116/) |
| Bloody migraine? | Stroke, 2013 | 10.1161/STROKEAHA.113.002994 | [24085023](https://pubmed.ncbi.nlm.nih.gov/24085023/) |
| Migraine diagnosis and pathophysiology. | Continuum (Minneapolis, Minn.), 2012 | 10.1212/01.CON.0000418640.07405.31 | [22868539](https://pubmed.ncbi.nlm.nih.gov/22868539/) |
| Migraine and stroke. | Journal of the neurological sciences, 2010 | 10.1016/j.jns.2010.08.058 | [20858559](https://pubmed.ncbi.nlm.nih.gov/20858559/) |
| Migraine headaches: diagnosis and management. | Optometry (St. Louis, Mo.), 2009 | 10.1016/j.optm.2008.06.008 | [19264290](https://pubmed.ncbi.nlm.nih.gov/19264290/) |
| Vestibular migraine. | Neurologic clinics, 2009 | 10.1016/j.ncl.2008.11.004 | [19289221](https://pubmed.ncbi.nlm.nih.gov/19289221/) |
| Migraine prevention. | Practical neurology, 2007 | 10.1136/jnnp.2007.134023 | [18024778](https://pubmed.ncbi.nlm.nih.gov/18024778/) |
| Topiramate for migraine prevention. | Pharmacotherapy, 2006 | 10.1592/phco.26.3.375 | [16503717](https://pubmed.ncbi.nlm.nih.gov/16503717/) |
| [Migraine with psychiatric co-morbidity]. | Revue neurologique, 2005 | 10.1016/s0035-3787(05)85113-6 | [16141955](https://pubmed.ncbi.nlm.nih.gov/16141955/) |
| Retinal migraine. | Current pain and headache reports, 2005 | 10.1007/s11916-005-0035-2 | [16004843](https://pubmed.ncbi.nlm.nih.gov/16004843/) |
| The treatment of pediatric migraine. | Pediatric annals, 2005 | 10.3928/0090-4481-20050601-10 | [16018227](https://pubmed.ncbi.nlm.nih.gov/16018227/) |
| Migraine. | Lancet (London, England), 2004 | 10.1016/S0140-6736(04)15440-8 | [15070571](https://pubmed.ncbi.nlm.nih.gov/15070571/) |
| Migraine: diagnosis and rational treatment. | International journal of fertility and women's medicine, 1998 | — | [9609210](https://pubmed.ncbi.nlm.nih.gov/9609210/) |
| Migraine: definitions, mechanisms, and treatment. | Southern medical journal, 1996 | 10.1097/00007611-199608000-00002 | [8701373](https://pubmed.ncbi.nlm.nih.gov/8701373/) |
| Migraine and pregnancy. | Advances in neurology, 1994 | — | [8291477](https://pubmed.ncbi.nlm.nih.gov/8291477/) |
| Migraine headache variants. | The Clinical journal of pain, 1989 | 10.1097/00002508-198903000-00004 | [2520376](https://pubmed.ncbi.nlm.nih.gov/2520376/) |

*Titres repris tels quels des API (coquilles incluses) ; des libellés identiques peuvent désigner des notices distinctes (co-publication AAN/AHS dans Headache et Neurology, PMID 42673606 et 42673560 ; « Vestibular migraine. » 2009 et 2022).*

### 7.2 Nouveaux préprints Europe PMC (37)

| Titre | Année | DOI | Préprint |
| --- | --- | --- | --- |
| ABO blood group distribution in migraine patients; the relationship of phenotypes with migraine subtypes, clinical features, and white matter lesions: A Retrospective Case-Control Study | 2026 | 10.21203/rs.3.rs-8489964/v1 | [PPR1144831](https://europepmc.org/article/PPR/PPR1144831) |
| Calcitonin Gene-Related Peptide-Targeted Migraine Prevention in the Gulf Cooperation Council: A Structured Evidence Review of Guidelines, Access, and Patient-Stratified Care | 2026 | 10.20944/preprints202610.0073.v1 | [PPR1331827](https://europepmc.org/article/PPR/PPR1331827) |
| Chronobiological Mechanisms and Temporal Regulation in Migraine: A Conceptual Review | 2026 | 10.12688/f1000research.180510.2 | [PPR1378300](https://europepmc.org/article/PPR/PPR1378300) |
| Comparative Efficacy and Safety of Calcitonin Gene-Related Peptide Monoclonal Antibodies Versus Oral Gepants for Episodic Migraine Prevention: A Bayesian Network Meta-Analysis of Randomized Controlled Trials | 2026 | 10.64898/2026.05.18.26352539 | [PPR1238517](https://europepmc.org/article/PPR/PPR1238517) |
| Country-level genetic associations with migraine burden in 20 countries: a genomic epidemiological analysis | 2026 | 10.21203/rs.3.rs-11859836/v1 | [PPR1389778](https://europepmc.org/article/PPR/PPR1389778) |
| Effect of Structured Non-Pharmacological Counselling on Migraine-Related Disability and Quality of Life: A Randomised Interventional Cohort Study in a Tertiary Care Hospital. | 2026 | 10.21203/rs.3.rs-11702687/v1 | [PPR1365969](https://europepmc.org/article/PPR/PPR1365969) |
| Higher platelet counts are associated with migraine risk across three cohorts among more than 21,000 cases | 2026 | 10.64898/2026.11.09.26367616 | [PPR1363643](https://europepmc.org/article/PPR/PPR1363643) |
| Histamine H 3 receptor expression in trigeminal ganglion and migraine-related regions in rat brain | 2026 | 10.21203/rs.3.rs-11772344/v1 | [PPR1377632](https://europepmc.org/article/PPR/PPR1377632) |
| Ninjurin-1 is differentially regulated in the dura mater and trigeminal ganglion and blockade of its N-terminal adhesion motif attenuates nitroglycerin-induced migraine-like pain in rats | 2026 | 10.21203/rs.3.rs-11971965/v1 | [PPR1390625](https://europepmc.org/article/PPR/PPR1390625) |
| Participation of Latin America and the Caribbean in vestibular migraine research: a bibliometric study | 2026 | 10.64898/2026.11.20.26368624 | [PPR1376955](https://europepmc.org/article/PPR/PPR1376955) |
| Persistence of pharmacological migraine prevention based on statutory health insurance claims data from Germany: A retrospective cohort study | 2026 | 10.21203/rs.3.rs-9655209/v1 | [PPR1247420](https://europepmc.org/article/PPR/PPR1247420) |
| Targeting TRPC5 ameliorates acute migraine symptoms and chronic central sensitization by blocking the PI3K-Akt/P2X7R/IL-1β cascade | 2026 | 10.21203/rs.3.rs-10684070/v1 | [PPR1307521](https://europepmc.org/article/PPR/PPR1307521) |
| Testing Whether Psychological Treatment Works Better After a Drug Has Taken Effect: A Deferred-Start Design with Re-Randomization, Illustrated by CGRP-Pathway Antibodies in Chronic Migraine | 2026 | 10.20944/preprints202610.0107.v2 | [PPR1388389](https://europepmc.org/article/PPR/PPR1388389) |
| TRPV1-expressing neurons are dispensable for photophobia: evidence from a novel mouse Light Sensitivity Assay (LSA) | 2026 | 10.21203/rs.3.rs-12050952/v1 | [PPR1396740](https://europepmc.org/article/PPR/PPR1396740) |
| “Use All Your Tools in Your Toolbox”: A Qualitative Inquiry Into the Role of New Zealand Osteopaths in Treating Patients With Migraine | 2026 | 10.21203/rs.3.rs-12089062/v1 | [PPR1393061](https://europepmc.org/article/PPR/PPR1393061) |
| Efficacy and Safety of CGRP Monoclonal Antibodies for Migraine Prevention in Episodic Migraine; a Network Meta-analysis | 2025 | 10.21203/rs.3.rs-7517901/v1 | [PPR1099065](https://europepmc.org/article/PPR/PPR1099065) |
| Headache Assessment Via Digital Platform in United States (Head-US): Baseline Study Characteristics, Diagnosis, and Treatment Patterns | 2025 | 10.1101/2025.04.03.25325136 | [PPR999072](https://europepmc.org/article/PPR/PPR999072) |
| Investigation of the Effects of Climate on Migraine Patients’ Headaches | 2025 | 10.21203/rs.3.rs-8128201/v1 | [PPR1128780](https://europepmc.org/article/PPR/PPR1128780) |
| Rethinking Migraine Prevention: A Systematic Review Comparing Noninvasive Brain Stimulation and Pharmacological Treatments | 2025 | 10.22541/au.176179688.83694993/v1 | [PPR1201146](https://europepmc.org/article/PPR/PPR1201146) |
| The association between sleep duration with migraine frequency, disability and perceived stress in the Headache Assessment via a Digital platform in United States (HeAD-US) Study | 2025 | 10.1101/2025.10.23.25338639 | [PPR1107847](https://europepmc.org/article/PPR/PPR1107847) |
| Comparative Long-Term Effectiveness Of OnabotulinumtoxinA (Botox) And Anti CGRP In Migraine Prevention: A Systematic Review | 2024 | 10.12688/f1000research.151605.1 | [PPR869842](https://europepmc.org/article/PPR/PPR869842) |
| Epidemiological, clinical characterization and treatment patterns of migraine patients in a Colombian cohort from 2018 to 2022. | 2024 | 10.21203/rs.3.rs-4688318/v1 | [PPR893073](https://europepmc.org/article/PPR/PPR893073) |
| Photophobia is associated with lower sleep quality in individuals with migraine: Results from the American Registry for Migraine Research (ARMR) | 2024 | 10.21203/rs.3.rs-3864442/v1 | [PPR790809](https://europepmc.org/article/PPR/PPR790809) |
| Stroke Risk Reduction in Migraine Patients Using Propranolol: Evidence from Two Large-Scale Real-World Data Analyses | 2024 | 10.1101/2024.06.11.24308801 | [PPR866191](https://europepmc.org/article/PPR/PPR866191) |
| Urine 5-Hydroxyindoleacetic Acid Negatively Correlates with Migraine Occurrence and Characteristics in the Interictal Phase of Episodic Migraine | 2024 | 10.20944/preprints202404.0703.v1 | [PPR835297](https://europepmc.org/article/PPR/PPR835297) |
| Altered Choroid Plexus Volume and Association with Migraine Pathophysiology | 2023 | 10.21203/rs.3.rs-3682762/v1 | [PPR768447](https://europepmc.org/article/PPR/PPR768447) |
| Cabergoline as a Preventive Migraine Treatment: An Investigator-Initiated Randomized Controlled Trial | 2023 | 10.1101/2023.12.27.23300273 | [PPR780171](https://europepmc.org/article/PPR/PPR780171) |
| Carbonation and sweet taste dysgeusia with Topiramate therapy for migraine prevention treatment: a case report | 2023 | 10.21203/rs.3.rs-2647253/v1 | [PPR629755](https://europepmc.org/article/PPR/PPR629755) |
| Effects of Introvision, a self-regulation method with a mindfulness-based perception technique in migraine prevention: a monocentric randomized waiting-list controlled study (IntroMig Study) | 2023 | 10.21203/rs.3.rs-3325442/v1 | [PPR723053](https://europepmc.org/article/PPR/PPR723053) |
| Evaluating the Efficacy of EEG Features and Data Fusion in Migraine Diagnosis | 2023 | 10.21203/rs.3.rs-3265602/v1 | [PPR710887](https://europepmc.org/article/PPR/PPR710887) |
| From CGRP to PACAP: Unraveling the Next Chapter in Migraine Treatment | 2023 | 10.20944/preprints202309.0459.v2 | [PPR743143](https://europepmc.org/article/PPR/PPR743143) |
| Meta-regression to explain the placebo effects in clinical trials of anti-CGRP monoclonal antibodies for migraine prevention | 2023 | 10.22541/au.167655246.61092667/v1 | [PPR618015](https://europepmc.org/article/PPR/PPR618015) |
| Pharmacogenomic Study—A Pilot Study of the Effect of Pharmacogenomic Phenotypes on the Adequate Dosing of Verapamil for Migraine Prevention | 2022 | 10.21203/rs.3.rs-2365333/v1 | [PPR585095](https://europepmc.org/article/PPR/PPR585095) |
| Effect of Calcitonin Gene-Related Peptide Receptor Antagonists on Migraine Treatment: A Meta-Analysis | 2021 | 10.21203/rs.3.rs-603934/v1 | [PPR355810](https://europepmc.org/article/PPR/PPR355810) |
| Music therapy as a migraine treatment: protocol for a systematic review and meta-analysis | 2021 | 10.1101/2021.02.24.21252365 | [PPR289361](https://europepmc.org/article/PPR/PPR289361) |
| Potential Characteristics for Prediction of the Efficacy of Non-Steroid Anti-Inflammatory Drugs for Migraine Treatment: A Retrospective Cohort Study | 2021 | 10.21203/rs.3.rs-618382/v1 | [PPR357196](https://europepmc.org/article/PPR/PPR357196) |
| A Patient perspective of Complementary and Integrative Medicine (CIM) for Migraine Treatment: A social media survey | 2020 | 10.21203/rs.3.rs-25263/v1 | [PPR158324](https://europepmc.org/article/PPR/PPR158324) |

### 7.3 Nouvelles publications générales OpenAlex (3)

| Titre | Revue, année | DOI | Citations |
| --- | --- | --- | ---: |
| [Global burden of 369 diseases and injuries in 204 countries and territories, 1990–2019: a systematic analysis for the Global Burden of Disease Study 2019](https://doi.org/10.1016/s0140-6736(20)30925-9) | The Lancet, 2020 | 10.1016/s0140-6736(20)30925-9 | 23329 |
| [2021 ESC Guidelines on cardiovascular disease prevention in clinical practice](https://doi.org/10.1093/eurheartj/ehab484) | European Heart Journal, 2021 | 10.1093/eurheartj/ehab484 | 8867 |
| [Global, regional, and national incidence, prevalence, and years lived with disability for 310 diseases and injuries, 1990–2015: a systematic analysis for the Global Burden of Disease Study 2015](https://doi.org/10.1016/s0140-6736(16)31678-6) | The Lancet, 2016 | 10.1016/s0140-6736(16)31678-6 | 8793 |

*Ces trois références générales (fardeau mondial GBD 2015 et 2019, prévention cardiovasculaire ESC 2021) sont renvoyées par la requête large pour leur nombre de citations ; elles ne portent pas spécifiquement sur la migraine.*

### 7.4 Nouveaux essais (236)

**Essais actifs, autorisés ou en recrutement (73)**

| Identifiant | Titre | Statut | Pays | Lien |
| --- | --- | --- | --- | --- |
| NCT07170176 | Effects of PFO Closure on Glymphatic Function and Clinical Symptoms in Patients With Migraine | RECRUITING | China | <https://clinicaltrials.gov/study/NCT07170176> |
| NCT07191145 | Eary Infusion of Eptinezumab for TreatmEnt of ACute Post-Traumatic Headaches (ELITE-ACT) | RECRUITING | Canada | <https://clinicaltrials.gov/study/NCT07191145> |
| NCT07348783 | Yogabased Movements for Primary Headaches (Migraine and/or Cluster Headache) - YOURHEAD | RECRUITING | Sweden | <https://clinicaltrials.gov/study/NCT07348783> |
| NCT07568496 | Greater Occipital Nerve Block for Migraine With Medication Overuse Headache | RECRUITING | Thailand | <https://clinicaltrials.gov/study/NCT07568496> |
| NCT07599228 | Using Virtual Reality to Teach Mindfulness to People With Migraine | RECRUITING | United States | <https://clinicaltrials.gov/study/NCT07599228> |
| NCT06426316 | The Role of Cytokines and Regulatory T Lymphocytes in Migraine Pathophysiology. | RECRUITING | France | <https://clinicaltrials.gov/study/NCT06426316> |
| NCT06623188 | Treatment of Episodic Migraine With AURICular Neuromodulation | RECRUITING | France | <https://clinicaltrials.gov/study/NCT06623188> |
| NCT06967909 | Tai Chi and Acupuncture on Migraine Attack Prevention and Brain White Matter Changes | RECRUITING | Hong Kong | <https://clinicaltrials.gov/study/NCT06967909> |
| NCT07579481 | Vortioxetine in Depression and Concomitant Migraine | RECRUITING | Italy | <https://clinicaltrials.gov/study/NCT07579481> |
| NCT06224959 | Migraine and Neuropathic Pain in Osteoarthritis | RECRUITING | France | <https://clinicaltrials.gov/study/NCT06224959> |
| NCT06248671 | Prophylactic Treatment With Atorvastatin for Episodic Migraine. | RECRUITING | Norway | <https://clinicaltrials.gov/study/NCT06248671> |
| NCT06409832 | RimegepAnt effectIvenesS and tolErability as Migraine Preventive Treatment | RECRUITING | Italy | <https://clinicaltrials.gov/study/NCT06409832> |
| NCT06735768 | Closed-loop RTMS for Short-term Migraine Prevention | RECRUITING | Austria | <https://clinicaltrials.gov/study/NCT06735768> |
| NCT06848166 | CHROnic Migraine Embolization | RECRUITING | Kyrgyzstan | <https://clinicaltrials.gov/study/NCT06848166> |
| NCT05814497 | Supraspinal Processing of Sensory Aspects of Pain | RECRUITING | United States | <https://clinicaltrials.gov/study/NCT05814497> |
| NCT05049057 | Treatment of Acute PTH With a CGRP Receptor mAb in Military Service Members and Civilians With mTBI | RECRUITING | United States | <https://clinicaltrials.gov/study/NCT05049057> |
| NCT05156398 | Efficacy and Safety Study of Rimegepant for the Preventative Treatment of Migraine in Pediatric Subjects | RECRUITING | United States, Canada, France, Italy, Japan, Poland, Spain | <https://clinicaltrials.gov/study/NCT05156398> |
| NCT05334927 | China HeadAche DIsorders RegiStry | RECRUITING | China | <https://clinicaltrials.gov/study/NCT05334927> |
| NCT05342493 | Specified Drug Use Survey on AJOVY Subcutaneous Injection for Long-term Use | RECRUITING | Japan | <https://clinicaltrials.gov/study/NCT05342493> |
| NCT07103694 | i-NEED: NEw migrainE Drugs Database | RECRUITING | Italy | <https://clinicaltrials.gov/study/NCT07103694> |
| NCT07163416 | (Italian Migraine Registry, I-GRAINE-NEW) | RECRUITING | Italy | <https://clinicaltrials.gov/study/NCT07163416> |
| NCT03404336 | Study on 30 Outpatients With Chronic Migraine Treated With Well-Being Therapy or With a Control Therapy | RECRUITING | Italy | <https://clinicaltrials.gov/study/NCT03404336> |
| ITMCTR2026002873 | Observation on the Clinical Efficacy of Huoxue Tongluo Tincture via Dynamic Temperature-Controlled Transdermal Delivery for the Treatment of Migraine | Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=ITMCTR2026002873> |
| ITMCTR2026002998 | Exploratory Study on the Traditional Chinese Medicine Syndrome Characteristics of Comorbid Chronic Migraine and Depression Disorder and the Intervention of Jieyu Zhitong Formula | Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=ITMCTR2026002998> |
| NCT07984886 | Efficacy and Safety-Tolerability of EP102 in Treatment of Migraine | Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=NCT07984886> |
| RBR-8yntk7b | The study of the efficacy of low-intensity electric current applied to the scalp of people with migraines. | Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=RBR-8yntk7b> |
| NCT07292090 | Yogabased Movements for Primary Headaches (Migraine and/or Cluster Headache) - YOURHEAD - a Pilot Study | ACTIVE_NOT_RECRUITING | Sweden | <https://clinicaltrials.gov/study/NCT07292090> |
| NCT07906262 | Efficacy of Rimegepant 75 mg for the Acute Treatment of Migraine: a Bayesian Individual Participant Data Meta-analysis Standardized to Defined Target Populations | ACTIVE_NOT_RECRUITING | United States | <https://clinicaltrials.gov/study/NCT07906262> |
| NCT07018700 | A Clinical Trial to Evaluate Efficacy and Safety of Xeomin® Injections for Preventing Episodic Migraine | ACTIVE_NOT_RECRUITING | United States, Austria, Canada, Czechia, Denmark, France, Germany, Italy, Poland, Slovakia, Spain, Switzerland, United Kingdom | <https://clinicaltrials.gov/study/NCT07018700> |
| NCT06554886 | A Study Investigating Peripheral Cryoneurolysis in Adults With Chronic Migraine | ACTIVE_NOT_RECRUITING | Norway | <https://clinicaltrials.gov/study/NCT06554886> |
| NCT05857761 | GAIN Symptoms: Post-traumatic Headache | ACTIVE_NOT_RECRUITING | Denmark | <https://clinicaltrials.gov/study/NCT05857761> |
| NCT06459648 | Study for Prevent Chronification Migraine Through Prediction of Response to Treatment With Anti-CGRP Antibodies | ACTIVE_NOT_RECRUITING | Spain | <https://clinicaltrials.gov/study/NCT06459648> |
| NCT04616326 | A Study of Galcanezumab (LY2951742) in Participants 12 to 17 Years of Age With Chronic Migraine | ACTIVE_NOT_RECRUITING | United States, Denmark, France, Germany, India, Italy, Japan, Mexico, Netherlands, Puerto Rico, Spain | <https://clinicaltrials.gov/study/NCT04616326> |
| NCT03432286 | A Study of Galcanezumab (LY2951742) in Participants 6 to 17 Years of Age With Episodic Migraine | ACTIVE_NOT_RECRUITING | United States, Denmark, Germany, India, Italy, Japan, Mexico, Netherlands, Puerto Rico, Spain | <https://clinicaltrials.gov/study/NCT03432286> |
| NCT01842763 | French Database of Occipital Nerves Stimulation in the Treatment of Refractory Chronic Headache Disorders | ACTIVE_NOT_RECRUITING | France | <https://clinicaltrials.gov/study/NCT01842763> |
| NCT07497854 | A Study to Learn About the Study Medicine NURTEC® ODT 75 mg After it is Released Into the Markets in Korea | NOT_YET_RECRUITING | — | <https://clinicaltrials.gov/study/NCT07497854> |
| NCT07772427 | Neuromodulation During the Prodrome to Prevent Disabling Migraine Attacks in Youth | NOT_YET_RECRUITING | Canada | <https://clinicaltrials.gov/study/NCT07772427> |
| NCT07963605 | A Long-term Trial of Bocunebart in Adults With Chronic Migraine Where All Participants Receive Bocunebart | NOT_YET_RECRUITING | — | <https://clinicaltrials.gov/study/NCT07963605> |
| NCT08000278 | Selective Activation of the Amylin Receptors in Migraine | NOT_YET_RECRUITING | Denmark | <https://clinicaltrials.gov/study/NCT08000278> |
| NCT07633522 | Fire Needling Plus Filiform Needling for Chronic Migraine With Comorbid Tension-Type Headache | NOT_YET_RECRUITING | China | <https://clinicaltrials.gov/study/NCT07633522> |
| NCT07655440 | Comparing Migraine Preventive Therapies vs. Anti-CGRP Therapies for Tinnitus in Patients With Migraine (COMPACT-PM) | NOT_YET_RECRUITING | — | <https://clinicaltrials.gov/study/NCT07655440> |
| NCT07691164 | Evolution of the Cognitive Profile and Quality of Life of Adult Patients Suffering From Severe Migraines Under Preventive Treatment | NOT_YET_RECRUITING | France | <https://clinicaltrials.gov/study/NCT07691164> |
| NCT07877493 | Psychological Support for Chronic Migraine Patients Treated With Anti-CGRP (Anti-Calcitonin Gene-Related Peptide ) Monoclonal Antibodies | NOT_YET_RECRUITING | France | <https://clinicaltrials.gov/study/NCT07877493> |
| NCT06692088 | "Longitudinal Analysis of Amylin Levels in Migraine Patients Undergoing an Anti- CGRP/CGRPr Treatment" | NOT_YET_RECRUITING | — | <https://clinicaltrials.gov/study/NCT06692088> |
| NCT07086274 | Individualized Location-based rTMS for Migraine Treatment: A Multicenter Clinical Study | NOT_YET_RECRUITING | China | <https://clinicaltrials.gov/study/NCT07086274> |
| NCT06432127 | Role of Ultrasound Guide Greater Occipital Nerve Block at Second Cervical Vertebra in Migraine Headache Prophylaxis | NOT_YET_RECRUITING | Thailand | <https://clinicaltrials.gov/study/NCT06432127> |
| NCT06834022 | Comparison of Neuromodulatory Treatment of Migraine Headache with Acupuncture and Transcranial Direct Current Stimulation | ENROLLING_BY_INVITATION | Slovenia | <https://clinicaltrials.gov/study/NCT06834022> |
| NCT02670161 | Quality Improvement and Practice Based Research in Neurology Using the EMR | ENROLLING_BY_INVITATION | United States | <https://clinicaltrials.gov/study/NCT02670161> |
| 2024-511101-28-00 | A multicentre, randomised, double-blind, placebo-controlled, dose escalation and dose finding phase II study to evaluate the safety and efficacy of IPN10200 in the prevention of episodic or chronic migraine in adults | Authorised | Germany, France, Czechia, Spain, Poland | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-511101-28-00> |
| 2024-519337-35-00 | Exploring Eptinezumab: Unveiling Peripheral and Central Mechanisms of Action and Searching for Biomarkers of Patient Response (EUPHORIA Study) | Authorised | Italy | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-519337-35-00> |
| 2024-519770-38-00 | Randomized Cross-Over Experimental Trial of Treatment with Sumatriptan vs. Rimegepant During Nitroglycerin (NTG)-Induced Headache in Patients with Episodic Migraine for the Determination of Molecular and Clinical Biomarkers (MAMBO II Study). | Authorised | Spain | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-519770-38-00> |
| 2025-521475-31-00 | Prestige 2- RimegePant in RElation to obeSiTy in miGainE | Authorised | Austria | <https://euclinicaltrials.eu/ctis-public/search?trial=2025-521475-31-00> |
| 2025-522448-41-00 | OmaMig Pilot: An open-label, phase IIa, single arm pilot study evaluating the potential clinical benefit and safety of omalizumab in adults with episodic migraine. | Authorised | Norway | <https://euclinicaltrials.eu/ctis-public/search?trial=2025-522448-41-00> |
| 2026-525295-25-00 | C4951085 - AN INTERVENTIONAL EFFICACY AND SAFETY, PHASE 3, DOUBLE-BLIND, RANDOMIZED, 2-ARM STUDY TO INVESTIGATE THE PREVENTION OF CHRONIC MIGRAINE WITH RIMEGEPANT COMPARED WITH PLACEBO IN PARTICIPANTS 18 YEARS OF AGE OR OLDER | Authorised | Poland, Italy, Germany, Spain | <https://euclinicaltrials.eu/ctis-public/search?trial=2026-525295-25-00> |
| 2026-525987-16-00 | The headache- and migraine-inducing effects of apremilast in women with migraine without aura | Authorised | Denmark | <https://euclinicaltrials.eu/ctis-public/search?trial=2026-525987-16-00> |
| 2023-505601-16-00 | C4951013 - AN INTERVENTIONAL, EFFICACY, AND SAFETY, PHASE 3 RANDOMIZED, DOUBLE-BLIND, PLACEBO-CONTROLLED STUDY WITH AN OPEN-LABEL EXTENSION TO INVESTIGATE RIMEGEPANT IN MIGRAINE PREVENTION IN ADOLESCENTS 12 TO LESS THAN 18 YEARS OF AGE WITH CHRONIC MIGRAINE | Authorised | Hungary, Italy, Spain, Czechia, Poland, Finland, Slovakia | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-505601-16-00> |
| 2024-512904-21-00 | A Phase 2, Randomised, Multicentre, Parallel-Group Treatment, Double-Blind Study to Investigate the Safety and Efficacy of Subcutaneous MEDI0618 in the Reduction of Migraine Headache Days Compared to Placebo in Adult Participants with Episodic Migraine | Authorised | Czechia, Poland, Netherlands, Italy, Hungary, Spain, Germany, Denmark | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-512904-21-00> |
| 2024-513597-22-00 | Comparison of the effectiveness of first-line preventive treatment of migraine in primary care: a pragmatic clinical trial [PREMI study] | Authorised | Spain | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-513597-22-00> |
| 2024-513836-28-00 | A Phase 3, Multicenter, 12-Week, Double Blind, Placebo-Controlled Study to Evaluate the Safety and Efficacy of Atogepant for the Preventive Treatment of Chronic Migraine in Pediatric Subjects 12 to 17 Years of Age | Authorised | Poland, Hungary, Italy, Netherlands, Denmark, Portugal | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-513836-28-00> |
| 2024-515682-34-00 | A Phase 3, randomized, double-blind, placebo-controlled, multicenter, clinical trial with extension period to evaluate the efficacy and safety of Xeomin® injections for the prevention of chronic migraine (MINT-C) | Authorised | Spain, Denmark, France, Germany, Slovakia, Austria, Italy, Poland, Czechia | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-515682-34-00> |
| 2024-515715-22-00 | A Phase 3, randomized, double-blind, placebo-controlled, multicenter, clinical trial with extension period to evaluate the efficacy and safety of Xeomin® injections for the prevention of episodic migraine (MINT-E) | Authorised | Italy, Austria, Poland, Germany, France, Spain, Slovakia, Denmark, Czechia | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-515715-22-00> |
| 2024-516044-25-00 | ASIC Channels and Migraine Disease - Proof-of-Concept Study on the Efficacy of Amiloride in Migraine Aura Prophylaxis | Authorised | France | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-516044-25-00> |
| 2024-517121-10-00 | C4951063: An interventional efficacy and safety, Phase 3, double-blind, parallel group study to investigate intermittent prevention of Menstrual Migraine with Rimegepant compared with placebo in women participants 18 to 45 years of age | Authorised | Netherlands, Italy, Poland, Denmark, Germany, Spain | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-517121-10-00> |
| 2024-517981-40-00 | A randomized placebo-controlled double-blind phase III two-arm study to investigate the reduction of Monthly Migraine Days (MMDs) over 12 weeks of treatment with combination of CGRP mAbs and onabotulinumtoxin A intramuscularly compared with CGRP mAbs and placebo in male and female participants with chronic migraine aged 18-70 years. | Authorised | Norway, Finland | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-517981-40-00> |
| 2025-522323-10-00 | Prevention and Treatment of Episodic migraine by Cabergoline Therapy (PROTECT) A randomized, placebo-controlled, double-blind, investigator-initiated trial | Authorised | Denmark | <https://euclinicaltrials.eu/ctis-public/search?trial=2025-522323-10-00> |
| 2024-517127-40-00 | (WHAT!) – RCT: Open-label randomized controlled trial for the effects of continuous daily use of ethinylestradiol/levonorgestrel (30/150 µg/day) compared with vitamin E (400 IU/day) in the treatment of menstrually-related migraine and perimenopausal migraine | Authorised | Netherlands | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-517127-40-00> |
| 2022-501099-24-00 | A Multicenter, Open-label, Extension Study to Evaluate the Long-term Safety and Tolerability of Atogepant in Pediatric Subjects 6 to 17 years of age with Migraine | Authorised | Belgium, Denmark, Italy, Netherlands, Poland, Spain, Hungary, France, Sweden, Romania, Portugal | <https://euclinicaltrials.eu/ctis-public/search?trial=2022-501099-24-00> |
| 2022-501100-94-00 | A Phase 3, Multicenter, 12-Week, Double Blind, Placebo-Controlled Study to Evaluate the Safety and Efficacy of Atogepant for the Preventive Treatment of Episodic Migraine in Pediatric Subjects 6 to 17 years of age | Authorised | Sweden, Hungary, Belgium, Denmark, Italy, France, Poland, Romania, Spain, Netherlands | <https://euclinicaltrials.eu/ctis-public/search?trial=2022-501100-94-00> |
| 2022-502917-27-00 | Longterm, openlabel (doseblinded), extension study of eptinezumab in children and adolescents with chronic or episodic migraine | Authorised | Italy, Portugal, Spain, Poland | <https://euclinicaltrials.eu/ctis-public/search?trial=2022-502917-27-00> |
| 2024-512382-13-00 | C4951009: A Phase 3, Randomized, Double-blind, Placebo-controlled Study to Evaluate the Efficacy and Safety of Rimegepant in Migraine Prevention in Children and Adolescents ≥ 6 to <18 years of age | Authorised | France, Italy, Spain, Poland | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-512382-13-00> |
| 2024-512744-32-00 | C4951003 - Phase 3, multicenter, open-label study to assess the long-term safety and tolerability of rimegepant for the acute treatment of migraine (with or without aura) in children and adolescents ≥ 6 to < 18 years of age | Authorised | Poland, Spain | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-512744-32-00> |
| 2023-505835-11-00 | I5Q-MC-CGAT:A Randomized, Double-Blind, Placebo-Controlled Study of Galcanezumab in Adolescent Patients 12 to 17 Years of Age with Chronic Migraine – the REBUILD-2 Study | Authorised | Denmark, Spain, France, Netherlands, Italy | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-505835-11-00> |
| 2023-504930-23-00 | A Phase 3, Randomized, Double-blind, Placebo-controlled, Parallel-group Study to Evaluate the Efficacy and Safety of Erenumab in Children (6 to < 12 Years) and Adolescents (12 to < 18 Years) With Episodic Migraine (OASIS PEDIATRIC [EM]) | Authorised | Germany, Portugal, Italy, Belgium, Spain, Hungary, Poland | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-504930-23-00> |

<details>
<summary>Autres nouveaux essais (163 : terminés, arrêtés, inconnus, retirés, suspendus, non autorisés ou sans recrutement)</summary>

| Identifiant | Titre | Statut | Pays | Lien |
| --- | --- | --- | --- | --- |
| NCT05523310 | Observational Study to Assess Migraine Prediction Tool | SUSPENDED | United States | <https://clinicaltrials.gov/study/NCT05523310> |
| 2023-504690-21-00 | Oxytocine and migraine | Ended | Netherlands | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-504690-21-00> |
| 2025-525125-12-00 | A Study to Compare the Blood Levels of Two Dosage Formulations of the Study Medicine in Healthy Adults | Ended | Belgium | <https://euclinicaltrials.eu/ctis-public/search?trial=2025-525125-12-00> |
| 2026-525521-20-00 | The headache- and migraine-inducing effects of pitolisant in women with migraine without aura | Ended | Denmark | <https://euclinicaltrials.eu/ctis-public/search?trial=2026-525521-20-00> |
| CTRI/2026/11/121588 | A study of the Individualised Homoeopathic treatment for migraine without aura in adults aged 20 to 40 years. | Not Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=CTRI/2026/11/121588> |
| CTRI/2026/11/121934 | Yogic colon cleansing on Migraine | Not Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=CTRI/2026/11/121934> |
| CTRI/2026/12/122146 | A Study On The Effect Of Stopping Toothpaste In Persons With Migraine | Not Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=CTRI/2026/12/122146> |
| CTRI/2026/12/122427 | A Clinical study to evaluate Homoeopathic treatment for Migraine Without Aura in adult using the MIDAS Questionnaire | Not Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=CTRI/2026/12/122427> |
| CTRI/2026/12/122457 | A study of kent repertory in management of migraine in patients aged 14 to 60 years of age. | Not Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=CTRI/2026/12/122457> |
| ChiCTR2600138121 | Brain Imaging Features of Pain Pathways in Patients with Migraine without Aura and the Mechanisms of Aerobic Exercise Intervention | Not Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=ChiCTR2600138121> |
| ChiCTR2600138535 | Efficacy and Safety of Crisugabalin Besilate Capsules for the Prophylactic Treatment of Episodic Migraine in Adults: A Prospective, Randomized, Double-Blind, Placebo-Controlled Study | Not Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=ChiCTR2600138535> |
| ITMCTR2026002982 | A randomized study comparing Sanpian decoction granules with flunarizine for preventing migraine attacks | Not Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=ITMCTR2026002982> |
| JPRN-UMIN000063686 | Preemptive treatment of migraine attacks using rimegepant during the prodrome | Not Recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=JPRN-UMIN000063686> |
| NCT07395908 | The Effect of Interventional Procedures on Serum CGRP and PACAP-38 Levels in Chronic Migraine | COMPLETED | Turkey (Türkiye) | <https://clinicaltrials.gov/study/NCT07395908> |
| NCT07425041 | Effectiveness of Manual Lymphatic Drainage in the Physiotherapeutic Treatment of Migraine | COMPLETED | Spain | <https://clinicaltrials.gov/study/NCT07425041> |
| NCT07487701 | Migraine Prevention With the Remote Electrical Neuromodulation (REN) Wearable: A Real-world Evidence Study | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT07487701> |
| NCT07594769 | A Study to Compare the Blood Levels of Two Dosage Formulations of the Study Medicine in Healthy Adults | COMPLETED | Belgium | <https://clinicaltrials.gov/study/NCT07594769> |
| NCT07598045 | Effect of Anti-IL-6 Treatments on Migraine in Patients Treated With Anti-IL-6 Therapy for a Rheumatic Disease | COMPLETED | France | <https://clinicaltrials.gov/study/NCT07598045> |
| NCT07940686 | Evaluating Posterior Nasal Nerve Neurolysis for Migraine Relief | Not recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=NCT07940686> |
| NCT07976566 | Effect of a Low FODMAP Diet in Adolescents With Functional Abdominal Pain Disorders | COMPLETED | Mexico | <https://clinicaltrials.gov/study/NCT07976566> |
| NCT07981649 | Study To Assess Oral Atogepant Effectiveness for Migraine Prevention in Participants in Japan (CORNERSTONE-J) | Not recruiting | — | <https://trialsearch.who.int/Trial2.aspx?TrialID=NCT07981649> |
| 2024-512946-41-00 | A Phase 3, Multicenter, Randomized, Double-blind, Placebo-Controlled Study with an Open-Label Extension to Evaluate the Efficacy, Safety, and Tolerability of Atogepant for the Preventive Treatment of Menstrual Migraine​ ​ | Ended | Portugal, Poland, Italy, Hungary, Czechia, Germany, Spain | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-512946-41-00> |
| 2024-513359-34-00 | The rimegePant in RElation to obeSiTy in mIGrainE study | Ended | Netherlands | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-513359-34-00> |
| 2025-521520-29-00 | The headache-inducing effects of cilostazol in men and women with migraine without aura | Ended | Denmark | <https://euclinicaltrials.eu/ctis-public/search?trial=2025-521520-29-00> |
| NCT06899074 | Omega-3 Supplementation for Pediatric Migraine | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT06899074> |
| NCT07227194 | Machine Learning Assessment of Next-Day Migraine Likelihood | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT07227194> |
| NCT07279623 | Intra-Nasal Mechanical Stimulation (INMEST) as a Potential Preventative Treatment for Migraine | COMPLETED | Sweden | <https://clinicaltrials.gov/study/NCT07279623> |
| NCT07403175 | Synergistic Impact of Postural Correction Interventions and Sustained Natural Apophyseal Glides in Migraine | COMPLETED | Pakistan | <https://clinicaltrials.gov/study/NCT07403175> |
| NCT07850622 | High-Intensity Interval Training and Progressive Muscle Relaxation as a Movement-Based Group Intervention for the Non-Pharmacological Prevention of Adolescent Migraine | COMPLETED | Austria | <https://clinicaltrials.gov/study/NCT07850622> |
| 2022-501172-25-00 | A Randomized, Double-blind, Parallel-group, Active Controlled Trial with Open-label Safety Extension to Evaluate the Tolerability, Safety, and Efficacy of Atogepant versus Topiramate in Subjects Requiring Preventive Treatment of Migraine (TEMPLE) | Ended | Belgium, Austria, Poland, Czechia, Italy, Germany, Hungary, France, Portugal | <https://euclinicaltrials.eu/ctis-public/search?trial=2022-501172-25-00> |
| 2023-504827-17-00 | A Phase III, Randomised, Double-blind, Placebo-controlled, Multicenter, Parallel-group Study with Extension Phase to Evaluate the Efficacy and Safety of Dysport for the Prevention of Chronic Migraine in Adult Participants | Ended | Italy, Poland, Spain, Czechia, Germany | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-504827-17-00> |
| 2023-504839-40-00 | A Phase III, Randomised, Double-blind, Placebo-controlled, Multicenter, Parallel-group Study with Extension Phase to Evaluate the Efficacy and Safety of Dysport for the Prevention of Episodic Migraine in Adult Participants | Ended | Czechia, Poland, France, Germany, Spain | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-504839-40-00> |
| 2023-506029-12-00 | Randomized, Double-Blind, Placebo-Controlled, Multiple-Attack Study with an Open-Label Extension to Evaluate the Efficacy, Safety, Tolerability, and the Consistency of Effect of Atogepant for the Acute Treatment of Migraine (ECLIPSE) | Ended | Spain, Germany, Poland, Czechia, Belgium, Slovakia, Hungary, Italy, Sweden, Portugal | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-506029-12-00> |
| 2023-508821-28-00 | Interventional, randomized, double-blind, parallel-group, placebo-controlled, dose-finding trial of Lu AG09222 for the prevention of migraine in participants with episodic and chronic migraine. Lundbeck trial no: 20297A | Ended | Hungary, Lithuania, Slovakia, Romania, Czechia, Poland, Denmark, Germany, Bulgaria, France, Spain | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-508821-28-00> |
| 2024-512014-17-02 | The headache-inducing effects of sildenafil in men and women with episodic migraine without aura. | Ended | Denmark | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-512014-17-02> |
| NCT05576467 | Treatment for Migraine and Mood | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT05576467> |
| NCT06018025 | NDPH Biomarker Study in Children and Adolescents | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT06018025> |
| NCT06136442 | Atogepant in Real Life in Italy (GIANT) | UNKNOWN | — | <https://clinicaltrials.gov/study/NCT06136442> |
| NCT06267924 | SENSE-VM: Safety and Effectiveness of a Novel Medical Device for Symptom Ease in Vestibular Migraines | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT06267924> |
| NCT06532357 | A Study to Learn About the Benefit of Rimegepant Versus Triptans in Migraine Buddy App Users. | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT06532357> |
| NCT06680206 | Comparison of Patient-reported Outcomes for Rimegepant and Triptans in the 2023 US National Health and Wellness Survey | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT06680206> |
| NCT06894121 | Comparing Unilateral and Bilateral Proximal GONPRF in Migraine Treatment | COMPLETED | Turkey (Türkiye) | <https://clinicaltrials.gov/study/NCT06894121> |
| NCT07145242 | Short-Term Effects of Acupuncture on Balance, and Quality of Life in Women With Migraine: A Pilot Study | COMPLETED | Lithuania | <https://clinicaltrials.gov/study/NCT07145242> |
| NCT07699549 | Long-term Atogepant in Real-world Practice | COMPLETED | Spain | <https://clinicaltrials.gov/study/NCT07699549> |
| 2022-502176-23-00 | A multicentre, triple blind, placebo controlled, parallel group study of atorvastatin in episodic migraine (StatinMigEpisodic) | Not authorised | Norway | <https://euclinicaltrials.eu/ctis-public/search?trial=2022-502176-23-00> |
| 2024-513269-37-00 | C4951004 - BHV3000-406: A Phase 4, Randomized, Double-blind Placebo Controlled, Efficacy and Tolerability Trial of Rimegepant for the Acute Treatment of Migraine in Adults Unsuitable for Triptan Use | Ended | Finland, Germany, Sweden, Austria, Belgium, France, Poland, Denmark, Italy, Spain | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-513269-37-00> |
| 2024-513270-21-00 | C4951012 - BHV3000-407: A Phase 4, Randomized, Double-blind, Placebo controlled Study to Evaluate the Efficacy and Tolerability of Rimegepant for the Prevention of Migraine in Adults with a History of Inadequate Response to Oral Preventive Medications | Ended | Belgium, Germany, Sweden, Austria, Denmark, Finland, Spain, Poland, Italy | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-513270-21-00> |
| NCT04580238 | Onabotulinum Toxin A (Botox) for the Treatment of Persistent Post-Stroke and Vascular Headache | WITHDRAWN | Canada | <https://clinicaltrials.gov/study/NCT04580238> |
| NCT05750446 | Effect of Riocigaut on Migraine Attack Induction in People With Migraine | COMPLETED | Denmark | <https://clinicaltrials.gov/study/NCT05750446> |
| NCT05804812 | The Effect of Laughter Therapy in Women | COMPLETED | Turkey (Türkiye) | <https://clinicaltrials.gov/study/NCT05804812> |
| NCT05861427 | Study of Oral Atogepant Tablets to Assess Change in Disease Activity in Adult Japanese Participants With Episodic Migraine | COMPLETED | Japan | <https://clinicaltrials.gov/study/NCT05861427> |
| NCT05947123 | Real-life Study of the Efficacy of Management of Migraine Patients After Failure of 2 Prophylactic Treatments | COMPLETED | France | <https://clinicaltrials.gov/study/NCT05947123> |
| NCT06138171 | Personality, Defences, Central Sensitization, and Trauma in Women With Chronic Migraine, Fibromyalgia, and Vulvodynia | COMPLETED | Italy | <https://clinicaltrials.gov/study/NCT06138171> |
| NCT06562413 | Searching for Novel Biological Phenotypes in Migraine Patients Resistant to Treatments | UNKNOWN | Italy | <https://clinicaltrials.gov/study/NCT06562413> |
| 2024-510729-24-00 | Interventional, randomized, double-blind, parallel-group, placebo-controlled study of add-on eptinezumab treatment to brief education intervention, for the preventive treatment of migraine in patients with a dual diagnosis of migraine and Medication Overuse Headache. | Ended | Netherlands, Norway, Germany, Italy, Spain, Denmark, Sweden, France | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-510729-24-00> |
| 2024-517079-19-00 | MR-Spectroscopy: Investigating neurochemical changes in brain metabolism in migraineurs before and after CGRP-Antibody treatment – a randomized, controlled, open-label trial. | Ended | Austria | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-517079-19-00> |
| NCT05232942 | Monoclonal Antibody Duration of REsponse in MIgraine After Treatment Interruption | UNKNOWN | Spain | <https://clinicaltrials.gov/study/NCT05232942> |
| NCT05284019 | Real World Effectiveness of Eptinezumab in Participants With Migraine | TERMINATED | United States | <https://clinicaltrials.gov/study/NCT05284019> |
| NCT05452239 | A Study of Eptinezumab in Participants With Migraine and Medication Overuse Headache | COMPLETED | United States, Australia, Denmark, France, Georgia, Germany, Italy, Netherlands, Norway, Spain, Sweden | <https://clinicaltrials.gov/study/NCT05452239> |
| NCT05452330 | The Effect of Two Different Massages on Migraine | COMPLETED | Turkey (Türkiye) | <https://clinicaltrials.gov/study/NCT05452330> |
| NCT05509400 | Efficacy and Tolerability of Rimegepant for the Acute Treatment of Migraine in Adults Unsuitable for Triptan Use | COMPLETED | United States, Australia, Austria, Belgium, Canada, Denmark, Finland, France, Germany, Italy, Mexico, Poland, Spain, Sweden, United Kingdom | <https://clinicaltrials.gov/study/NCT05509400> |
| NCT05518123 | Efficacy and Tolerability of Rimegepant for the Prevention of Migraine in Adults With History of Inadequate Response to Oral Preventive Medications | COMPLETED | United States, Australia, Austria, Belgium, Canada, Denmark, Finland, Germany, Italy, Mexico, Poland, Spain, Sweden, United Kingdom | <https://clinicaltrials.gov/study/NCT05518123> |
| NCT05883319 | The Effect Of Cervical Mobilization And Clinical Pilates in Cervicogenic Headache | COMPLETED | Turkey (Türkiye) | <https://clinicaltrials.gov/study/NCT05883319> |
| NCT06192173 | Patent Foramen Ovale Closure in Migraine | COMPLETED | China | <https://clinicaltrials.gov/study/NCT06192173> |
| 2023-505836-36-00 | I5Q-MC-CGAS: A Randomized, Double-Blind, Placebo-Controlled Study of Galcanezumab in Patients 6 to 17 Years of Age with Episodic Migraine – the REBUILD-1 Study | Ended | Denmark, Spain, Italy, Netherlands | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-505836-36-00> |
| 2023-507096-21-00 | A Phase 3, Multicenter, Open-Label 156-Week Extension Study To Evaluate The Long-Term Safety And Tolerability Of Oral Atogepant For The Prevention Of Migraine In Participants With Chronic Or Episodic Migraine | Ended | Spain, Denmark, Germany, Hungary, France, Netherlands, Czechia, Italy, Poland | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-507096-21-00> |
| 2023-510183-12-00 | Interventional, randomized, double-blind, parallel-group, placebo-controlled study to evaluate efficacy and safety of eptinezumab for the preventive treatment of migraine | Ended | Poland, Slovakia, Spain | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-510183-12-00> |
| NCT04726592 | Efficacy of CLORazepate for the Treatment of MIGraine Attack in the Emergency Room | TERMINATED | France | <https://clinicaltrials.gov/study/NCT04726592> |
| NCT04796766 | Human Electrophysiological Model to Quantify the CGRP-related Axon Reflex of Trigeminal Afferents | UNKNOWN | Germany | <https://clinicaltrials.gov/study/NCT04796766> |
| NCT04829747 | Study to Assess Adverse Events (AEs) When Oral Atogepant Tablet is Given to Adult Chinese Participants Who Completed Study 3101-303-002 to Prevent Chronic Migraine | COMPLETED | China | <https://clinicaltrials.gov/study/NCT04829747> |
| NCT04845152 | Migraine in Electrohypersensitive Patients | COMPLETED | France | <https://clinicaltrials.gov/study/NCT04845152> |
| NCT05001399 | Feasibility of Using Holographic Memory Resolution® (HMR) in Patients/Clients With Pain | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT05001399> |
| NCT05085483 | Ketone for Migraine Prevention | COMPLETED | Canada | <https://clinicaltrials.gov/study/NCT05085483> |
| NCT05087420 | Migraine in Poland - a Web-based Cross-sectional Survey | COMPLETED | Poland | <https://clinicaltrials.gov/study/NCT05087420> |
| NCT05133323 | A Study With Lu AG09222 in Adults With Migraine Who Have Not Been Helped by Prior Preventive Treatments | COMPLETED | United States, Czechia, Denmark, Georgia, Poland, Slovakia | <https://clinicaltrials.gov/study/NCT05133323> |
| 2023-506253-38-00 | H8H-MC-LAHV: Pediatric Options for Migraine Relief: A Randomized, Double-Blind, Placebo-Controlled Study of Lasmiditan for Acute Treatment of Migraine: PIONEER-PEDS1 | Ended | Netherlands, Germany, Spain, Belgium, Romania, Italy, France | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-506253-38-00> |
| 2024-512837-34-00 | A Multicenter, Open-Label Study Evaluating the Long-Term Safety, Tolerability, and Efficacy of Monthly Subcutaneous Administration of Fremanezumab for the Preventive Treatment of Episodic and Chronic Migraine in Pediatric Patients 6 to 17 Years of Age | Ended | Finland, Spain, Italy, Germany, Netherlands, Poland | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-512837-34-00> |
| NCT04252742 | Erenumab - Comprehensive Assessment of Efficacy in (High-Frequency) Episodic Migraine | COMPLETED | United States, Bulgaria, Czechia, Hungary, Italy, Poland, Portugal, Romania, Spain | <https://clinicaltrials.gov/study/NCT04252742> |
| NCT04271202 | Novel Insight Into Migraine Pathophysiolgy and Galcanezumab Mechanisms of Action | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT04271202> |
| NCT04396236 | A Study of Lasmiditan (LY573144) Treatment in Children Aged 6 to 17 With Migraine | TERMINATED | United States, Belgium, Canada, France, Germany, India, Italy, Japan, Mexico, Netherlands, Puerto Rico, Romania, Russia, Spain, United Kingdom | <https://clinicaltrials.gov/study/NCT04396236> |
| NCT04396574 | A 12-Month Study of Lasmiditan (LY573144) Treatment in Children Aged 6 to 17 With Migraine | TERMINATED | United States, Belgium, Canada, France, Germany, India, Italy, Japan, Mexico, Netherlands, Puerto Rico, Romania, Russia, Spain, United Kingdom | <https://clinicaltrials.gov/study/NCT04396574> |
| NCT04492020 | Study to Evaluate Oral Ubrogepant in the Acute Treatment of Migraine During the Prodrome in Adult Participants | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT04492020> |
| NCT04568252 | Migraine STImulation Crisis of Migraine | COMPLETED | France | <https://clinicaltrials.gov/study/NCT04568252> |
| NCT05780580 | Prescription of Triptans in the Grand Est Region, France | COMPLETED | France | <https://clinicaltrials.gov/study/NCT05780580> |
| 2023-504928-26-00 | A Phase 3, Randomized, Double-blind, Placebo-controlled, Parallel-group Study to Evaluate the Efficacy and Safety of Erenumab in Children (6 to < 12 Years) and Adolescents (12 to < 18 Years) With Chronic Migraine (OASIS PEDIATRIC [CM]) | Ended | Italy, Germany, Hungary, Poland, Belgium | <https://euclinicaltrials.eu/ctis-public/search?trial=2023-504928-26-00> |
| 2024-515165-34-00 | MiBlock - Botulinum toxin type A blockade of the sphenopalatine ganglion in treatment-refractory chronic migraine | Ended | Norway | <https://euclinicaltrials.eu/ctis-public/search?trial=2024-515165-34-00> |
| NCT03556722 | Transcranial Magnetic Stimulation in Episodic Migraine (Magnet-EM) | COMPLETED | Malaysia | <https://clinicaltrials.gov/study/NCT03556722> |
| NCT03670810 | A Study of Lasmiditan (LY573144) Over Four Migraine Attacks | COMPLETED | United States, Austria, Belgium, China, Czechia, Denmark, France, Germany, Hungary, India, Italy, Mexico, Netherlands, Russia, Spain, Switzerland, United Kingdom | <https://clinicaltrials.gov/study/NCT03670810> |
| NCT03812224 | A Controlled Trial of Erenumab in Migraine Prevention | COMPLETED | Japan | <https://clinicaltrials.gov/study/NCT03812224> |
| NCT03821584 | Brain Perfusion Assessment in the Acute Phase of Migraine Aura | TERMINATED | France | <https://clinicaltrials.gov/study/NCT03821584> |
| NCT03828539 | Head-to-head Study of Erenumab Against Topiramate in Patients With Episodic and Chronic Migraine | COMPLETED | Germany | <https://clinicaltrials.gov/study/NCT03828539> |
| NCT03927144 | Study of Sustained Benefit of AMG334 in Adult Episodic Migraine Patients | COMPLETED | United States, Argentina, Austria, Belgium, Czechia, Finland, France, Germany, Greece, Ireland, Israel, Italy, Netherlands, Poland, Portugal, Slovakia, Spain, United Kingdom | <https://clinicaltrials.gov/study/NCT03927144> |
| NCT03971071 | A Study to Evaluate the Efficacy and Safety of Erenumab in Adults With Medication Overuse Headache | COMPLETED | United States, Australia, Austria, Czechia, Finland, France, Hungary, Italy, Poland, Portugal, Spain, United Kingdom | <https://clinicaltrials.gov/study/NCT03971071> |
| NCT03989817 | The Effects of a Long-lasting Infusion of Vasoactive Intestinal Peptide (VIP) on Headache, Cranial Hemodynamic and Autonomic Symptoms in Healthy Volunteers | COMPLETED | Denmark | <https://clinicaltrials.gov/study/NCT03989817> |
| NCT04064814 | Evaluation of Efficacy and Safety of add-on Alpha-lipoic Acid on Migraine Prophylaxis in Adolescent Population | COMPLETED | India | <https://clinicaltrials.gov/study/NCT04064814> |
| NCT04084314 | Assessment of Prolonged Safety and tOLerability of in Migraine Patients in a Long-term OpeN-label Study | COMPLETED | Germany | <https://clinicaltrials.gov/study/NCT04084314> |
| NCT04106505 | Efficacy of a Novel App-based Migraine Treatment Platform - a Pilot Study | TERMINATED | Norway | <https://clinicaltrials.gov/study/NCT04106505> |
| NCT04169646 | Prevention and Intervention of Neck Pain in Swiss Office-Workers | COMPLETED | Switzerland | <https://clinicaltrials.gov/study/NCT04169646> |
| NCT04906603 | Theta Burst Stimulation for Headaches After Traumatic Brain Injury | UNKNOWN | United States | <https://clinicaltrials.gov/study/NCT04906603> |
| NCT05967442 | Magnesium Versus Prochlorperazine Versus Metoclopramide for Migraines | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT05967442> |
| NCT03007420 | A Prospective Controlled Treatment Trial for Post-Traumatic Headaches | TERMINATED | United States | <https://clinicaltrials.gov/study/NCT03007420> |
| NCT03701477 | Trans-diagnostic Cognitive-behavioral Therapy for Treatment of Migraine | COMPLETED | Iran | <https://clinicaltrials.gov/study/NCT03701477> |
| NCT05442008 | Predictive Role of MIDAS Reduction at 3 Months for Erenumab Treatment | COMPLETED | Italy | <https://clinicaltrials.gov/study/NCT05442008> |
| NCT05646160 | Effects of MTRPs Therapy in Migraine. | UNKNOWN | Poland | <https://clinicaltrials.gov/study/NCT05646160> |
| NCT02473692 | Facilitating Migraine Medication Adherence and Optimizing Medication Use | WITHDRAWN | — | <https://clinicaltrials.gov/study/NCT02473692> |
| NCT03036761 | Interest of Auriculotherapy in Prophylaxis of Migraine and Headache in Patients With Migraines | COMPLETED | France | <https://clinicaltrials.gov/study/NCT03036761> |
| NCT03150797 | Melatonin for Adolescent Migraine Prevention Study | TERMINATED | United States | <https://clinicaltrials.gov/study/NCT03150797> |
| NCT03155360 | Infants Colics : Towards a Migrainous Origin ? | UNKNOWN | France | <https://clinicaltrials.gov/study/NCT03155360> |
| NCT03159000 | A Research Study of Greater Occipital Nerve Block as a Treatment for Acute Migraine Attacks | WITHDRAWN | United States | <https://clinicaltrials.gov/study/NCT03159000> |
| NCT03190044 | Magnesium, Partenium, Andrographis, Co-enzyme Q10 and Riboflavin (PACR) in Migraine Prophylaxis | UNKNOWN | Italy | <https://clinicaltrials.gov/study/NCT03190044> |
| NCT03238781 | Study to Evaluate the Efficacy and Safety of AMG 301 in Migraine Prevention | COMPLETED | United States, Austria, Canada, Czechia, Denmark, Finland, Germany, Sweden | <https://clinicaltrials.gov/study/NCT03238781> |
| NCT03303079 | Efficacy and Safety of Subcutaneous Administration of TEV-48125 for the Preventive Treatment of Chronic Migraine | COMPLETED | Japan | <https://clinicaltrials.gov/study/NCT03303079> |
| NCT03499392 | Primary Headache and Psychological Factors, Mental Functioning and Attachment Modalities. | UNKNOWN | France | <https://clinicaltrials.gov/study/NCT03499392> |
| NCT04636359 | Study the Effect of Acupuncture on Migraine Patient Without Aura Via Functional Magnetic Resonance Imaging. | COMPLETED | China | <https://clinicaltrials.gov/study/NCT04636359> |
| NCT02630459 | A Safety and Efficacy Study to Evaluate AMG 334 in Migraine Prevention | COMPLETED | Japan | <https://clinicaltrials.gov/study/NCT02630459> |
| NCT02794441 | Oral Dexamethasone for the Treatment of Acute Migraine Recurrence in the Pediatric Emergency Department | COMPLETED | Canada | <https://clinicaltrials.gov/study/NCT02794441> |
| NCT02993289 | Is Detoxification Needed in Medication-overuse Headache? | UNKNOWN | Denmark | <https://clinicaltrials.gov/study/NCT02993289> |
| NCT02344316 | Bringing Relief to Adolescents Naturally Using Melatonin for Migraine | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT02344316> |
| NCT02440997 | A Preliminary Investigation of the Efficacy of Aromatherapy in Reducing Discomfort in Youth With Chronic Headache | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT02440997> |
| NCT02468622 | Transcriptomic and Biochemical Changes During a Migraine Attack | COMPLETED | Denmark | <https://clinicaltrials.gov/study/NCT02468622> |
| NCT02609945 | Safety and Pharmacokinetics (PK) Study of Single Ascending Doses of CVT-427 (Zolmitriptan Inhalation Powder) In Healthy Adults | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT02609945> |
| NCT02614261 | Evaluation of Galcanezumab in the Prevention of Chronic Migraine | COMPLETED | United States, Argentina, Canada, Czechia, Germany, Israel, Italy, Mexico, Netherlands, Puerto Rico, Spain, Taiwan, United Kingdom | <https://clinicaltrials.gov/study/NCT02614261> |
| NCT02838537 | TRiptan Use and Serious Vascular Events in Elderly Over 65 Years | UNKNOWN | France | <https://clinicaltrials.gov/study/NCT02838537> |
| NCT02901756 | A Combination of Coenzyme Q10, Feverfew and Magnesium for Migraine Prophylaxis : a Prospective Observational Study | COMPLETED | — | <https://clinicaltrials.gov/study/NCT02901756> |
| NCT02101892 | Prediction of Migraine Prevention Efficacy Based on Individual's Pain Modulation | COMPLETED | Israel | <https://clinicaltrials.gov/study/NCT02101892> |
| NCT02133209 | MRI Outcomes of Mindfulness Meditation for Migraine | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT02133209> |
| NCT02163993 | A Study of Galcanezumab (LY2951742) in Participants With Migraine Headache | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT02163993> |
| NCT02236442 | Protocol to Ease Acute Cephalalgia in Emergency-department | COMPLETED | France | <https://clinicaltrials.gov/study/NCT02236442> |
| NCT01389193 | Ibudilast in the Treatment of Patients With Chronic Migraine. | COMPLETED | Australia | <https://clinicaltrials.gov/study/NCT01389193> |
| NCT01813591 | A Two-Arm Study Evaluation H.P. Acthar Injection Gel in Treatment of Chronic Migraines | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT01813591> |
| NCT01825941 | Diphenhydramine for Acute Migraine | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT01825941> |
| NCT01667250 | Non-Invasive Neurostimulation for the Prevention of Chronic Migraine | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT01667250> |
| NCT01686581 | An Observational Study of BOTOX® as Headache Prophylaxis for Chronic Migraine | COMPLETED | Germany, Italy, Norway, Russia, Spain, Sweden, United Kingdom | <https://clinicaltrials.gov/study/NCT01686581> |
| NCT01695460 | A Randomized, Parallel, Double-blind, Placebo-controlled Study of Vitamin D as Prophylactic Treatment for Migraine | COMPLETED | Denmark | <https://clinicaltrials.gov/study/NCT01695460> |
| NCT01421277 | Study of Treatment Used for Migraine Headaches (MK-0974-076) | TERMINATED | — | <https://clinicaltrials.gov/study/NCT01421277> |
| NCT01445067 | Study to Evaluate the PK of BMS-927711 in Patient With Migraine During Acute Migraine and Non-migraine Condition | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT01445067> |
| NCT01501045 | Effect of Transmagnetic Stimulation on Conditioned Pain Modulation (CPM) | COMPLETED | Israel | <https://clinicaltrials.gov/study/NCT01501045> |
| NCT01381497 | Impact of Migraine on Work Productivity in Patients Treated With a Combination Product Containing Sumatriptan and Naproxen Sodium or Triptan Monotherapy | COMPLETED | — | <https://clinicaltrials.gov/study/NCT01381497> |
| NCT00833209 | Orbitofrontal Cortex (OFC) Influence on Addictive Medication Overuse Headache (MOH) Deriving From Migraine | COMPLETED | France | <https://clinicaltrials.gov/study/NCT00833209> |
| NCT00837044 | Treximet in Acute Migraine Headache: Assessing Cognitive Function | UNKNOWN | United States | <https://clinicaltrials.gov/study/NCT00837044> |
| NCT00883051 | Dose-ranging Study of Oral COL-144 in Acute Migraine Treatment | COMPLETED | Belgium, Finland, France, Germany, Spain | <https://clinicaltrials.gov/study/NCT00883051> |
| NCT01010711 | Influence of a Dietary Supplement as Treatment of Migraine in Children and Adolescents | UNKNOWN | Germany | <https://clinicaltrials.gov/study/NCT01010711> |
| NCT01916395 | Comparison of Treximet & Imitrex as They Affect the Levels of Inflammatory Markers When the Patient is Actively Having a Migraine Headache | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT01916395> |
| NCT00751803 | BI 44370 TA in Acute Migraine Attack | COMPLETED | Belgium, El Salvador, France, Germany, Italy, Netherlands, Spain, Sweden, United Kingdom | <https://clinicaltrials.gov/study/NCT00751803> |
| NCT00758836 | A Study to Test the Safety and Effectiveness of MK-0974 (Telcagepant) Co-administered With Ibuprofen or Acetaminophen in Patients With Migraines With or Without Aura (MK-0974-046) | COMPLETED | — | <https://clinicaltrials.gov/study/NCT00758836> |
| NCT00772031 | NINDS CRC Chronic Migraine Treatment Trial | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT00772031> |
| NCT01496950 | Double-blind Randomized Clinical Trial of Transcranial Magnetic Stimulation in Chronic Migraine | COMPLETED | Brazil | <https://clinicaltrials.gov/study/NCT01496950> |
| NCT00432237 | Safety and Efficacy Study of MK0974 in the Acute Migraine (0974-016) | COMPLETED | — | <https://clinicaltrials.gov/study/NCT00432237> |
| NCT00471861 | Inflammatory Markers in Patients With Active Migraine Headaches | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT00471861> |
| NCT00534560 | Dose Ranging Study of the Efficacy and Tolerability of Tonabersat in the Prophylaxis of Migraine Headache | COMPLETED | — | <https://clinicaltrials.gov/study/NCT00534560> |
| NCT00562289 | Patent Foramen Ovale Closure or Anticoagulants Versus Antiplatelet Therapy to Prevent Stroke Recurrence | COMPLETED | France | <https://clinicaltrials.gov/study/NCT00562289> |
| NCT01799590 | Continuous Treatment Study of Topiramate in Migraine Participants | COMPLETED | Japan | <https://clinicaltrials.gov/study/NCT01799590> |
| NCT00168428 | A Study Using Botulinum Toxin Type A as Headache Prophylaxis for Migraine Patients With Frequent Headaches | COMPLETED | United States, Canada, Croatia, Germany, Switzerland, United Kingdom | <https://clinicaltrials.gov/study/NCT00168428> |
| NCT00335296 | PFx Closure System in Subjects With Cryptogenic Stroke,Transient Ischemic Attack,Migraine or Decompression Illness(PFO) | SUSPENDED | Belgium, France, Germany | <https://clinicaltrials.gov/study/NCT00335296> |
| NCT00665236 | Craniosacral Therapy in Migraine: A Feasibility Study | COMPLETED | United States | <https://clinicaltrials.gov/study/NCT00665236> |
| NCT01060111 | An Efficacy and Tolerability Study of Topiramate in Participants With Migraine | COMPLETED | South Korea | <https://clinicaltrials.gov/study/NCT01060111> |
| NCT00242866 | Use Of GW274150 In The Prophylactic Treatment Of Migraine | COMPLETED | Belgium, Denmark, Finland, France, Germany, Italy, Netherlands, Norway, Spain | <https://clinicaltrials.gov/study/NCT00242866> |
| NCT00297336 | An Observational Study Evaluating the Safety of Topiramate for the Prevention of Migraine | COMPLETED | — | <https://clinicaltrials.gov/study/NCT00297336> |
| NCT00637286 | ZAP, US. Zomig for Appropriate for Primary Care | COMPLETED | — | <https://clinicaltrials.gov/study/NCT00637286> |
| NCT00135122 | Prednisolone in the Treatment of Withdrawal Headache in Probable Medication Overuse Headache | COMPLETED | Norway | <https://clinicaltrials.gov/study/NCT00135122> |
| NCT00210912 | A Study of the Effectiveness and Safety of Topiramate Versus Placebo for Preventing Chronic Migraine Headaches | COMPLETED | — | <https://clinicaltrials.gov/study/NCT00210912> |
| NCT00216619 | The Prolonged Use of Topiramate for Preventing Migraine Headaches | COMPLETED | Austria, Belgium, Bulgaria, Czechia, Denmark, France, Germany, Greece, Hungary, Ireland, Norway, Poland, Portugal, Russia, Saudi Arabia, Slovenia, Spain, Switzerland, Turkey (Türkiye), United Kingdom | <https://clinicaltrials.gov/study/NCT00216619> |
| NCT01859481 | Eletriptan Provides Consistent Migraine Relief: Results Of A Within-Patient Multiple-Dose Study | COMPLETED | Belgium, Czechia, Denmark, France, Germany, Greece, Hungary, Italy, Netherlands, Norway, Portugal, Spain, Sweden, Turkey (Türkiye) | <https://clinicaltrials.gov/study/NCT01859481> |

</details>

### 7.5 Veille française : 15 nouvelles thèses et 3 doublons Open Medic

**Thèses theses.fr (15)**

| Date | Titre | Lien |
| --- | --- | --- |
| 2026-10-01 | Contribution de la signalisation PACAP-38 dans la genèse de céphalées | <https://theses.fr/s442020> |
| 2025-10-01 | Prophylaxie de la migraine : données de vie réelle | <https://theses.fr/s426229> |
| 2025-09-30 | Contributions rétiniennes aux symptômes visuels associés à la migraine | <https://theses.fr/s419563> |
| 2025-05-01 | Gestion de la migraine au Liban: exploration du fardeau économique, de la qualité de vie, de l'analyse coût-efficacité et des innovations centrées sur le patient | <https://theses.fr/s413071> |
| 2025-01-06 | Efficacité de la neuromodulation non-invasive sur la douleur et l'inflammation dans lamigraine | <https://theses.fr/s411051> |
| 2024-11-01 | Rôle des cellules satellites gliales dans les comorbitités associées à la migraine | <https://theses.fr/s407545> |
| 2024-09-30 | Influence du cycle hormonal sur l'efficacité thérapeutiques de la neurostimulation du cortex moteur dans un modèle animal de migraine. | <https://theses.fr/s396867> |
| 2023-12-22 | Delta-opioïd receptor : a potential new target for migraine and headache therapies | <https://theses.fr/2023UCFA0142> |
| 2023-11-10 | Rôle des lymphocytes T régulateurs dans la physiopathologie de la migraine | <https://theses.fr/s375798> |
| 2023-10-05 | Impact antimigraineux de l’inhibiteur double des enképhalinases, PL37, chez le rat | <https://theses.fr/2023UCFA0090> |
| 2023-09-28 | The role of tryptophan dysregulation in a mouse model of migraine | <https://theses.fr/2023UCFA0080> |
| 2021-12-13 | Initiation de la dépression corticale envahissante et hyperactivité pre-épileptique dans un modèle mathématique multi-échelles des mutations de NaV1.1 | <https://theses.fr/2021COAZ4102> |
| 2021-12-03 | Recherche de biomarqueurs en IRM du risque d'accident vasculaire cérébral dans la migraine avec aura | <https://theses.fr/2021TOU30239> |
| 2021-11-25 | Etude comparative chez les rats mâles et femelles de l'implication du complexe trigémino-cervical et du locus coeruleus dans l'intégration d'une douleur méningée | <https://theses.fr/2021UCFAC120> |
| 2021-11-23 | Anatomie morphologique et fonctionnelle du système trigéminal : cibles thérapeutiques dans les douleurs cranio-faciales irréductibles | <https://theses.fr/2021TOUR5024> |

**Open Medic (3 ressources, doublons de la veille existante)**

- Open Medic : base complète sur les dépenses de médicaments interrégimes — 2025 ATC5 (2026-07-11) : <https://www.data.gouv.fr/datasets/open-medic-base-complete-sur-les-depenses-de-medicaments-interregimes?resource_id=45d9c947-d2f1-4d71-8dad-455b570b0b6e>
- Open Medic : base complète sur les dépenses de médicaments interrégimes — 2024 ATC5 (2025-03-12) : <https://www.data.gouv.fr/datasets/open-medic-base-complete-sur-les-depenses-de-medicaments-interregimes?resource_id=3fa6410b-3a71-4bf0-84ef-61968f7cfe82>
- Open Medic : base complète sur les dépenses de médicaments interrégimes — 2023 ATC5 (2024-03-25) : <https://www.data.gouv.fr/datasets/open-medic-base-complete-sur-les-depenses-de-medicaments-interregimes?resource_id=b583e174-d305-424e-8ada-a0636e1fb711>

### 7.6 Limites du cycle

- **Cycle `partial`** : l'agent `verify` a échoué (1 lien cassé, 7 affirmations chiffrées en erreur) ; le cycle n'est donc pas une validation scientifique.
- **Bruit et ancienneté** : les requêtes générales et les registres d'essais renvoient beaucoup d'items anciens, terminés ou hors du champ clinique utile ; le filtre retient tout résultat qui mentionne migraine ou céphalée.
- **Préprints** : les 37 préprints Europe PMC ne sont pas évalués par les pairs.
- **Sources** : EndoFrance en délai dépassé ; alertes de quota Crossref (22 réponses 429) et HAS (1 réponse 403) ; 11 erreurs réseau et 1 lien cassé lors des vérifications.
- **Données de santé** : aucune donnée de santé, aucun nom de patient, aucun contact ; aucune action n'est lancée.

