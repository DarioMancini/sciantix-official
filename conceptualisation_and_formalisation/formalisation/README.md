# formalisation — mappa della cartella (v0.6)

Tutti i comandi si lanciano da questa cartella
(`sciantix-official/conceptualisation_and_formalisation/formalisation`).

Il grafo contiene tutti i 43 casi White. L'ABox sono i JSON-LD di
`regression/white`, gli stessi che si importano in GraphDB; qui non ci sono
individui scritti a mano.

| Cartella | Cosa contiene | Chi la scrive |
|---|---|---|
| `ontology/` | `sciantix_validation_tbox.ttl`: le classi (TBox), con definizioni e fonti. È la stessa di `regression/white/metadata/validation/` | a mano |
| `../../regression/white/` | l'ABox: `metadata/*/*.jsonld` (parte condivisa, misure, catalogo variabili e modelli, fonti) e, per ogni caso, `case_metadata.jsonld` e `output.jsonld` | `semantic_export.py` |
| `rules/` | le due regole CONSTRUCT: `derive_cq1_cq5.rq` (deviazione, giudizio, esito) e `derive_validation_domain.rq` (dominio dai casi soddisfacenti) | a mano |
| `data/derived/` | `sciantix_validation_abox_derived.ttl`: deviazioni, giudizi, esiti e range del dominio | `scripts/run_cq_all_cases.py` |
| `queries/` | le query delle competency questions CQ1–CQ5 | a mano |
| `results/` | le tabelle CSV delle CQ e `NEO4MAT_SCIANTIX_validation_graph_v0.6.trig` (tutto il grafo + vocabolari) | `scripts/run_cq_all_cases.py` |
| `views/` | query CONSTRUCT per disegnare il grafo del caso 4000-1 (anche in GraphDB, Visual graph) | a mano |
| `results/figures/` | le viste del grafo disegnate in ordine (.svg, .png) | `scripts/draw_view.py` |
| `scripts/` | `run_cq_all_cases.py` (grafo, regole, CQ), `draw_view.py` (viste), `get_vocab.py` (scarica i vocabolari) | a mano |
| `vocab/` | vocabolari esterni (SOSA, SSN, SKOS, DCAT, CSVW, P-PLAN) | `scripts/get_vocab.py` |
| `docs/` | note di lavoro (risposte ai commenti, stato della formalizzazione) | a mano |

## Sequenza di lavoro

```bash
python3 -m pip install rdflib pyoxigraph   # una volta sola
python3 scripts/run_cq_all_cases.py        # 1. grafo dei 43 casi + regole -> data/derived/, risponde a CQ1-CQ5 -> results/
python3 scripts/run_cq_all_cases.py cq1 cq5   #    (solo alcune CQ)
python3 scripts/draw_view.py               # 2. disegna le viste -> results/figures/ (serve Graphviz)
```

Le regole e le query girano in Oxigraph (`pyoxigraph`): rdflib da solo è
troppo lento sui 43 casi. Il tutto richiede circa 2 secondi.

Se cambiano i JSON-LD (nuovo `semantic_export.py` o nuova versione del
codice), basta rilanciare `run_cq_all_cases.py`.

## GraphDB

Si importa un solo file: `results/NEO4MAT_SCIANTIX_validation_graph_v0.6.trig`.
Contiene il grafo completo (TBox, JSON-LD dei 43 casi e triple delle regole)
nel grafo di default, e i vocabolari di `vocab/`, uno per named graph. È lo
stesso contenuto dell'esportazione del repository GraphDB: le risposte a
CQ1–CQ5 sono identiche.
