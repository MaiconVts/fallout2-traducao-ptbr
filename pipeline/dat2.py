"""Leitor de arquivos .DAT do Fallout 2 (formato DAT2: índice no fim do arquivo, compressão zlib).

Uso:
  python pipeline/dat2.py listar <arquivo.dat> [filtro]          # nome, tamanho, comprimido
  python pipeline/dat2.py extrair <arquivo.dat> <destino> [filtro]  # filtro: trecho do caminho, sem caixa
Estrutura: últimos 8 bytes = tamanho do índice (u32) e tamanho do arquivo (u32). O índice começa com o
número de arquivos (u32); cada entrada tem tamanho do nome (u32), nome, tipo (u8: 1 = zlib), tamanho real,
tamanho comprimido e posição (u32 cada).
"""
import struct
import sys
import zlib
from pathlib import Path


def indice(dat):
    with open(dat, 'rb') as f:
        f.seek(-8, 2)
        tam_indice, tam_arq = struct.unpack('<II', f.read(8))
        f.seek(tam_arq - tam_indice - 8)
        n, = struct.unpack('<I', f.read(4))
        ents = []
        for _ in range(n):
            ln, = struct.unpack('<I', f.read(4))
            nome = f.read(ln).decode('cp1252')
            tipo, real, comp, pos = struct.unpack('<BIII', f.read(13))
            ents.append((nome.replace('\\', '/'), tipo, real, comp, pos))
    return ents


def ler(dat, ent):
    nome, tipo, real, comp, pos = ent
    with open(dat, 'rb') as f:
        f.seek(pos)
        b = f.read(comp if tipo else real)
    return zlib.decompress(b) if tipo else b


def main():
    cmd, dat = sys.argv[1], sys.argv[2]
    if cmd == 'listar':
        filtro = (sys.argv[3] if len(sys.argv) > 3 else '').lower()
        for e in indice(dat):
            if filtro in e[0].lower():
                print(f'{e[0]}\t{e[2]}\t{"zlib" if e[1] else "-"}')
    elif cmd == 'extrair':
        dest = Path(sys.argv[3])
        filtro = (sys.argv[4] if len(sys.argv) > 4 else '').lower()
        n = 0
        for e in indice(dat):
            if filtro in e[0].lower():
                alvo = dest / e[0]
                alvo.parent.mkdir(parents=True, exist_ok=True)
                b = ler(dat, e)
                assert len(b) == e[2], e[0]
                alvo.write_bytes(b)
                n += 1
        print(f'{n} arquivos extraídos em {dest}')


if __name__ == '__main__':
    main()
