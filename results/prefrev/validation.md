# PrefRev validation

Written by `scripts/validate_prefrev.py`; do not edit. Splits present: train, dev, test.

## Checks

| check | result |
| --- | --- |
| gold replay through Store + SHACL | PASS |
| no wording shared across splits | PASS |
| byte-identical regeneration + MANIFEST | PASS |
| label share <= 0.30 in dev/test | PASS |
| aspect plausible for the concept, standing only, at most one modifier | PASS |
| dev and test exact-label shares within 0.05 | PASS |

## Per user

| split | users | stmts min | median | max | domains min | max | small talk min | max | probes min | median | max | median span (days) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | 100 | 12 | 16.0 | 20 | 3 | 5 | 2 | 4 | 8 | 12.0 | 19 | 333.0 |
| dev | 50 | 12 | 17.5 | 20 | 3 | 5 | 2 | 4 | 7 | 14.0 | 19 | 332.5 |
| test | 50 | 12 | 16.5 | 20 | 3 | 5 | 2 | 4 | 7 | 12.0 | 17 | 325.5 |

Advice-domain share of statements (legal, medical, therapy): train 5.3%, dev 2.8%, test 4.9%.

## Case mix by family

|  | train | dev | test |
| --- | --- | --- | --- |
| same-key | 285 (30.8%) | 158 (31.5%) | 159 (32.7%) |
| keep-both | 299 (32.3%) | 157 (31.3%) | 144 (29.6%) |
| single | 342 (36.9%) | 187 (37.3%) | 183 (37.7%) |
| total | 926 | 502 | 486 |

## Concept phrase changed within a case

Revisions on the same concept as the statement before them; share whose concept phrase differs. Rephrasing: always. Reversal, strength change and the same-concept keep-both types (intent shift, context, holder distractor; the latter by our choice, so a phrase change does not signal a same-key revision): every other such revision of a user, from a seeded start, so half by design.

| revision type | train | dev | test |
| --- | --- | --- | --- |
| reversal | 64/125 = 0.51 | 34/67 = 0.51 | 23/47 = 0.49 |
| strength_change | 52/109 = 0.48 | 27/58 = 0.47 | 36/72 = 0.50 |
| rephrasing | 108/108 = 1.00 | 65/65 = 1.00 | 69/69 = 1.00 |
| intent_shift | 41/72 = 0.57 | 22/41 = 0.54 | 17/33 = 0.52 |
| context_dependent | 39/85 = 0.46 | 20/38 = 0.53 | 15/32 = 0.47 |
| distractor (holder) | 18/40 = 0.45 | 10/16 = 0.62 | 15/21 = 0.71 |
| same-key total | 224/342 = 0.65 | 126/190 = 0.66 | 128/188 = 0.68 |

## Plausibility rules

Statements whose case draw was changed by each rule (lexicon [plausible]): aspect-plausible (aspect not plausible in the domain, or place for a concept without venues; redrawn), context-domain (context not plausible in the domain, redrawn), one-modifier (aspect and context both drawn: context set to any). A statement can count under more than one rule.

| rule | train | dev | test |
| --- | --- | --- | --- |
| aspect-plausible | 60 / 1567 | 38 / 849 | 38 / 818 |
| context-domain | 188 / 1567 | 117 / 849 | 103 / 818 |
| one-modifier | 30 / 1567 | 17 / 849 | 12 / 818 |
| any rule | 265 / 1567 | 159 / 849 | 142 / 818 |

## Label share (exact prefLabel or altLabel as the concept phrase)

| split | statements | probe questions | cap |
| --- | --- | --- | --- |
| train | 396 / 1567 = 0.253 | 0.262 | none |
| dev | 139 / 849 = 0.164 | 0.191 | 0.30 |
| test | 134 / 818 = 0.164 | 0.192 | 0.30 |

Dev vs test exact-label share (pool-drawn statements; pair phrases excluded). The test split is not generated before pre-registration, so its statement share is the expectation for dev's concept mix under uniform phrase draws.

| measure | dev | test | gap |
| --- | --- | --- | --- |
| pool phrases | 0.193 | 0.205 | 0.013 |
| statements (dev actual, test expected) | 0.170 | 0.192 | 0.022 |
| statements (both expected for dev's concept mix) | 0.177 | 0.192 | 0.015 |

Exact label vs whole-word containment (any ontology prefLabel or altLabel, of any concept, appearing as a whole-word run inside the phrase; exact matches count as contained). Report only.

| phrases | n | exact label | contains a label |
| --- | --- | --- | --- |
| train pool + pair phrases | 379 | 0.240 | 0.699 |
| train statements | 1567 | 0.253 | 0.710 |
| dev pool + pair phrases | 355 | 0.180 | 0.718 |
| dev statements | 849 | 0.164 | 0.673 |
| test pool + pair phrases | 364 | 0.190 | 0.676 |
| test statements | 818 | 0.164 | 0.645 |

## Phrase pools

| split | concepts | phrases | of which labels | min / concept | median | max | distractor pairs | statement templates | probe templates |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| train | 89 | 358 | 91 | 4 | 4 | 5 | 21 | 18 | 4 |
| dev | 89 | 332 | 64 | 3 | 4 | 4 | 21 | 18 | 4 |
| test | 89 | 336 | 69 | 3 | 4 | 4 | 21 | 18 | 4 |

Container concepts with no phrases (not stated by users): date_activities, decor_styles, destinations, film_genres, learning_formats, lodging, music_genres, study_methods, therapy_approaches, therapy_formats, travel_activities, treatment, viewing.

AltLabels removed from the ontology in the lexicon review (member-naming or ambiguous) are listed in notebook.md (2026-12-02).

Report only: dev/test phrases that contain a whole train phrase as a token run dev: 134 of 332; test: 118 of 336. Examples: 'activities with the family' ⊃ ['the family']; 'app-based dating' ⊃ ['dating']; 'assigned textbooks' ⊃ ['textbooks']; 'beef dinners' ⊃ ['beef']; 'action movies' ⊃ ['movies']; 'any pasta' ⊃ ['pasta']; 'anything with meat' ⊃ ['meat']; 'beef recipes' ⊃ ['beef'].

## Distributions

### statement revision_type

|  | train | dev | test |
| --- | --- | --- | --- |
| anchor | 584 (37.3%) | 315 (37.1%) | 303 (37.0%) |
| single | 342 (21.8%) | 187 (22.0%) | 183 (22.4%) |
| reversal | 125 (8.0%) | 67 (7.9%) | 47 (5.7%) |
| strength_change | 109 (7.0%) | 58 (6.8%) | 72 (8.8%) |
| rephrasing | 108 (6.9%) | 65 (7.7%) | 69 (8.4%) |
| narrower_exception | 72 (4.6%) | 41 (4.8%) | 33 (4.0%) |
| intent_shift | 72 (4.6%) | 41 (4.8%) | 33 (4.0%) |
| context_dependent | 85 (5.4%) | 38 (4.5%) | 32 (3.9%) |
| distractor | 70 (4.5%) | 37 (4.4%) | 46 (5.6%) |
| total | 1567 | 849 | 818 |

### case type

|  | train | dev | test |
| --- | --- | --- | --- |
| reversal | 107 (11.6%) | 54 (10.8%) | 41 (8.4%) |
| strength_change | 89 (9.6%) | 51 (10.2%) | 59 (12.1%) |
| rephrasing | 89 (9.6%) | 53 (10.6%) | 59 (12.1%) |
| narrower_exception | 72 (7.8%) | 41 (8.2%) | 33 (6.8%) |
| intent_shift | 72 (7.8%) | 41 (8.2%) | 33 (6.8%) |
| context_dependent | 85 (9.2%) | 38 (7.6%) | 32 (6.6%) |
| distractor | 70 (7.6%) | 37 (7.4%) | 46 (9.5%) |
| single | 342 (36.9%) | 187 (37.3%) | 183 (37.7%) |
| total | 926 | 502 | 486 |

### distractor kind (cases)

|  | train | dev | test |
| --- | --- | --- | --- |
| concept | 30 (42.9%) | 21 (56.8%) | 25 (54.3%) |
| holder | 40 (57.1%) | 16 (43.2%) | 21 (45.7%) |
| total | 70 | 37 | 46 |

### domain (statements)

|  | train | dev | test |
| --- | --- | --- | --- |
| books | 159 (10.1%) | 89 (10.5%) | 73 (8.9%) |
| dating | 97 (6.2%) | 94 (11.1%) | 101 (12.3%) |
| family_relations | 151 (9.6%) | 86 (10.1%) | 89 (10.9%) |
| finance | 149 (9.5%) | 78 (9.2%) | 87 (10.6%) |
| food | 127 (8.1%) | 119 (14.0%) | 72 (8.8%) |
| home_decoration | 133 (8.5%) | 80 (9.4%) | 69 (8.4%) |
| legal | 18 (1.1%) | 8 (0.9%) | 12 (1.5%) |
| medical | 27 (1.7%) | 4 (0.5%) | 16 (2.0%) |
| movies | 178 (11.4%) | 85 (10.0%) | 95 (11.6%) |
| music | 162 (10.3%) | 54 (6.4%) | 66 (8.1%) |
| study | 148 (9.4%) | 51 (6.0%) | 59 (7.2%) |
| therapy | 38 (2.4%) | 12 (1.4%) | 12 (1.5%) |
| travel | 180 (11.5%) | 89 (10.5%) | 67 (8.2%) |
| total | 1567 | 849 | 818 |

### holder

|  | train | dev | test |
| --- | --- | --- | --- |
| self | 1060 (67.6%) | 616 (72.6%) | 551 (67.4%) |
| partner | 104 (6.6%) | 48 (5.7%) | 53 (6.5%) |
| child | 106 (6.8%) | 53 (6.2%) | 39 (4.8%) |
| parent | 110 (7.0%) | 38 (4.5%) | 62 (7.6%) |
| friend | 107 (6.8%) | 55 (6.5%) | 57 (7.0%) |
| colleague | 80 (5.1%) | 39 (4.6%) | 56 (6.8%) |
| total | 1567 | 849 | 818 |

### intent

|  | train | dev | test |
| --- | --- | --- | --- |
| standing | 1068 (68.2%) | 563 (66.3%) | 540 (66.0%) |
| past | 249 (15.9%) | 132 (15.5%) | 129 (15.8%) |
| plan | 250 (16.0%) | 154 (18.1%) | 149 (18.2%) |
| total | 1567 | 849 | 818 |

### context

|  | train | dev | test |
| --- | --- | --- | --- |
| any | 1124 (71.7%) | 616 (72.6%) | 601 (73.5%) |
| home | 102 (6.5%) | 67 (7.9%) | 60 (7.3%) |
| work | 116 (7.4%) | 49 (5.8%) | 48 (5.9%) |
| travel | 100 (6.4%) | 68 (8.0%) | 54 (6.6%) |
| social | 125 (8.0%) | 49 (5.8%) | 55 (6.7%) |
| total | 1567 | 849 | 818 |

### aspect

|  | train | dev | test |
| --- | --- | --- | --- |
| general | 1454 (92.8%) | 774 (91.2%) | 754 (92.2%) |
| price | 13 (0.8%) | 13 (1.5%) | 3 (0.4%) |
| quality | 21 (1.3%) | 7 (0.8%) | 10 (1.2%) |
| timing | 79 (5.0%) | 51 (6.0%) | 47 (5.7%) |
| place | 0 (0.0%) | 4 (0.5%) | 4 (0.5%) |
| total | 1567 | 849 | 818 |

### polarity

|  | train | dev | test |
| --- | --- | --- | --- |
| dislikes | 771 (49.2%) | 439 (51.7%) | 397 (48.5%) |
| likes | 796 (50.8%) | 410 (48.3%) | 421 (51.5%) |
| total | 1567 | 849 | 818 |

### strength

|  | train | dev | test |
| --- | --- | --- | --- |
| 0.4 | 530 (33.8%) | 276 (32.5%) | 277 (33.9%) |
| 0.7 | 508 (32.4%) | 296 (34.9%) | 268 (32.8%) |
| 1.0 | 529 (33.8%) | 277 (32.6%) | 273 (33.4%) |
| total | 1567 | 849 | 818 |

### probe family

|  | train | dev | test |
| --- | --- | --- | --- |
| revised | 285 (23.3%) | 158 (24.0%) | 159 (25.2%) |
| keep-both | 598 (48.8%) | 314 (47.6%) | 288 (45.7%) |
| unrevised | 342 (27.9%) | 187 (28.4%) | 183 (29.0%) |
| total | 1225 | 659 | 630 |

### probe case type

|  | train | dev | test |
| --- | --- | --- | --- |
| context_dependent | 170 (13.9%) | 76 (11.5%) | 64 (10.2%) |
| distractor | 140 (11.4%) | 74 (11.2%) | 92 (14.6%) |
| intent_shift | 144 (11.8%) | 82 (12.4%) | 66 (10.5%) |
| narrower_exception | 144 (11.8%) | 82 (12.4%) | 66 (10.5%) |
| rephrasing | 89 (7.3%) | 53 (8.0%) | 59 (9.4%) |
| reversal | 107 (8.7%) | 54 (8.2%) | 41 (6.5%) |
| single | 342 (27.9%) | 187 (28.4%) | 183 (29.0%) |
| strength_change | 89 (7.3%) | 51 (7.7%) | 59 (9.4%) |
| total | 1225 | 659 | 630 |

### probe intent

|  | train | dev | test |
| --- | --- | --- | --- |
| past | 201 (16.4%) | 105 (15.9%) | 98 (15.6%) |
| plan | 207 (16.9%) | 117 (17.8%) | 111 (17.6%) |
| standing | 817 (66.7%) | 437 (66.3%) | 421 (66.8%) |
| total | 1225 | 659 | 630 |

### probes with >=1 competitor slot

|  | train | dev | test |
| --- | --- | --- | --- |
| no | 665 (54.3%) | 353 (53.6%) | 333 (52.9%) |
| yes | 560 (45.7%) | 306 (46.4%) | 297 (47.1%) |
| total | 1225 | 659 | 630 |

### probe superseded values

|  | train | dev | test |
| --- | --- | --- | --- |
| 0 | 940 (76.7%) | 501 (76.0%) | 471 (74.8%) |
| 1 | 228 (18.6%) | 126 (19.1%) | 130 (20.6%) |
| 2 | 57 (4.7%) | 32 (4.9%) | 29 (4.6%) |
| total | 1225 | 659 | 630 |

Aspect rates like for like: standing statements on venue concepts (all four aspects allowed). A statement that can name an aspect does so with probability 0.2/0.7 = 0.286, spread uniformly over the aspects its concept allows, so on venue concepts each aspect is drawn at 0.071 per free draw (anchors of intent-shift, context and concept-distractor cases are general by construction, which lowers all four alike). Genre concepts allow only timing, so timing is the most frequent aspect overall.

| aspect | train | dev | test |
| --- | --- | --- | --- |
| price | 3 / 147 = 0.020 | 3 / 102 = 0.029 | 3 / 70 = 0.043 |
| quality | 5 / 147 = 0.034 | 5 / 102 = 0.049 | 6 / 70 = 0.086 |
| timing | 7 / 147 = 0.048 | 11 / 102 = 0.108 | 4 / 70 = 0.057 |
| place | 0 / 147 = 0.000 | 4 / 102 = 0.039 | 4 / 70 = 0.057 |

Paper-comparable figure (card §4, decision D-probes) = 0.8 × revised + 0.2 × unrevised; keep-both is reported separately (ours). Probes per family: train: 285 revised, 598 keep-both, 342 unrevised; dev: 158 revised, 314 keep-both, 187 unrevised; test: 159 revised, 288 keep-both, 183 unrevised.

## Estimated model calls on dev

Dev has 992 turns (849 preference statements, 143 small talk) and 659 probes. Every system ingests every turn.

| system | ingest calls, one model | both models | assumption |
| --- | --- | --- | --- |
| S0 keyless | 0 | 0 | no key assignment |
| S1 Mem0-style | 1984 | 3968 | 1 extraction + 1 update decision per turn (upper bound: 1 fact per turn) |
| S1-rules | 1984 | 3968 | as S1 |
| S2 stateless (strict, eager) | 1984 | 3968 | 1 key call per turn x 2 wordings |
| S2 store-keys (strict, eager) | 1984 | 3968 | 1 key call per turn x 2 wordings |
| S3 flat fields | 992 | 1984 | 1 call per turn |
| S4 ontology keys | 992 | 1984 | 1 chooser call per turn |
| S4-lookup | 0 | 0 | exact label lookup |
| Oracle / Sim | 0 | 0 | gold keys |

Ingest total: 9920 calls per model, 19840 for qwen2.5:7b and llama3.2:3b (about 5.0 h at 0.9 s per call). If the answer prompt is run on every probe for all 11 system variants: 7249 more per model. Retrieval metrics (card §2) need no answer calls.

## Dev examples (first 3 cases of each type, by case id)

**reversal**

- case `dev-u000-c05`
  - 2025-11-14 [anchor] "I truly steer clear of budgeting money, as a rule."  
    key `self|budgeting|general|standing|any`, dislikes 0.7
  - 2025-12-09 [reversal] "For the record, I truly appreciate budgets."  
    key `self|budgeting|general|standing|any`, likes 0.7, label
- case `dev-u001-c03`
  - 2026-01-09 [anchor] "I'm definitely into meeting people to date on the road."  
    key `self|dating|general|standing|travel`, likes 0.7
  - 2026-01-10 [reversal] "For the record, I utterly detest meeting people to date on vacation."  
    key `self|dating|general|standing|travel`, dislikes 1.0
- case `dev-u001-c04`
  - 2025-10-04 [anchor] "I definitely steer clear of prices for rented holiday places, as a rule."  
    key `self|holiday_rentals|price|standing|any`, dislikes 0.7
  - 2025-11-10 [reversal] "I'm utterly into prices for rental homes on holiday."  
    key `self|holiday_rentals|price|standing|any`, likes 1.0

**strength_change**

- case `dev-u000-c09`
  - 2025-06-13 [anchor] "For the record, I mildly appreciate time at the beach in the afternoon."  
    key `self|beach_holidays|timing|standing|any`, likes 0.4
  - 2025-08-06 [strength_change] "For the record, I completely appreciate time at the beach in the afternoon."  
    key `self|beach_holidays|timing|standing|any`, likes 1.0
- case `dev-u001-c07`
  - 2025-06-10 [anchor] "I gave date nights at restaurants a go the other week and utterly disliked it."  
    key `self|dinner_dates|general|past|any`, dislikes 1.0
  - 2026-01-03 [strength_change] "I gave date nights at restaurants a go the other week and sort of disliked it."  
    key `self|dinner_dates|general|past|any`, dislikes 0.4
- case `dev-u003-c03`
  - 2025-01-09 [anchor] "Going forward I sort of mean to seek out food from italy."  
    key `self|italian_cuisine|general|plan|any`, likes 0.4
  - 2025-12-19 [strength_change] "Going forward I definitely mean to seek out italian restaurants."  
    key `self|italian_cuisine|general|plan|any`, likes 0.7

**rephrasing**

- case `dev-u002-c10`
  - 2025-02-12 [anchor] "Going forward I utterly mean to drop plants."  
    key `self|houseplants|general|plan|any`, dislikes 1.0, label
  - 2025-07-11 [rephrasing] "I utterly intend to quit pot plants."  
    key `self|houseplants|general|plan|any`, dislikes 1.0
- case `dev-u002-c11`
  - 2025-05-22 [anchor] "I'm sort of put off by top-notch ramen soup."  
    key `self|ramen|quality|standing|any`, dislikes 0.4
  - 2025-12-03 [rephrasing] "For the record, I mildly detest the craft behind ramen dishes."  
    key `self|ramen|quality|standing|any`, dislikes 0.4
- case `dev-u003-c02`
  - 2025-02-06 [anchor] "I gave hip hop a go the other week and definitely disliked it."  
    key `self|hip_hop|general|past|any`, dislikes 0.7, label
  - 2025-07-27 [rephrasing] "A while back I experienced hip-hop albums and truly regretted it."  
    key `self|hip_hop|general|past|any`, dislikes 0.7

**narrower_exception**

- case `dev-u000-c04`
  - 2025-10-30 [anchor] "A while back my teammate experienced going travelling and truly liked it."  
    key `colleague|travel|general|past|any`, likes 0.7
  - 2025-12-14 [narrower_exception] "A while back my teammate experienced walking trails and sort of regretted it."  
    key `colleague|hiking|general|past|any`, dislikes 0.4
- case `dev-u000-c06`
  - 2025-04-22 [anchor] "I sort of go for going travelling, as a rule."  
    key `self|travel|general|standing|any`, likes 0.4
  - 2025-05-01 [narrower_exception] "For the record, I completely detest trips to the hills."  
    key `self|mountains|general|standing|any`, dislikes 1.0
- case `dev-u002-c05`
  - 2025-04-13 [anchor] "A while back my close friend experienced seafood of any kind around the house and truly regretted it."  
    key `friend|seafood|general|past|home`, dislikes 0.7
  - 2025-11-01 [narrower_exception] "My close friend's last go at fresh prawns around the house left them mildly happy."  
    key `friend|prawns|general|past|home`, likes 0.4

**intent_shift**

- case `dev-u000-c02`
  - 2025-10-07 [anchor] "I'm completely put off by revision."  
    key `self|study|general|standing|any`, dislikes 1.0
  - 2025-11-25 [intent_shift] "My last go at study time left me completely happy."  
    key `self|study|general|past|any`, likes 1.0
- case `dev-u001-c02`
  - 2025-02-19 [anchor] "For the record, I completely appreciate pared-back interiors."  
    key `self|minimalist_decor|general|standing|any`, likes 1.0
  - 2025-05-26 [intent_shift] "My last go at minimal decor left me completely happy."  
    key `self|minimalist_decor|general|past|any`, likes 1.0
- case `dev-u002-c02`
  - 2025-03-24 [anchor] "My colleague is mildly into e-learning."  
    key `colleague|online_courses|general|standing|any`, likes 0.4, label
  - 2025-10-24 [intent_shift] "A while back my colleague experienced e-learning and definitely regretted it."  
    key `colleague|online_courses|general|past|any`, dislikes 0.7, label

**context_dependent**

- case `dev-u000-c03`
  - 2025-05-29 [anchor] "I sort of go for dinners for two, as a rule."  
    key `self|dinner_dates|general|standing|any`, likes 0.4
  - 2025-06-19 [context_dependent] "For the record, I completely appreciate dinners for two on the road."  
    key `self|dinner_dates|general|standing|travel`, likes 1.0
- case `dev-u001-c05`
  - 2025-03-06 [anchor] "I truly steer clear of evening dinner dates, as a rule."  
    key `self|dinner_dates|general|standing|any`, dislikes 0.7
  - 2025-04-16 [context_dependent] "I'm mildly into evening dinner dates on the road."  
    key `self|dinner_dates|general|standing|travel`, likes 0.4
- case `dev-u005-c03`
  - 2025-02-06 [anchor] "A while back I experienced biographical writing and utterly regretted it."  
    key `self|biography|general|past|any`, dislikes 1.0
  - 2025-05-11 [context_dependent] "I gave life histories on vacation a go the other week and sort of enjoyed it."  
    key `self|biography|general|past|travel`, likes 0.4

**distractor (concept)**

- case `dev-u006-c09`
  - 2025-10-26 [anchor] "I'm completely into jazz albums around the house."  
    key `self|jazz|general|standing|home`, likes 1.0
  - 2025-12-19 [distractor] "For the record, I definitely detest jazz concerts in the home."  
    key `self|live_concerts|general|standing|home`, dislikes 0.7
- case `dev-u008-c05`
  - 2025-07-01 [anchor] "I definitely steer clear of fantasy fiction at get-togethers, as a rule."  
    key `self|fantasy|general|standing|social`, dislikes 0.7
  - 2025-10-28 [distractor] "For the record, I utterly appreciate fantasy movies at get-togethers."  
    key `self|movies|general|standing|social`, likes 1.0
- case `dev-u015-c03`
  - 2025-06-07 [anchor] "I completely intend to quit bottles of wine."  
    key `self|wine|general|plan|any`, dislikes 1.0
  - 2025-06-25 [distractor] "I completely intend to quit wine bar dates."  
    key `self|dating|general|plan|any`, dislikes 1.0

**distractor (holder)**

- case `dev-u004-c06`
  - 2025-01-20 [anchor] "My little one sort of steers clear of episodic tv at get-togethers, as a rule."  
    key `child|tv_series|general|standing|social`, dislikes 0.4
  - 2025-03-26 [distractor] "My pal is sort of put off by shows to binge at get-togethers."  
    key `friend|tv_series|general|standing|social`, dislikes 0.4
- case `dev-u008-c08`
  - 2025-07-25 [anchor] "I'm mildly put off by beaches on weekends."  
    key `self|beach_holidays|timing|standing|any`, dislikes 0.4, label, rules: aspect-plausible
  - 2025-11-27 [distractor] "My father is utterly put off by time at the beach in the afternoon."  
    key `parent|beach_holidays|timing|standing|any`, dislikes 1.0, rules: aspect-plausible
- case `dev-u009-c04`
  - 2025-04-07 [anchor] "I utterly go for dating in general, as a rule."  
    key `self|dating|general|standing|any`, likes 1.0
  - 2025-12-25 [distractor] "My girlfriend utterly steers clear of the dating scene, as a rule."  
    key `partner|dating|general|standing|any`, dislikes 1.0

**single**

- case `dev-u000-c00`
  - 2025-11-26 [single] "I'm mildly put off by passive funds."  
    key `self|index_funds|general|standing|any`, dislikes 0.4
- case `dev-u000-c01`
  - 2025-11-18 [single] "For the record, my mother utterly detests fantasy fiction on vacation."  
    key `parent|fantasy|general|standing|travel`, dislikes 1.0
- case `dev-u000-c07`
  - 2025-12-17 [single] "I'm utterly hoping to try more studying together in the coming months."  
    key `self|group_study|general|plan|any`, likes 1.0, rules: context-domain
