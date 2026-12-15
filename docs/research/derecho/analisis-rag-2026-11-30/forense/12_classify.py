"""Clasificación excluyente de los 58 errores de ATX-SONNET y cifras del informe forense (solo lectura, sin API).

Regla de decisión (se aplica en este orden; gana la primera que se cumple):
  C1 clave discutible o ítem defectuoso: ninguno de los sistemas fuertes (GPT, Claude.ai y, si existe, Sonnet solo)
     eligió la clave Y la lectura de la norma la contradice o deja dos opciones igual de sostenibles (lista revisada a
     mano, abajo, con la razón). C1 ⊆ «fallan los tres».
  C2 abstención: el extractor preregistrado no saca letra, o la letra extraída está negada en la propia respuesta
     («Respuesta: B no es correcta; ninguna...»).
  C3 hueco de corpus: la base de la clave no está en los 85 662 pasajes (búsqueda tolerante a palabras pegadas por
     número de artículo y por la frase clave, 11_gold_ranks_58.py).
  C4 fuera del pool de 100: la base existe pero ningún pasaje de algún grupo requerido entra en el pool.
  C5 en el pool, fuera del paquete de 24k (cortado por el reranker o el techo).
  C6 en el paquete, mal leído o mal razonado: toda la base está en el paquete (y en 20/20 casos el modelo la cita o
     la parafrasea) y la letra es otra.
  C7 criterio del modelo equivocado pese a la evidencia: ítems de aplicación sin una fuente que decida (kind
     'aplicacion' en 11); los artículos generales están en el paquete y lo que falla es el criterio jurídico.
Atribución causal: C2 se reasigna por la etapa de su base (corpus / recuperación / generador)."""
import json, re, importlib.util, statistics
from collections import Counter, defaultdict
from pathlib import Path
S = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('m', S/'01_master.py'); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
B, rows, load = m.B, m.rows, m.load
g = json.load(open(S/'gold58.json'))

C1 = {  # razón de la revisión manual (norma en el corpus salvo indicación)
 'notarial-2026-11-08-Q26': 'LGS 383 da oposición al acreedor en la escisión (A es cierta); la LGS no la da en la transformación (B es la incorrecta)',
 'notarial-2026-11-08-Q44': 'B y C son ambas incorrectas (LGS 265 no limita a personas naturales; art. 270 administración individual)',
 'notarial-2025-11-16-Q10': 'las tres opciones describen el consorcio, no la asociación en participación (LGS 440-447): E es defendible',
 'notarial-2025-11-16-Q34': 'clave D («todas») imposible: LGS 187, el gerente puede ser removido en cualquier momento (C falsa)',
 'notarial-2025-11-16-Q56': 'Const. 162: «proponer medidas» y «supervisar los deberes de la administración» encajan; ítem ambiguo',
 'jnj-2024-conv001-P1-Q06': 'NLPT 21 admite prueba extemporánea: la clave D («no existen excepciones») contradice la norma',
 'jnj-2024-conv001-P1-Q22': 'creer lícito el aborto por la ley belga es error de prohibición (CP 14, 2.º párr.), no error de tipo (clave B)',
}
NEGATED = {'jnj-2024-conv006-M18-Q29': 'Respuesta: B no es correcta; ninguna de las alternativas queda sustentada'}
FAMILY = lambda r: 'notarial' if r['family'] == 'notarial' else ('JNJ 2025' if r['exam'].startswith('jnj-2025') else 'JNJ 2024')
CAT = {'C1': 'clave discutible / ítem defectuoso', 'C2': 'abstención', 'C3': 'hueco de corpus', 'C4': 'fuera del pool de 100',
       'C5': 'en el pool, cortado (reranker/techo)', 'C6': 'en el paquete, mal leído o razonado', 'C7': 'criterio del modelo (aplicación)'}

def classify(i):
    r = rows[i]; o = g[i]
    if i in C1: return 'C1'
    if r['ATX-SONNET'] is None or i in NEGATED: return 'C2'
    if o['kind'] == 'aplicacion': return 'C7'
    return {0: 'C3', 1: 'C4', 2: 'C5', 3: 'C6'}[o['stage']]

def cause(i, c):
    if c == 'C1': return 'clave'
    st = g[i]['stage'] if g[i]['kind'] == 'norma' else 3
    if c == 'C2': return {0: 'corpus', 1: 'recuperación', 2: 'recuperación', 3: 'generador'}[st]
    return {'C3': 'corpus', 'C4': 'recuperación', 'C5': 'recuperación', 'C6': 'generador', 'C7': 'generador'}[c]

HEDGE = re.compile(r'(los pasajes|el pasaje|el snapshot|ningún pasaje)\s+(aportados?\s+)?no\s+(\w+\s+){0,2}(enuncia|dice|menciona|sustenta|aporta|incluye|contiene|indica|precisa|califica|desarrolla|transcribe|permite|reproduce|recoge)'
                   r'|literalmente|no coincide con la redacci|por descarte|tentativ|es una inferencia|se infiere', re.I)

if __name__ == '__main__':
    err = [i for i, r in rows.items() if not r['ATX-SONNET_ok']]
    cls = {i: classify(i) for i in err}; cau = {i: cause(i, cls[i]) for i in err}
    json.dump({i: {'cat': cls[i], 'cause': cau[i], 'stage': g[i]['stage_name'], 'base': g[i]['base']} for i in err},
              open(S/'classification58.json', 'w'), ensure_ascii=False, indent=1)
    print('== 1. Categorías excluyentes de los 58 errores')
    for c in CAT:
        L = [i for i in err if cls[i] == c]
        print(f'{c} {CAT[c]}: {len(L)}  | familias {dict(Counter(FAMILY(rows[i]) for i in L))} | S0 acierta {sum(1 for i in L if rows[i]["SONNET-0_ok"])}/{sum(1 for i in L if rows[i]["in_s0_half"])} | GPT {sum(rows[i]["CHAT-GPT-0_ok"] for i in L)} CL {sum(rows[i]["CHAT-CL-0_ok"] for i in L)}')
        for i in L: print(f'     {i} key={rows[i]["key"]} ATX={rows[i]["ATX-SONNET"]} S0={rows[i]["SONNET-0"]} GPT={rows[i]["CHAT-GPT-0"]} CL={rows[i]["CHAT-CL-0"]} | {g[i]["stage_name"]} | {C1.get(i) or g[i]["base"]}')
    print('\n== abstenciones (C2) por etapa de su base:', Counter(g[i]['stage_name'] for i in err if cls[i] == 'C2'))
    print('== atribución causal:', Counter(cau.values()))
    for k in ('clave', 'corpus', 'recuperación', 'generador'):
        L = [i for i in err if cau[i] == k]; h = [i for i in L if rows[i]['in_s0_half']]
        print(f'   {k:13s} n={len(L):2d} GPT ok {sum(rows[i]["CHAT-GPT-0_ok"] for i in L)} CL ok {sum(rows[i]["CHAT-CL-0_ok"] for i in L)} algún chat {sum(1 for i in L if rows[i]["CHAT-GPT-0_ok"] or rows[i]["CHAT-CL-0_ok"])} | S0 ok {sum(rows[i]["SONNET-0_ok"] for i in h)}/{len(h)}')
    print('\n== por familia: errores y causa')
    for f in ('notarial', 'JNJ 2025', 'JNJ 2024'):
        L = [i for i in err if FAMILY(rows[i]) == f]; n = sum(1 for r in rows.values() if FAMILY(r) == f)
        print(f'  {f}: {len(L)} errores de {n} ítems | categorías {dict(sorted(Counter(cls[i] for i in L).items()))} | causa {dict(Counter(cau[i] for i in L))}')
    # 2. discordancias ATX vs S0
    half = [i for i, r in rows.items() if r['in_s0_half']]
    s0only = [i for i in half if rows[i]['SONNET-0_ok'] and not rows[i]['ATX-SONNET_ok']]
    atxonly = [i for i in half if rows[i]['ATX-SONNET_ok'] and not rows[i]['SONNET-0_ok']]
    print('\n== 2. S0 acierta y ATX falla (%d):' % len(s0only), dict(Counter(cls[i] for i in s0only)), '| soporte', dict(Counter(rows[i]['support'] for i in s0only)))
    print('   ATX acierta y S0 falla (%d): soporte' % len(atxonly), dict(Counter(rows[i]['support'] for i in atxonly)), '| aviso de insuficiencia', sum(bool(rows[i]['insufficiency']) for i in atxonly))
    # marcadores de literalismo / necesidad de pasaje en la respuesta de ATX
    def hedged(i):
        a = load(B/'responses/ATX-SONNET'/f'{i}.json'); pr = a.get('parsed') or {}
        return bool(HEDGE.search((pr.get('answer') or '') + ' ' + (pr.get('insufficiency') or '')))
    H = {i: hedged(i) for i in rows}
    for name, sel in (('ATX acierta', lambda i: rows[i]['ATX-SONNET_ok']), ('ATX falla', lambda i: not rows[i]['ATX-SONNET_ok']),
                      ('S0 acierta y ATX falla', lambda i: i in s0only), ('ATX acierta y S0 falla', lambda i: i in atxonly),
                      ('mitad, ambos aciertan', lambda i: i in half and rows[i]['ATX-SONNET_ok'] and rows[i]['SONNET-0_ok'])):
        L = [i for i in rows if sel(i)]; print(f'   marcador de literalismo en la respuesta de ATX — {name}: {sum(H[i] for i in L)}/{len(L)} = {100*sum(H[i] for i in L)/len(L):.0f}%')
    L = [i for i in rows if H[i]]; print(f'   exactitud de ATX con marcador {sum(rows[i]["ATX-SONNET_ok"] for i in L)}/{len(L)}; sin marcador {sum(rows[i]["ATX-SONNET_ok"] for i in rows if not H[i])}/{sum(1 for i in rows if not H[i])}')
    Lh = [i for i in half if H[i]]; print(f'   mitad con marcador: ATX {sum(rows[i]["ATX-SONNET_ok"] for i in Lh)}/{len(Lh)}  S0 {sum(rows[i]["SONNET-0_ok"] for i in Lh)}/{len(Lh)}; sin marcador: ATX {sum(rows[i]["ATX-SONNET_ok"] for i in half if not H[i])} S0 {sum(rows[i]["SONNET-0_ok"] for i in half if not H[i])} de {sum(1 for i in half if not H[i])}')
    # selectores híbridos ATX/S0 (exploratorios: reglas fijadas aquí, pero sobre ítems con clave abierta)
    pick = lambda i, use_s0: rows[i]['SONNET-0_ok'] if use_s0 else rows[i]['ATX-SONNET_ok']
    for name, rule in (('ATX salvo aviso de insuficiencia → S0', lambda i: bool(rows[i]['insufficiency'])),
                       ('ATX salvo abstención → S0', lambda i: rows[i]['ATX-SONNET'] is None),
                       ('ATX salvo marcador de literalismo → S0', lambda i: H[i]),
                       ('ATX salvo (aviso o marcador) → S0', lambda i: H[i] or bool(rows[i]['insufficiency']))):
        print(f'   híbrido «{name}» en la mitad: {sum(pick(i, rule(i)) for i in half)}/212 (ATX 187, S0 186, oráculo {sum(1 for i in half if rows[i]["ATX-SONNET_ok"] or rows[i]["SONNET-0_ok"])})')
    # 3. fallan los tres
    three = [i for i, r in rows.items() if not (r['ATX-SONNET_ok'] or r['CHAT-GPT-0_ok'] or r['CHAT-CL-0_ok'])]
    print('\n== 3. fallan los tres (%d):' % len(three), dict(Counter(cls[i] for i in three)))
    print('   misma letra errónea en los tres:', sum(1 for i in three if rows[i]['ATX-SONNET'] == rows[i]['CHAT-GPT-0'] == rows[i]['CHAT-CL-0']))
    # 4. JNJ 2024
    j24 = [i for i, r in rows.items() if FAMILY(r) == 'JNJ 2024']
    print('\n== 4. JNJ 2024: soporte', dict(Counter(rows[i]['support'] for i in j24)), '| aviso', sum(bool(rows[i]['insufficiency']) for i in j24), '| abst', sum(rows[i]['ATX-SONNET'] is None for i in j24))
    for f in ('notarial', 'JNJ 2025', 'JNJ 2024'):
        L = [i for i, r in rows.items() if FAMILY(r) == f]
        qw = statistics.median(len(m.items[[x['item_id'] for x in m.items].index(i)]['prompt'].split()) for i in L)
        print(f'   {f}: palabras de la pregunta p50 {qw} | casos con relato (contexto o >120 palabras de enunciado) {sum(1 for i in L if len((m.qraw[i].get("context") or "") + m.qraw[i]["stem"]) > 700)}/{len(L)} | marcador {sum(H[i] for i in L)}/{len(L)} | penal (pregunta menciona delito/penal) {sum(1 for i in L if re.search(r"delito|penal|imputad", m.qraw[i]["stem"] + (m.qraw[i].get("context") or ""), re.I))}')
    for f in ('notarial', 'JNJ 2025', 'JNJ 2024'):
        L = [i for i, r in rows.items() if FAMILY(r) == f]
        for grp, sel in (('relato largo', lambda i: len((m.qraw[i].get("context") or "") + m.qraw[i]["stem"]) > 700), ('corta', lambda i: len((m.qraw[i].get("context") or "") + m.qraw[i]["stem"]) <= 700)):
            K = [i for i in L if sel(i)]
            if K: print(f'   {f} {grp}: n={len(K)} ATX {sum(rows[i]["ATX-SONNET_ok"] for i in K)} GPT {sum(rows[i]["CHAT-GPT-0_ok"] for i in K)} CL {sum(rows[i]["CHAT-CL-0_ok"] for i in K)} S0 {sum(rows[i]["SONNET-0_ok"] for i in K if rows[i]["in_s0_half"])}/{sum(1 for i in K if rows[i]["in_s0_half"])}')
    # 6. hueco con los chats en la mitad
    for c in ('CHAT-GPT-0', 'CHAT-CL-0'):
        a = sum(rows[i]['ATX-SONNET_ok'] for i in half); s = sum(rows[i]['SONNET-0_ok'] for i in half); x = sum(rows[i][c + '_ok'] for i in half)
        print(f'\n== 6. mitad (n=212): {c} {x}; ATX {a} ({100*(a-x)/212:+.1f} pp); S0 {s} ({100*(s-x)/212:+.1f} pp) → RAG neto {100*(a-s)/212:+.1f} pp; modelo+producto {100*(s-x)/212:+.1f} pp')
        print(f'   424 ítems: ATX − {c} = {100*(sum(r["ATX-SONNET_ok"] for r in rows.values()) - sum(r[c+"_ok"] for r in rows.values()))/424:+.1f} pp; solo-chat {sum(1 for r in rows.values() if r[c+"_ok"] and not r["ATX-SONNET_ok"])} / solo-ATX {sum(1 for r in rows.values() if r["ATX-SONNET_ok"] and not r[c+"_ok"])}')
        so = [i for i in err if rows[i][c + '_ok']]
        print(f'   los {len(so)} errores de ATX que {c} acierta, por causa: {dict(Counter(cau[i] for i in so))}')
