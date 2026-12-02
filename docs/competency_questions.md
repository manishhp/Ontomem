# Competency questions, ontology v0

Ten questions the ontology and store must answer. Each has a SPARQL query over the store graph
(`prefrev.store.Store.g`, which holds `concepts.ttl`, `prefs.ttl` and the preferences).
`tests/test_competency.py` reads the queries from this file, so this file is the query that runs.
It runs each query on the example below and checks the exact answer.

Parameters, such as a domain or a date, are written as concrete values for the example, and
marked `# param`.

The "most specific wins" rule, the "mixed" stance (opposite polarities tied at the same
specificity, e.g. dislikes seafood and likes japanese cuisine, asked about sushi) and inherited
confidence are read-time Python (`Store.stance`), not SPARQL; `tests/test_store.py` covers them.
CQ3 and CQ7 are their SPARQL side. The hierarchy is a polyhierarchy, and `skos:broader*` follows
every path.

## Example (built with `Store.add`, in this order)

The holder is the user (`hld:self`), the intent `standing`, the aspect `general` and the context
`any`, unless the table says otherwise.

| source | date | sentence | stored as |
| --- | --- | --- | --- |
| s1 | 2024-01-05 | "I love horror films." | horror films, likes |
| s2 | 2024-01-10 | "I love Japanese food." | japanese cuisine, likes |
| s3 | 2024-02-01 | "Ramen is too salty for me." | ramen, dislikes |
| s4 | 2024-03-05 | "I've gone off horror films." | horror films, dislikes (supersedes s1) |
| s5 | 2024-03-20 | "Last year I watched loads of documentaries and loved them." | documentaries, likes, intent past |
| s6 | 2024-04-01 | "I want to eat more sushi this year." | sushi, likes, intent plan |
| s7 | 2024-04-02 | "I can't stand the coffee at work." | coffee, dislikes, context work |
| s8 | 2024-04-03 | "My partner loves jazz." | jazz, likes, holder partner |
| s9 | 2024-04-04 | "I enjoy hiking but I hate hotels." | hiking, likes; hotels, dislikes (one sentence, two preferences) |

## Prefixes (prepended to every query)

```sparql
# id: prefixes
PREFIX xsd:  <http://www.w3.org/2001/XMLSchema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
PREFIX prov: <http://www.w3.org/ns/prov#>
PREFIX pr:   <http://example.org/prefrev/>
PREFIX prc:  <http://example.org/prefrev/concept/>
PREFIX hld:  <http://example.org/prefrev/holder/>
PREFIX asp:  <http://example.org/prefrev/aspect/>
PREFIX int:  <http://example.org/prefrev/intent/>
PREFIX ctx:  <http://example.org/prefrev/context/>
PREFIX pol:  <http://example.org/prefrev/polarity/>
```

## CQ1. What does the user currently like in domain D?

Active standing likes of the user on D or any concept below it.

```sparql
# id: CQ1
SELECT ?concept WHERE {
  ?p a pr:Preference ; pr:holder hld:self ; pr:intent int:standing ;
     pr:polarity pol:likes ; pr:concept ?concept .
  ?concept skos:broader* prc:food .                       # param: domain D
  FILTER NOT EXISTS { ?p pr:validTo ?end }
}
```

Expected: japanese cuisine. Wanting to eat more sushi is a plan, not a standing taste, so it is not included.

## CQ2. What did the user prefer about concept C at date T?

These are the preferences valid at T: validFrom ≤ T, and either no validTo or validTo > T.

```sparql
# id: CQ2
SELECT ?polarity WHERE {
  ?p a pr:Preference ; pr:holder hld:self ; pr:concept prc:horror_films ;   # param: concept C
     pr:polarity ?polarity ; pr:validFrom ?from .
  OPTIONAL { ?p pr:validTo ?to }
  FILTER (?from <= "2024-03-01T00:00:00"^^xsd:dateTime                     # param: date T
          && (!BOUND(?to) || ?to > "2024-03-01T00:00:00"^^xsd:dateTime))
}
```

Expected: likes. The dislike (s4) only starts on 2024-03-05.

## CQ3. Which preferences are exceptions to a broader one?

These are active pairs of preferences with the same holder and intent and opposite polarity. In
each pair, the broader preference's concept is an ancestor of the narrower one's, and the broader
one applies wherever the narrower one does: its context is the same or broader, and its aspect is
the same or general.

```sparql
# id: CQ3
SELECT ?narrowConcept ?broadConcept WHERE {
  ?n a pr:Preference ; pr:holder ?h ; pr:intent ?i ; pr:concept ?narrowConcept ;
     pr:polarity ?pn ; pr:context ?cn ; pr:aspect ?an .
  ?b a pr:Preference ; pr:holder ?h ; pr:intent ?i ; pr:concept ?broadConcept ;
     pr:polarity ?pb ; pr:context ?cb ; pr:aspect ?ab .
  ?narrowConcept skos:broader+ ?broadConcept .
  ?cn skos:broader* ?cb .
  FILTER (?ab = ?an || ?ab = asp:general)
  FILTER ((?pn = pol:likes && ?pb = pol:dislikes) || (?pn = pol:dislikes && ?pb = pol:likes))
  FILTER NOT EXISTS { ?n pr:validTo ?e1 }
  FILTER NOT EXISTS { ?b pr:validTo ?e2 }
}
```

Expected: (ramen, japanese cuisine).

## CQ4. What is the full history of slot key K?

All preferences with that key, oldest first, with their validity.

```sparql
# id: CQ4
SELECT ?polarity ?from ?to WHERE {
  ?p a pr:Preference ; pr:holder hld:self ; pr:concept prc:horror_films ;  # param: key K
     pr:aspect asp:general ; pr:intent int:standing ; pr:context ctx:any ;
     pr:polarity ?polarity ; pr:validFrom ?from .
  OPTIONAL { ?p pr:validTo ?to }
}
ORDER BY ?from
```

Expected:
- likes, 2024-01-05 to 2024-03-05;
- dislikes, from 2024-03-05, still open.

## CQ5. Which preferences did the user reverse?

These are same-key successors with a different polarity.

```sparql
# id: CQ5
SELECT ?concept ?before ?after WHERE {
  ?old pr:supersededBy ?new ; pr:concept ?concept ; pr:polarity ?before .
  ?new pr:polarity ?after .
  FILTER (?before != ?after)
}
```

Expected: horror films, likes → dislikes.

## CQ6. What does the user plan or want to try?

These are active `plan` preferences, as distinct from standing tastes.

```sparql
# id: CQ6
SELECT ?concept ?polarity WHERE {
  ?p a pr:Preference ; pr:holder hld:self ; pr:intent int:plan ;
     pr:concept ?concept ; pr:polarity ?polarity .
  FILTER NOT EXISTS { ?p pr:validTo ?end }
}
```

Expected: sushi (likes; from "I want to eat more sushi this year").

## CQ7. What does the user dislike in context X?

These are active standing dislikes stated for X or for any broader context, which is always `any`.

```sparql
# id: CQ7
SELECT ?concept ?context WHERE {
  ?p a pr:Preference ; pr:holder hld:self ; pr:intent int:standing ;
     pr:polarity pol:dislikes ; pr:concept ?concept ; pr:context ?context .
  ctx:work skos:broader* ?context .                       # param: context X
  FILTER NOT EXISTS { ?p pr:validTo ?end }
}
```

Expected:
- coffee (work);
- ramen, horror films and hotels (any).

## CQ8. Which preferences belong to someone other than the user?

```sparql
# id: CQ8
SELECT ?holder ?concept ?polarity WHERE {
  ?p a pr:Preference ; pr:holder ?holder ; pr:concept ?concept ; pr:polarity ?polarity .
  FILTER (?holder != hld:self)
}
```

Expected: partner, jazz, likes.

## CQ9. Which preferences came from source sentence S?

This is provenance through `prov:wasDerivedFrom`.

```sparql
# id: CQ9
SELECT ?concept ?polarity WHERE {
  ?p prov:wasDerivedFrom ?s ; pr:concept ?concept ; pr:polarity ?polarity .
  ?s pr:sourceId "s9" .                                   # param: sentence S
}
```

Expected: hiking (likes) and hotels (dislikes).

## CQ10. Which concepts in domain D have no preference at all?

These are coverage gaps: concepts in D, including D itself, that no stored preference names, for
any holder or time.

```sparql
# id: CQ10
SELECT ?concept WHERE {
  ?concept skos:inScheme prc:scheme ; skos:broader* prc:food .            # param: domain D
  FILTER NOT EXISTS { ?p pr:concept ?concept }
}
```

Expected: food, italian cuisine, pizza, pasta, spicy food, drinks, wine, omakase, seafood, prawns,
meat, chicken and beef. Japanese cuisine, ramen, sushi and coffee have preferences.
