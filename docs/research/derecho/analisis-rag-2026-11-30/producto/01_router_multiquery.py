"""[M] Router y plan multi-consulta del PRODUCTO sobre los 424 ítems del benchmark (solo lectura, sin servicios).

Importa tal cual QueryRoutingPolicy y MultiQueryRetrievalPolicy de backend/atenex_nova y les pasa el prompt tecleado
de cada ítem (inputs/items-test.json del arnés, solo lectura). Cuenta modo de ruta, intención, marcadores que disparan
cada ruta y facetas que el producto añadiría como variantes de recuperación.

Uso: PYTHONPATH=backend backend/.venv-context/bin/python docs/.../producto/01_router_multiquery.py
"""
import json
import re
from collections import Counter
from pathlib import Path

from atenex_nova.application.policies.multi_query_retrieval_policy import MultiQueryRetrievalPolicy
from atenex_nova.application.policies.query_routing_policy import QueryRoutingPolicy

B = Path('/mnt/ssd/Investigación en Derecho/Atenex-juridico/experiments/exams-benchmark-v1')
OUT = Path(__file__).resolve().parent / '01_router_multiquery.json'
items = json.loads((B / 'inputs/items-test.json').read_bytes())['items']
router, mq = QueryRoutingPolicy(), MultiQueryRetrievalPolicy()
TOKEN_RE = re.compile(r"[\w\-]+", re.UNICODE)

modes, intents, triggers, facet_counts, first_facets = Counter(), Counter(), Counter(), Counter(), Counter()
langs = Counter()
examples = {}
for it in items:
    q = it['prompt']
    f = router.extract_features(q)
    mode = router.choose_mode(f).value
    modes[mode] += 1
    intents[router.classify_intent(f).value] += 1
    langs[f.language] += 1
    norm = router.normalize(q)
    toks = set(TOKEN_RE.findall(norm))
    for name, markers in (('visual', router.visual_markers), ('global', router.global_markers),
                          ('contradiction', router.contradiction_markers),
                          ('argumentative', router.argumentative_markers),
                          ('author_stance', router.author_stance_markers)):
        for mk in markers:
            hit = mk in toks if ' ' not in mk else re.search(rf"(?<!\w){re.escape(mk)}(?!\w)", norm) is not None
            if hit:
                triggers[f'{name}:{mk}'] += 1
    plan = mq.build(original_text=q, retrieval_text='', route_mode=mode)
    facets = [v.text for v in plan.variants[1:]]
    facet_counts[len(facets)] += 1
    if facets:
        first_facets[facets[0][:60]] += 1
    examples.setdefault(mode, {'item_id': it['item_id'], 'facets': facets})

res = {'n_items': len(items), 'route_modes': modes.most_common(), 'intents': intents.most_common(),
       'languages': langs.most_common(), 'marker_triggers_top': triggers.most_common(25),
       'facet_variants_per_item': sorted(facet_counts.items()), 'most_common_first_facet': first_facets.most_common(5),
       'example_per_mode': examples}
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(json.dumps({k: v for k, v in res.items() if k != 'example_per_mode'}, ensure_ascii=False, indent=1))
