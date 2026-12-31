"""Extrai do jogo tudo o que o pipeline lê, já com a prioridade do jogo aplicada e os nomes em maiúsculas.

Uso: python pipeline/extrair.py [--tudo]
Ordem (a de cima perde): master.dat, patch000.dat, arquivos soltos em data/. O resultado vai para extraido/
com o mesmo layout do Fallout 1 (extraido/TEXT/ENGLISH/DIALOG/X.MSG, extraido/SOUND/SPEECH/<PASTA>/X.ACM...),
para msg_json.py, validar_msg.py, arte.py, gerar_lip.py e remixar_mve.py funcionarem sem saber de DAT2.
Também grava extraido/acm-por-pasta.json (pasta de fala -> sons) e extraido/origem.json (de qual fonte veio
cada arquivo). O f2_res.dat (patch de alta resolução) vai à parte, para extraido/F2_RES/.
Sem --tudo, extrai só texto, interface, vídeos, fala, fontes e a paleta.
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import dat2  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
JOGO = Path(os.environ.get('FALLOUT_DIR', 'C:/Program Files (x86)/Steam/steamapps/common/Fallout 2'))
EXT = RAIZ / 'extraido'
PREFIXOS = ('text/', 'art/intrface/', 'art/cuts/', 'art/heads/', 'sound/speech/', 'color.pal', 'font')


def quer(nome):
    return '--tudo' in sys.argv or nome.lower().startswith(PREFIXOS)


def main():
    escolhido = {}  # nome normalizado -> (fonte, leitor)
    for fonte in ('master.dat', 'patch000.dat'):
        dat = JOGO / fonte
        for e in dat2.indice(dat):
            if quer(e[0]):
                escolhido[e[0].upper()] = (fonte, lambda d=dat, e=e: dat2.ler(d, e))
    soltos = JOGO / 'data'
    for f in soltos.rglob('*'):
        rel = f.relative_to(soltos).as_posix()
        if f.is_file() and quer(rel):
            escolhido[rel.upper()] = ('data/', lambda f=f: f.read_bytes())
    origem, speech = {}, {}
    for nome, (fonte, ler) in sorted(escolhido.items()):
        alvo = EXT / nome
        alvo.parent.mkdir(parents=True, exist_ok=True)
        alvo.write_bytes(ler())
        origem[nome] = fonte
        p = nome.split('/')
        if p[0] == 'SOUND' and p[1] == 'SPEECH' and nome.endswith('.ACM'):
            speech.setdefault(p[2], []).append(Path(p[-1]).stem)
    json.dump(origem, open(EXT / 'origem.json', 'w', encoding='utf8'), indent=0)
    json.dump({k: sorted(v) for k, v in sorted(speech.items())}, open(EXT / 'acm-por-pasta.json', 'w', encoding='utf8'), indent=0)
    res = JOGO / 'f2_res.dat'
    if res.exists():
        for e in dat2.indice(res):
            alvo = EXT / 'F2_RES' / e[0].upper()
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(dat2.ler(res, e))
    por_fonte = {}
    for f in origem.values():
        por_fonte[f] = por_fonte.get(f, 0) + 1
    print(f'{len(origem)} arquivos em extraido/ ({por_fonte}); {len(speech)} pastas de fala')


if __name__ == '__main__':
    main()
