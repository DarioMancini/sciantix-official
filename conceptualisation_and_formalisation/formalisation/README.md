# formalisation — mappa della cartella (v0.6)

Tutti i comandi si lanciano da questa cartella (`~/neo4mat/formalisation`).

| Cartella | Cosa contiene | Chi la scrive |
|---|---|---|
| `ontology/` | `sciantix_validation_tbox.ttl`: le classi (TBox), con definizioni e fonti | a mano |
| `data/` | `sciantix_validation_abox.ttl`: gli individui scritti a mano (codice, modelli, criterio, procedura, parte CQ1/CQ5 dei 3 casi) | a mano |
| `data/cases/` | `sciantix_validation_abox_<caso>.ttl`: input, output e verifica di ogni caso | `scripts/generate_all_cases.sh` |
| `data/derived/` | `sciantix_validation_abox_derived.ttl`: deviazioni, giudizi, esiti e range del dominio | `scripts/run_rule.py` |
| `rules/` | le due regole CONSTRUCT: `derive_cq1_cq5.rq` (deviazione, giudizio, esito) e `derive_validation_domain.rq` (dominio dai casi soddisfacenti) | a mano |
| `queries/` | le query delle competency questions CQ1–CQ5 | a mano |
| `views/` | query CONSTRUCT per disegnare il grafo in GraphDB (Visual graph) | a mano |
| `scripts/` | `generate_abox_case.py`, `generate_all_cases.sh`, `run_rule.py`, `run_queries.py`, `get_vocab.py` (scarica i vocabolari), `draw_view.py` (disegna le viste) | a mano |
| `results/` | le tabelle CSV delle query | `scripts/run_queries.py` |
| `results/figures/` | le viste del grafo disegnate in ordine (.svg, .png) | `scripts/draw_view.py` |
| `vocab/` | vocabolari esterni da caricare in GraphDB (PROV-O, QUDT, SOSA, SKOS, ...) | scaricati |
| `docs/` | documenti per te e per Elisa (risposte ai commenti, stato della formalizzazione) | a mano |
| `archivio/` | versioni vecchie, tenute per sicurezza: da eliminare dopo la verifica | — |

## Sequenza di lavoro

```bash
bash scripts/generate_all_cases.sh   # 1. ricrea data/cases/ dai file del branch
python3 scripts/run_rule.py          # 2. applica le due regole -> data/derived/
python3 scripts/run_queries.py       # 3. risponde a CQ1-CQ5 -> results/
python3 scripts/draw_view.py         # 4. disegna le viste -> results/figures/
```

In GraphDB si importano: `ontology/`, `data/`, `data/cases/`, `data/derived/` (grafo di default) e `vocab/` (un named graph per vocabolario: l'IRI da usare lo stampa `python3 scripts/get_vocab.py`).
