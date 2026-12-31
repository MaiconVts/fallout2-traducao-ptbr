"""Monta a pasta pacote/DATA (texto, dublagem, vídeos e interface).

Uso: python pipeline/empacotar.py [--sem voz1,voz2]
--sem deixa de fora vozes a regravar (e os vídeos delas): o jogo toca o original nessas falas.
A pasta pacote/ do repositório é o pacote: DATA/ mais os instaladores. No fim, confere se nada falta:
cada voz com .ACM e .LIP (o Narrador só .ACM),
um .msg montado para cada JSON de trabalho.
"""
import json
import shutil
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'pipeline'))
from cortar_todos import PASTA  # voz -> pasta do jogo em SOUND/SPEECH
from remixar_mve import CFG  # vídeo -> voz


def copiar(origem, destino, padrao='*'):
    n = 0
    for f in sorted(origem.rglob(padrao)):
        if f.is_file():
            alvo = destino / f.relative_to(origem)
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, alvo)
            n += 1
    return n


def main():
    sem = set(sys.argv[sys.argv.index('--sem') + 1].split(',')) if '--sem' in sys.argv else set()
    if sem - set(PASTA):
        sys.exit(f'--sem: voz desconhecida {sorted(sem - set(PASTA))}')
    pac = RAIZ / 'pacote'
    data = pac / 'DATA'
    if data.exists():
        shutil.rmtree(data)
    erros, cont = [], {}
    cont['texto'] = copiar(RAIZ / 'traducao' / 'saida', data / 'TEXT' / 'PORTUGUESE')
    cont['extras'] = copiar(RAIZ / 'traducao' / 'extra', data / 'TEXT' / 'PORTUGUESE')
    cont['acm'] = cont['lip'] = 0
    # cada som vai para a pasta onde está o original (o Hakunin usa HAKUN e HAKU2; POWER tem três personagens)
    origem = {s.upper(): pasta for pasta, sons in json.load(open(RAIZ / 'extraido' / 'acm-por-pasta.json')).items() for s in sons}
    for voz, pasta in sorted(PASTA.items()):
        if voz in sem:
            continue
        d = RAIZ / 'dublagem' / voz
        a = l = 0
        # acm-fallout1: finais herdados do Fallout 1 (áudio reaproveitado de lá), só do Narrador
        for f in sorted((d / 'acm').glob('*.ACM')) + sorted((d / 'acm-fallout1').glob('*.ACM')) + ([] if voz == 'narrador' else sorted((d / 'lip').glob('*.LIP'))):
            alvo = data / 'SOUND' / 'SPEECH' / origem.get(f.stem.upper(), pasta) / f.name
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, alvo)
            a += f.suffix.upper() == '.ACM'
            l += f.suffix.upper() == '.LIP'
        if not a or (voz != 'narrador' and l != a):
            erros.append(f'{voz}: {a} ACM, {l} LIP')
        cont['acm'] += a
        cont['lip'] += l
    fora = {c['arq'] for c in CFG.values() if c['voz'] in sem}
    videos = sorted(f for f in (RAIZ / 'dublagem' / 'videos').glob('*.MVE') if f.stem.upper() not in fora)
    for f in videos:
        (data / 'ART' / 'CUTS').mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, data / 'ART' / 'CUTS' / f.name)
    cont['videos'] = len(videos)
    cont['telas'] = copiar(RAIZ / 'traducao' / 'arte-saida', data)
    esperado = {'texto': len(list((RAIZ / 'traducao' / 'trabalho').rglob('*.json')))}
    erros += [f'{k}: {cont[k]} (esperado {v})' for k, v in esperado.items() if cont[k] != v]
    print('Conteúdo:', ', '.join(f'{k} {v}' for k, v in cont.items()))
    if erros:
        sys.exit('ERRO, pacote incompleto:\n  ' + '\n  '.join(erros))
    if sem:
        print('PACOTE PARCIAL, ficaram de fora:', ', '.join(sorted(sem)))


if __name__ == '__main__':
    main()
