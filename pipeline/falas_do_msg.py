"""Gera dublagem/<pasta>/falas.json a partir do texto final (traducao/trabalho/DIALOG/<ARQ>.MSG.json).

Uso: python pipeline/falas_do_msg.py [<pasta> ...]     (sem argumento: todos de PERSONAGENS)
- uma fala por som (texto da primeira ocorrência, ordem do arquivo);
- números por extenso; rubricas "[Gizmo ri.]" saem do texto e vão para o estilo;
- o estilo de uma fala já existente no falas.json antigo (mesmo som) é mantido.
"""
import json
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
# pasta -> arquivo DIALOG
PERSONAGENS = {
    'sulik': 'KCSULIK', 'myron': 'NHMYRON', 'lynette': 'VCLYNETT', 'presidente': 'QHPRZRCH', 'marcus': 'HCMARCUS',
    'harold': 'GCHAROLD', 'hakunin': 'AHHAKUN', 'tandi': 'SHTANDI', 'anciao': 'AHELDER', 'frank': 'QCFRANK',
    # os três usam a cabeça de armadura atômica do Enclave (pasta POWER), mas são pessoas diferentes
    'oficial_enclave': 'GCPACOFF', 'sargento': 'CCDRILL', 'guarda_portao': 'CCGGUARD',
}
# falas de vídeo ditas pela mesma pessoa: vão no mesmo pedido (um vídeo = uma fala, som VIDEO_<vídeo>_1)
VIDEOS = {'hakunin': ['ARTIMER1', 'ARTIMER2', 'ARTIMER3', 'ARTIMER4', 'AFAILED'], 'anciao': ['ELDER']}

U = ['zero', 'um', 'dois', 'três', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze',
     'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove']
D = ['', '', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa']
C = ['', 'cento', 'duzentos', 'trezentos', 'quatrocentos', 'quinhentos', 'seiscentos', 'setecentos', 'oitocentos', 'novecentos']


def extenso(n):
    if n < 20:
        return U[n]
    if n < 100:
        return D[n // 10] + ('' if n % 10 == 0 else ' e ' + U[n % 10])
    if n == 100:
        return 'cem'
    if n < 1000:
        return C[n // 100] + ('' if n % 100 == 0 else ' e ' + extenso(n % 100))
    if n < 1_000_000:
        m, r = divmod(n, 1000)
        cab = 'mil' if m == 1 else extenso(m) + ' mil'
        if r == 0:
            return cab
        return cab + (' e ' if r < 100 or r % 100 == 0 else ' ') + extenso(r)
    if n < 1_000_000_000:
        m, r = divmod(n, 1_000_000)
        cab = ('um milhão' if m == 1 else extenso(m) + ' milhões')
        return cab if r == 0 else cab + (' e ' if r < 1000 else ' ') + extenso(r)
    return str(n)


def numeros(t):
    t = re.sub(r'\$\s?(\d{1,3}(?:\.\d{3})+|\d+)',
               lambda m: (lambda n: extenso(n) + (' dólar' if n == 1 else ' dólares'))(int(m.group(1).replace('.', ''))), t)
    t = re.sub(r'(\d+)%', lambda m: extenso(int(m.group(1))) + ' por cento', t)
    t = re.sub(r'(?<![\w.])(\d{1,3}(?:\.\d{3})+|\d+)(?![\w])', lambda m: extenso(int(m.group(1).replace('.', ''))), t)
    return t


def adaptar(pt):
    pt = re.sub(r'\*([^*]+)\*', r'\1', pt)  # *ênfase* do original: o TTS não deve ler o asterisco
    rub = list(dict.fromkeys(r.strip(' .') for r in re.findall(r'\[([^\]]*)\]', pt)))
    t = re.sub(r'\s*\[[^\]]*\]\s*', ' ', pt)
    t = numeros(re.sub(r'\s+([,.;:!?])', r'\1', re.sub(r'\s+', ' ', t))).strip()
    return t, rub


# fora do pedido principal: sobras do Fallout 1 (áudio reaproveitado de lá) e os NAR_EXTRAS
NAR_FORA = {f'NAR_{n}' for n in (2, 3, *range(7, 47))} | {'NAR_SF2A', 'NAR_SF2B', 'NAR_SF2C', 'NAR_JDD2', 'NAR_JDD7', 'NAR_JDD8'}

NAR_EXTRAS = ['NAR_SF2A', 'NAR_SF2B', 'NAR_SF2C', 'NAR_JDD2', 'NAR_JDD7', 'NAR_JDD8']


def gerar_narrador():
    """Finais, mortes e a narração do CREDITS.MVE num falas.json só: um pedido por voz."""
    cuts = RAIZ / 'traducao' / 'trabalho' / 'CUTS'

    def texto(arq):
        ents = json.load(open(arq, encoding='utf8'))['entradas']
        if any(e['en'].strip() and not e['pt'].strip() for e in ents):
            sys.exit(f'narrador: {arq.name} sem tradução')
        return adaptar(' '.join(e['pt'].strip() for e in ents if e['pt'].strip()))[0]

    nomes = sorted((a.name.split('.')[0] for a in cuts.glob('NAR_*.TXT.json')),
                   key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', n)])
    estilo = 'conforme o sentido e a emoção da fala'
    falas = [{'som': 'VIDEO_CREDITS_1', 'estilo': estilo, 'texto': texto(cuts / 'CREDITS.SVE.json')}]
    falas += [{'som': n, 'estilo': estilo, 'texto': texto(cuts / f'{n}.TXT.json')} for n in nomes if n not in NAR_FORA]
    destino = RAIZ / 'dublagem' / 'narrador' / 'falas.json'
    destino.parent.mkdir(parents=True, exist_ok=True)
    json.dump({'_nota': 'Finais, mortes (CUTS/NAR_*.TXT) e CREDITS.SVE, gravados num pedido só.', 'falas': falas},
              open(destino, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print(f'narrador: {len(falas)} falas, {sum(len(x["texto"].split()) for x in falas)} palavras')
    # nunca tocados pelo jogo (finais desativados e mortes sem .ACM): pedido à parte, pasta própria
    extras = [{'som': n, 'estilo': estilo, 'texto': texto(cuts / f'{n}.TXT.json')} for n in NAR_EXTRAS]
    destino = RAIZ / 'dublagem' / 'narrador_extras' / 'falas.json'
    destino.parent.mkdir(parents=True, exist_ok=True)
    json.dump({'_nota': 'Textos do Narrador que o jogo não toca.', 'falas': extras},
              open(destino, 'w', encoding='utf8'), ensure_ascii=False, indent=1)


def gerar(pasta):
    arq = PERSONAGENS[pasta]
    ents = json.load(open(RAIZ / 'traducao' / 'trabalho' / 'DIALOG' / f'{arq}.MSG.json', encoding='utf8'))['entradas']
    destino = RAIZ / 'dublagem' / pasta / 'falas.json'
    antigo = {}
    if destino.exists():
        antigo = {x['som'].upper(): x.get('estilo', '').split('; incluir de forma audível:')[0].split('; comece dizendo a palavra')[0] for x in json.load(open(destino, encoding='utf8'))['falas']}
    falas, vistos = [], set()
    for e in ents:
        som = e['som'].strip()
        if not som or som.upper() in vistos or not e['pt'].strip():
            continue
        vistos.add(som.upper())
        texto, rub = adaptar(e['pt'])
        if not re.search(r'\w', texto):
            continue
        estilo = antigo.get(som.upper()) or 'conforme o sentido e a emoção da fala'
        if rub:
            estilo += '; incluir de forma audível: ' + '; '.join(rub)
        if re.match(r'(?i)n[ãa]o\b', texto):  # o TTS às vezes engole o "Não" inicial (ARA_1B, HROLD54)
            estilo += "; comece dizendo a palavra 'Não' com clareza, sem omiti-la"
        falas.append({'som': som, 'estilo': estilo, 'texto': texto})
    for video in VIDEOS.get(pasta, []):
        linhas = json.load(open(RAIZ / 'traducao' / 'trabalho' / 'CUTS' / f'{video}.SVE.json', encoding='utf8'))['entradas']
        if any(e['en'].strip() and not e['pt'].strip() for e in linhas):
            sys.exit(f'{pasta}: {video}.SVE sem tradução')
        texto = adaptar(' '.join(e['pt'].strip() for e in linhas if e['pt'].strip()))[0]
        falas.append({'som': f'VIDEO_{video}_1', 'estilo': 'conforme o sentido e a emoção da fala', 'texto': texto})
    destino.parent.mkdir(parents=True, exist_ok=True)
    json.dump({'_nota': f'Gerado de traducao/trabalho/DIALOG/{arq}.MSG.json por pipeline/falas_do_msg.py. '
                        "'som' = arquivo em SOUND/SPEECH/<pasta do jogo>/<som>.ACM.", 'falas': falas},
              open(destino, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    print(f'{pasta}: {len(falas)} falas, {sum(len(x["texto"].split()) for x in falas)} palavras')


if __name__ == '__main__':
    for p in (sys.argv[1:] or ['narrador', *PERSONAGENS]):
        gerar_narrador() if p == 'narrador' else gerar(p)
