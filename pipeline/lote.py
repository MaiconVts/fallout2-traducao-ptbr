"""Formato enxuto para traduzir e revisar um arquivo sem reescrever o JSON.

Uso:
  python pipeline/lote.py ver <REL> [--pt] [--de N --ate M]
      imprime "i|som|inglês" (com --pt: "i|som|inglês|português"); quebra de linha do original vira espaço.
  python pipeline/lote.py aplicar <REL> <arquivo.txt>
      arquivo em UTF-8 com linhas "i|português"; grava em "pt" e lista o que ainda falta.
REL: DIALOG/KCSULIK.MSG, CUTS/ELDER.SVE
"""
import argparse
import json
import re
import sys
from pathlib import Path

TRABALHO = Path(__file__).resolve().parent.parent / 'traducao' / 'trabalho'


def uma_linha(t):
    return re.sub(r'\s*[\r\n]+\s*', ' ', t)


def com_bordas(en, pt):
    """O jogo concatena algumas falas: os espaços das pontas do inglês são mantidos."""
    return en[:len(en) - len(en.lstrip(' '))] + pt.strip() + en[len(en.rstrip(' ')):]


def main():
    sys.stdout.reconfigure(encoding='utf8')
    ap = argparse.ArgumentParser()
    ap.add_argument('acao', choices=['ver', 'aplicar'])
    ap.add_argument('rel')
    ap.add_argument('arquivo', nargs='?')
    ap.add_argument('--pt', action='store_true')
    ap.add_argument('--de', type=int, default=0)
    ap.add_argument('--ate', type=int, default=10**9)
    a = ap.parse_args()
    caminho = TRABALHO / (a.rel + '.json')
    dados = json.load(open(caminho, encoding='utf8'))
    ents = dados['entradas']
    if a.acao == 'ver':
        for e in ents:
            if e['en'].strip() and a.de <= e['i'] <= a.ate:
                print('|'.join([str(e['i']), e['som'], uma_linha(e['en'])] + ([e['pt']] if a.pt else [])))
        return
    por_i = {e['i']: e for e in ents}
    erros, n = [], 0
    for linha in Path(a.arquivo).read_text(encoding='utf-8-sig').splitlines():
        if not linha.strip():
            continue
        i, sep, pt = linha.partition('|')
        if not sep or not i.strip().isdigit() or int(i) not in por_i:
            erros.append(f'linha ignorada: {linha[:80]}')
            continue
        try:
            pt.encode('cp1252')
        except UnicodeEncodeError:
            erros.append(f'{i}: caractere fora do cp1252')
            continue
        if '{' in pt or '}' in pt:
            erros.append(f'{i}: chave no texto')
            continue
        por_i[int(i)]['pt'] = com_bordas(por_i[int(i)]['en'], pt)
        n += 1
    json.dump(dados, open(caminho, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
    faltam = [e['i'] for e in ents if e['en'].strip() and not e['pt'].strip()]
    print(f'{a.rel}: {n} aplicadas, {len(faltam)} sem tradução {faltam[:30]}')
    for x in erros:
        print(x)


if __name__ == '__main__':
    main()
