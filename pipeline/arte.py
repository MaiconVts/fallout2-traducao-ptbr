"""Arte do jogo: extrai FRM do MASTER.DAT, converte FRM<->PNG e gera a versão PT.
Uso (Python com numpy e PIL):
  arte.py extrair      -> extraido/arte/frm/**.FRM e .PAL (master, patch000, f2_res, data/art) e COLOR.PAL
  arte.py folhas [PASTA...] -> folhas de contato em extraido/arte/folhas/
  arte.py gerar        -> aplica traducao/arte.json, grava FRM em traducao/arte-saida/ e comparações
  arte.py achar ARQ [quadro limiar modo folga_x folga_y x0 y0 x1 y1] -> caixas de texto candidatas
  arte.py verificar    -> confere a saída (cabeçalho, área editada, PNG->FRM->PNG)
  arte.py volta        -> teste ida e volta PNG->FRM->PNG em toda a pasta INTRFACE
"""
import struct, sys, os, json, glob
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dat2  # noqa: E402

RAIZ = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
JOGO = os.environ.get("FALLOUT_DIR", "C:/Program Files (x86)/Steam/steamapps/common/Fallout 2")
EXT = os.path.join(RAIZ, "extraido", "arte")
PASTAS = ("ART/INTRFACE", "ART/SKILLDEX", "ART/INVEN", "ART/MISC", "ART/SCENERY", "ART/ITEMS",
          "ART/WALLS", "ART/TILES", "ART/BACKGRND")  # ajustável; splash é .RIX e heads não têm texto

# ---------- FRM ----------
def ler_frm(b):
    ver, fps, af, nq = struct.unpack(">IHHH", b[0:10])
    # deslocamentos X/Y por direção: 6+6 int16; tamanho de dados por direção: 6 uint32 em 0x18; 0x2E..
    xs = struct.unpack(">6h", b[10:22]); ys = struct.unpack(">6h", b[22:34])
    offs = struct.unpack(">6I", b[34:58]); tam = struct.unpack(">I", b[58:62])[0]
    dirs = []
    for dr in range(6):
        if dr > 0 and offs[dr] == offs[0]: break
        p = 62 + offs[dr]; qs = []
        for _ in range(nq):
            w, h, n, ox, oy = struct.unpack(">HHIhh", b[p:p+12]); p += 12
            px = np.frombuffer(b[p:p+w*h], np.uint8).reshape(h, w).copy(); p += w*h
            qs.append(dict(w=w, h=h, ox=ox, oy=oy, px=px))
        dirs.append(qs)
    return dict(ver=ver, fps=fps, af=af, nq=nq, xs=xs, ys=ys, offs=offs, tam=tam, dirs=dirs)

def esc_frm(f):
    corpo = bytearray(); offs = []
    for qs in f["dirs"]:
        offs.append(len(corpo))
        for q in qs:
            corpo += struct.pack(">HHIhh", q["w"], q["h"], q["w"]*q["h"], q["ox"], q["oy"]) + q["px"].tobytes()
    while len(offs) < 6: offs.append(offs[0] if len(f["dirs"]) == 1 else 0)
    cab = struct.pack(">IHHH", f["ver"], f["fps"], f["af"], f["nq"]) + struct.pack(">6h", *f["xs"]) + struct.pack(">6h", *f["ys"]) + struct.pack(">6I", *offs) + struct.pack(">I", len(corpo))
    return bytes(cab) + bytes(corpo)

_pals = {}
def paleta(arq=None):
    """COLOR.PAL, ou a .PAL de mesmo nome ao lado do FRM (tela de ajuda e outras telas cheias)."""
    p = os.path.join(EXT, "COLOR.PAL")
    if arq:
        proprio = os.path.join(EXT, "frm", *arq.split("/"))[:-4] + ".PAL"
        if os.path.exists(proprio): p = proprio
    if p not in _pals:
        raw = np.frombuffer(open(p, "rb").read()[:768], np.uint8).reshape(256, 3)
        _pals[p] = np.minimum(raw.astype(np.int32) * 4, 255).astype(np.uint8)
    return _pals[p]

_arq_atual = None   # FRM em edição: decide a paleta usada por máscara, prévia e conferência

def quadro_para_img(px):
    pal = paleta(_arq_atual); rgb = pal[px]
    a = np.where(px == 0, 0, 255).astype(np.uint8)  # índice 0 = transparente
    return Image.fromarray(np.dstack([rgb, a]), "RGBA")

def img_para_indices(img):
    """RGBA -> índices (alfa 0 = 0; demais: cor exata da paleta, senão a mais próxima)."""
    a = np.array(img.convert("RGBA")); pal = paleta(_arq_atual).astype(np.int32)
    out = np.zeros(a.shape[:2], np.uint8)
    flat = a[..., :3].reshape(-1, 3).astype(np.int32)
    cores, inv = np.unique(flat, axis=0, return_inverse=True)
    mapa = np.zeros(len(cores), np.uint8)
    for i, c in enumerate(cores):
        d = ((pal[1:] - c) ** 2).sum(1); mapa[i] = d.argmin() + 1
    out = mapa[inv.reshape(-1)].reshape(a.shape[:2])
    out[a[..., 3] < 128] = 0
    return out

# ---------- comandos ----------
def todos_frm():
    """dict nome-lógico -> bytes (FRM e PAL), na prioridade do jogo: master < patch000 < f2_res < data/ solto."""
    res = {}
    for nome in ("master.dat", "patch000.dat", "f2_res.dat"):
        dat = os.path.join(JOGO, nome)
        for e in dat2.indice(dat):
            k = e[0].upper()
            if k == "COLOR.PAL" or (k.startswith(PASTAS) and k.endswith((".FRM", ".PAL"))):
                res[k] = dat2.ler(dat, e)
    for p in glob.glob(os.path.join(JOGO, "data", "art", "**", "*.*"), recursive=True):
        if p.lower().endswith((".frm", ".pal")):
            rel = os.path.relpath(p, os.path.join(JOGO, "data")).replace("\\", "/").upper()
            res[rel] = open(p, "rb").read()
    return res

def cmd_extrair():
    res = todos_frm()
    os.makedirs(EXT, exist_ok=True)
    for k, b in res.items():
        dst = os.path.join(EXT, "COLOR.PAL" if k == "COLOR.PAL" else os.path.join("frm", k))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, "wb").write(b)
    print(sum(k.endswith(".FRM") for k in res), "FRM")

def cmd_folhas(*pastas, cel=(256, 128), cols=6, lin=8):
    """Folhas de contato: quadro 0 de cada FRM (rótulo = nome e dimensões)."""
    global _arq_atual
    pastas = pastas or ("ART/INTRFACE", "ART/SKILLDEX", "ART/MISC")
    out = os.path.join(EXT, "folhas"); os.makedirs(out, exist_ok=True)
    fonte = ImageFont.load_default()
    for pasta in pastas:
        arqs = sorted(glob.glob(os.path.join(EXT, "frm", *pasta.split("/"), "*")))
        arqs = [a for a in arqs if a.lower().endswith(".frm")]
        por = cols * lin; nome = pasta.split("/")[-1]
        for n in range(0, len(arqs), por):
            folha = Image.new("RGB", (cols * cel[0], lin * (cel[1] + 14)), (40, 40, 60))
            dr = ImageDraw.Draw(folha)
            for k, a in enumerate(arqs[n:n+por]):
                f = ler_frm(open(a, "rb").read()); q = f["dirs"][0][0]
                _arq_atual = os.path.relpath(a, os.path.join(EXT, "frm")).replace("\\", "/")
                im = quadro_para_img(q["px"])
                esc = min(cel[0] / q["w"], cel[1] / q["h"], 4)
                if esc >= 1: esc = int(esc)
                im = im.resize((max(1, int(q["w"] * esc)), max(1, int(q["h"] * esc))), Image.NEAREST if esc >= 1 else Image.LANCZOS)
                x = (k % cols) * cel[0]; y = (k // cols) * (cel[1] + 14)
                folha.paste(im, (x, y + 14), im)
                dr.text((x + 2, y + 1), "%s %dx%d q%d" % (os.path.basename(a), q["w"], q["h"], f["nq"]), fill=(255, 255, 0), font=fonte)
            folha.save(os.path.join(out, "%s_%02d.png" % (nome, n // por)))
    print("folhas em", out)

# ---------- texto ----------
FONTES = {"impact": "C:/Windows/Fonts/impact.ttf", "negrito": "C:/Windows/Fonts/arialbd.ttf",
          "preto": "C:/Windows/Fonts/ariblk.ttf", "bahn": "C:/Windows/Fonts/bahnschrift.ttf"}
ARTE_JSON = os.path.join(RAIZ, "traducao", "arte.json")
SAIDA = os.path.join(RAIZ, "traducao", "arte-saida")

OURO = np.zeros(256, bool); OURO[56:68] = True; OURO[80:83] = True   # rampas dourada e oliva do texto da arte

def mascara_texto(px, caixa, modo="cor", limiar=32):
    """Máscara do texto original dentro da caixa [x,y,w,h].
    modo: 'transp' = tudo que não é índice 0; 'cor' = rampas douradas/olivas; 'escuro'/'claro' = soma RGB <=/>= limiar."""
    x, y, w, h = caixa
    sub = px[y:y+h, x:x+w]
    if modo == "transp":
        return sub != 0
    if modo == "claro":
        return (paleta(_arq_atual)[sub].astype(int).sum(-1) >= limiar) & (sub != 0)
    if modo == "contraste":   # longe da cor mediana da caixa (letras de qualquer cor sobre fundo liso)
        rgb = paleta(_arq_atual)[sub].astype(int); fundo = np.median(rgb[sub != 0], axis=0)
        return (np.abs(rgb - fundo).sum(-1) >= limiar) & (sub != 0)
    if modo == "escuro":
        return (paleta(_arq_atual)[sub].astype(int).sum(-1) <= limiar) & (sub != 0)
    return OURO[sub]

def indice_perto(rgb):
    """Índice da paleta atual mais próximo de uma cor RGB (0 fica de fora: é transparente)."""
    p = paleta(_arq_atual)[1:229].astype(int)   # 229+ são cores animadas/reservadas
    return 1 + int(np.abs(p - np.array(rgb)).sum(-1).argmin())

def preencher(px, caixa, m, expandir=1):
    """Apaga o texto: cada pixel da máscara (dilatada) copia o vizinho de fundo mais próximo."""
    from scipy import ndimage
    x, y, w, h = caixa
    sub = px[y:y+h, x:x+w]
    if m.any() and expandir:
        m = ndimage.binary_dilation(m, iterations=expandir)
    if not m.any(): return sub
    if (sub[~m] == 0).all() or (~m).sum() == 0:
        sub[m] = 0; return sub
    _, (iy, ix) = ndimage.distance_transform_edt(m, return_indices=True)
    sub[:] = sub[iy, ix]
    return sub

def render_texto(txt, H, Wmax, fonte="negrito", espessura=110, compressao_min=0.6):
    """Devolve (cobertura[h,w] de 0 a 1, linha_base) com o texto em altura de maiúscula H, comprimido para caber em Wmax."""
    S = 160
    f = ImageFont.truetype(FONTES.get(fonte, fonte), S)
    cap = f.getbbox("H")[3] - f.getbbox("H")[1]
    big = Image.new("L", (int(f.getlength(txt)) + 40, S * 2), 0)
    ImageDraw.Draw(big).text((20, int(S * 1.3)), txt, font=f, fill=255, anchor="ls")
    bb = big.getbbox()
    big = big.crop((bb[0], 0, bb[2], S * 2))
    fator = H / cap
    wn = big.width * fator
    sx = 1.0
    if wn > Wmax:
        sx = Wmax / wn
        if sx < compressao_min:           # comprime menos e reduz a altura
            fator = fator * (Wmax / wn) / compressao_min; sx = compressao_min
    nw = max(1, round(big.width * fator * sx)); nh = max(1, round(S * 2 * fator))
    img = big.resize((nw, nh), Image.LANCZOS)
    base = round(S * 1.3 * fator)
    # cobertura 0..1 (antialias): meio-tom no limiar "espessura", com borda um pouco mais firme que a linear
    return np.clip((np.array(img, dtype=float) - espessura) / 255 * 1.7 + 0.5, 0, 1), base

def cisalhar(px, inclina, x0, volta=False):
    """Desloca cada coluna em inclina*(x-x0) linhas (sem perda): endireita o letreiro em perspectiva e devolve."""
    for x in range(px.shape[1]):
        d = int(round(inclina * (x - x0)))
        if d: px[:, x] = np.roll(px[:, x], d if volta else -d)

def alargar(q, e):
    """Rótulo solto (FRM só de texto): o quadro pode mudar de largura, como o próprio jogo já faz entre rótulos."""
    novo = np.zeros((q["h"], e["tela"]), np.uint8); w = min(q["w"], e["tela"]); novo[:, :w] = q["px"][:, :w]
    q["px"], q["w"] = novo, e["tela"]

def aplicar(px, e):
    inc = e.get("inclina", 0)
    if not inc: return _aplicar(px, e)
    cisalhar(px, inc, e["caixa"][0])
    r = _aplicar(px, e)
    cisalhar(px, inc, e["caixa"][0], volta=True)
    return r

def suavizar(px, caixa, m, e):
    """Refaz o fundo sob o texto: difusão a partir dos pixels vizinhos que não são letra + grão medido deles."""
    from scipy import ndimage
    x, y, w, h = caixa; pal = paleta(_arq_atual).astype(float)
    y0, y1 = max(0, y - 2), min(px.shape[0], y + h + 2); x0, x1 = max(0, x - 2), min(px.shape[1], x + w + 2)
    sub = px[y0:y1, x0:x1]; dentro = np.zeros(sub.shape, bool)
    mm = ndimage.binary_dilation(np.pad(m, 2), iterations=e.get("expandir", 1))[2:-2, 2:-2]
    if e["suave"] == "tudo": mm = np.ones_like(mm)
    if e.get("contorno"):   # sombra/contorno preto do texto antigo: escuros a até 4 px das letras
        escuro = paleta(_arq_atual)[px[y:y+h, x:x+w]].astype(int).sum(-1) <= e["contorno"]
        mm = mm | (escuro & ndimage.binary_dilation(np.pad(m, 4), iterations=4)[4:-4, 4:-4])
    dentro[y - y0:y - y0 + h, x - x0:x - x0 + w] = mm
    dentro &= sub != 0
    bom = ~dentro & (sub != 0)
    if not bom.any(): return
    rgb = pal[sub]
    perto = ndimage.distance_transform_edt(~bom, return_distances=False, return_indices=True)
    cheio = rgb[perto[0], perto[1]]
    for _ in range(300):
        viz = sum(np.roll(cheio, d, ax) for d in (1, -1) for ax in (0, 1)) / 4
        cheio = np.where(dentro[..., None], viz, rgb)
    liso = ndimage.uniform_filter(cheio, size=(3, 3, 1))
    grao = (rgb - liso)[bom]
    grao = grao[np.abs(grao).sum(-1) <= np.percentile(np.abs(grao).sum(-1), 80)]
    r = np.random.default_rng(3)
    for j, i in zip(*np.where(dentro)):
        sub[j, i] = indice_perto(cheio[j, i] + grao[r.integers(len(grao))] * e.get("grao", 0.7))

def por_linha(px, caixa, e):
    """Placa com fundo em faixas: repinta a caixa linha a linha com os tons de fundo da própria linha.
    linha = "escuro" | "claro" (lado do fundo); pct = fração da linha que é fundo; mediana evita ruído."""
    x, y, w, h = caixa; pal = paleta(_arq_atual).astype(float)
    sub = px[y:y+h, x:x+w]; orig = sub.copy(); r = np.random.default_rng(4); pct = e.get("pct", 0.45)
    for j in range(sub.shape[0]):
        viz = orig[max(0, j - 1):j + 2].ravel(); viz = viz[viz != 0]
        if not len(viz): continue
        viz = viz[np.argsort(pal[viz].sum(-1), kind="stable")]
        n = max(3, int(len(viz) * pct))
        pool = viz[:n] if e["linha"] == "escuro" else viz[-n:]
        meio = pool[len(pool) // 4: max(len(pool) // 4 + 1, 3 * len(pool) // 4)]
        i = orig[j] != 0; sub[j][i] = meio[r.integers(len(meio), size=int(i.sum()))]

def fundo_irmas(e):
    """Pixel a pixel, o 3º quartil de luminosidade entre a tela e as irmãs ([arquivo, dx, dy]): o texto escuro some."""
    global _arq_atual
    x, y, w, h = e["caixa"]; atual = _arq_atual; pilha = []
    for arq, dx, dy in e["limpo"]:
        pilha.append(carregar_frm(arq)["dirs"][0][0]["px"][y+dy:y+dy+h, x+dx:x+dx+w].copy())
    _arq_atual = atual
    pilha = np.stack(pilha)
    lum = np.array(paleta(), dtype=float).reshape(-1, 3)[pilha].sum(axis=-1)
    ordem = np.argsort(lum, axis=0, kind="stable")[int(round(0.75 * (len(pilha) - 1)))]
    return np.take_along_axis(pilha, ordem[None], axis=0)[0]

def _aplicar(px, e):
    """Troca o texto da entrada e em px (modifica no lugar). Devolve o dicionário de diagnóstico."""
    x, y, w, h = e["caixa"]
    modo = e.get("modo", "cor"); lim = e.get("limiar", 32)
    m = mascara_texto(px, e["caixa"], modo, lim)
    if not m.any():
        return {"erro": "texto nao encontrado na caixa"}
    ys, xs = np.where(m); mx0, mx1, my0, my1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    H = e.get("altura") or (my1 - my0)
    cores = px[y:y+h, x:x+w][m]
    if e.get("cor") is not None: cores = np.array(e["cor"])   # índice(s) da paleta para a letra nova
    if e.get("tinta") is not None: cores = np.array([indice_perto(e["tinta"])])   # cor RGB chapada
    if e.get("amostra") or e.get("fundo"):   # textura/sombra: repinta a faixa inteira com o fundo limpo
        if e.get("fundo") == "auto":   # as cores da própria caixa, fora do texto
            from scipy import ndimage
            am = px[y:y+h, x:x+w][~ndimage.binary_dilation(m, iterations=e.get("expandir", 1))][None]; ah = 1
        elif e.get("fundo"): am = np.array([[indice_perto(c) for c in e["fundo"]]]); ah = 1   # cores RGB do fundo
        else:
            ax, ay, aw, ah = e["amostra"]; am = px[ay:ay+ah, ax:ax+aw].copy()
        r2 = np.random.default_rng(2)
        sub = px[y:y+h, x:x+w]
        for j in range(sub.shape[0]):
            fila = am[j % ah]; fila = fila[fila != 0]
            if len(fila):
                i = sub[j] != 0; sub[j][i] = fila[r2.integers(len(fila), size=int(i.sum()))]
        H = e.get("altura") or H
        mx0, mx1, my0 = 0, w, (h - H) // 2; my1 = my0 + H
    elif e.get("linha"):
        por_linha(px, e["caixa"], e)
    elif e.get("suave"):
        suavizar(px, e["caixa"], m, e)
    elif e.get("limpo"):   # fundo limpo tirado de telas irmãs (mesmo botão/placa com outro rótulo)
        px[y:y+h, x:x+w] = fundo_irmas(e)
    else:
        px[y:y+h, x:x+w] = preencher(px, e["caixa"], m, e.get("expandir", 1))
    if e.get("resto"):   # sobra do texto antigo fora da caixa: [x,y,w,h,"vermelho"|"claro"|"escuro",limiar] copia o vizinho limpo
        rx, ry, rw, rh, regra, t = e["resto"]
        rgb = paleta(_arq_atual)[px[ry:ry+rh, rx:rx+rw]].astype(int)
        sobra = (rgb[..., 0] - rgb[..., 1] > t) if regra == "vermelho" else (rgb.sum(-1) < t) if regra == "escuro" else (rgb.sum(-1) > t)
        preencher(px, [rx, ry, rw, rh], sobra & (px[ry:ry+rh, rx:rx+rw] != 0), e.get("expandir", 1))
    if not e["pt"]:   # só apagar (linha de um texto que foi redistribuído)
        return {"orig": [int(mx0), int(my0), int(mx1 - mx0), int(my1 - my0)]}
    bits, base = render_texto(e["pt"], H, e.get("largura_max", w), e.get("fonte", "negrito"), e.get("espessura", 110))
    bh, bw = bits.shape
    al = e.get("alinhar", "centro")
    if al == "esq": ox = mx0
    elif al == "dir": ox = mx1 - bw
    else: ox = (mx0 + mx1 - bw) // 2
    ox = int(min(max(ox, 0), w - bw))
    pe = my0 + H if e.get("topo") else my1   # topo: alinha pelo alto das maiúsculas (ignora g, ç do original)
    oy = pe - base + e.get("dy", 0)
    rng = np.random.default_rng(1)
    if len(cores) == 0: cores = np.array([200])
    H_img, W_img = px.shape
    pal = paleta(_arq_atual).astype(float)
    ink = pal[cores]; lum = ink.sum(-1)
    borda = ink[lum <= np.percentile(lum, 25)].mean(0) * 0.6   # tom de borda para letra sobre fundo transparente
    def pintar(yy, xx, a, rgb):
        if px[yy, xx]:   # há fundo: mistura em RGB e volta para a paleta (sem 0 nem cores animadas)
            px[yy, xx] = indice_perto(a * rgb + (1 - a) * pal[px[yy, xx]])
        elif a >= 0.6: px[yy, xx] = indice_perto(rgb)
        elif a >= 0.25: px[yy, xx] = indice_perto(borda)
    if e.get("sombra") is not None:   # sombra de 1 px para a letra não sumir no fundo
        s = np.array(e["sombra"], float)
        for j, i in zip(*np.where(bits > 0.05)):
            yy, xx = y + oy + j + 1, x + ox + i + 1
            if 0 <= yy < H_img and x <= xx < min(x + w, W_img) and px[yy, xx]: pintar(yy, xx, bits[j, i], s)
    for j in range(bh):
        for i in range(bw):
            yy, xx = y + oy + j, x + ox + i      # o texto pode passar da caixa na vertical (acentos)
            if bits[j, i] > 0.08 and 0 <= yy < H_img and 0 <= xx < W_img:
                pintar(yy, xx, bits[j, i], pal[cores[rng.integers(len(cores))]])
    return {"orig": [int(mx0), int(my0), int(mx1 - mx0), int(my1 - my0)], "novo": [ox, oy, bw, bh]}

def carregar_frm(arq):
    """Lê o FRM extraído (arquivo lógico tipo ART/INTRFACE/XXX.FRM)."""
    for p in (os.path.join(EXT, "frm", *arq.split("/")),):
        if os.path.exists(p): return ler_frm(open(p, "rb").read())
    base = os.path.dirname(os.path.join(EXT, "frm", *arq.split("/"))); nome = os.path.basename(arq).lower()
    for n in os.listdir(base):
        if n.lower() == nome: return ler_frm(open(os.path.join(base, n), "rb").read())
    raise FileNotFoundError(arq)

def cmd_achar(arq, quadro=0, limiar=32, modo="cor", folga_x=5, folga_y=1, x0=0, y0=0, x1=0, y1=0):
    """Lista blocos de texto candidatos (caixas) num FRM, para preencher arte.json."""
    from scipy import ndimage
    global _arq_atual
    _arq_atual = arq
    f = carregar_frm(arq); px = f["dirs"][0][int(quadro)]["px"]
    x0, y0, x1, y1 = int(x0), int(y0), int(x1) or px.shape[1], int(y1) or px.shape[0]
    m = np.zeros(px.shape, bool)
    m[y0:y1, x0:x1] = mascara_texto(px, [x0, y0, x1 - x0, y1 - y0], modo, int(limiar))
    d = ndimage.binary_dilation(m, structure=np.ones((2*int(folga_y)+1, 2*int(folga_x)+1)))
    lab, n = ndimage.label(d)
    res = []
    for i, sl in enumerate(ndimage.find_objects(lab)):
        mm = m[sl]; 
        if mm.sum() < 6: continue
        ys, xs = np.where(mm)
        res.append((sl[0].start + ys.min(), sl[1].start + xs.min(), xs.max() - xs.min() + 1, ys.max() - ys.min() + 1, int(mm.sum())))
    for y, x, w, h, c in sorted(res): print("x=%d y=%d w=%d h=%d  px=%d" % (x, y, w, h, c))

def cmd_gerar(filtro=None):
    ents = json.load(open(ARTE_JSON, encoding="utf8"))
    por = {}
    for e in ents: por.setdefault((e["arquivo"], e.get("quadro", 0)), []).append(e)
    os.makedirs(SAIDA, exist_ok=True)
    comp = os.path.join(EXT, "comparar"); os.makedirs(comp, exist_ok=True)
    global _arq_atual
    feitos = set(); erros = 0; multi = {}
    for (arq, q), es in sorted(por.items()):
        if filtro and filtro.upper() not in arq.upper(): continue
        _arq_atual = arq
        if arq not in multi: multi[arq] = carregar_frm(arq)   # vários quadros do mesmo FRM acumulam
        f = multi[arq]
        antes = f["dirs"][0][q]["px"].copy()
        for e in es:
            if e.get("tela"): alargar(f["dirs"][0][q], e)
        px = f["dirs"][0][q]["px"]
        for e in es:
            r = aplicar(px, e)
            if "erro" in r: print("ERRO", arq, e["en"], r["erro"]); erros += 1
        dst = os.path.join(SAIDA, *arq.split("/")); os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, "wb").write(esc_frm(f))
        a, d = quadro_para_img(antes).convert("RGB"), quadro_para_img(px).convert("RGB")
        esc = 2 if a.width <= 400 else 1
        a, d = [i.resize((i.width * esc, i.height * esc), Image.NEAREST) for i in (a, d)]
        lado = Image.new("RGB", (a.width + d.width + 8, max(a.height, d.height)), (255, 0, 255)); lado.paste(a, (0, 0)); lado.paste(d, (a.width + 8, 0))
        lado.save(os.path.join(comp, arq.split("/")[1] + "_" + os.path.basename(arq)[:-4] + "_q%d.png" % q)); feitos.add(arq)
    print(len(feitos), "FRM gerados;", erros, "erros")

def cmd_verificar():
    """Confere a saída: cabeçalho igual, mesmo tamanho, só mudam pixels dentro das caixas (+ folga vertical p/ acentos),
    e PNG -> FRM -> PNG idêntico em cada quadro gerado."""
    ents = json.load(open(ARTE_JSON, encoding="utf8")); ok = 0; mal = 0
    for arq in sorted({e["arquivo"] for e in ents}):
        global _arq_atual
        _arq_atual = arq
        orig = carregar_frm(arq); b = open(os.path.join(SAIDA, *arq.split("/")), "rb").read(); nov = ler_frm(b)
        larg = {e.get("quadro", 0): e["tela"] for e in ents if e["arquivo"] == arq and e.get("tela")}
        for q, w in larg.items(): alargar(orig["dirs"][0][q], {"tela": w})
        bom = esc_frm(orig)[:58] == b[:58] and orig["nq"] == nov["nq"]   # 58..61 = tamanho dos dados
        for q, (qo, qn) in enumerate(zip(orig["dirs"][0], nov["dirs"][0])):
            o, n = qo["px"], qn["px"]
            if o.shape != n.shape: bom = False; continue
            livre = np.zeros(o.shape, bool)
            for e in ents:
                if e["arquivo"] == arq and e.get("quadro", 0) == q:
                    x, y, w, h = e["caixa"]; area = np.zeros(o.shape, bool); inc = e.get("inclina", 0)
                    area[max(0, y-12):y+h+12, x:x+w] = True
                    if e.get("resto"): rx, ry, rw, rh = e["resto"][:4]; area[ry:ry+rh, rx:rx+rw] = True
                    if inc: cisalhar(area, inc, x, volta=True)
                    livre |= area
            fora = int(((o != n) & ~livre).sum())
            png = np.array_equal(np.array(quadro_para_img(img_para_indices(quadro_para_img(n)))), np.array(quadro_para_img(n)))
            if fora or not png: bom = False; print("  quadro", q, "fora da caixa:", fora, "png igual:", png)
        if bom: ok += 1
        else: mal += 1; print("PROBLEMA", arq)
    print("verificados ok:", ok, " com problema:", mal)

def cmd_volta():
    """Ida e volta: FRM -> PNG -> FRM -> PNG; as duas PNGs devem ser idênticas, e o FRM refeito reabre."""
    ok = bad = 0
    for p in sorted(glob.glob(os.path.join(EXT, "frm", "ART", "INTRFACE", "*"))):
        b = open(p, "rb").read(); f = ler_frm(b)
        for q in f["dirs"][0]:
            im1 = quadro_para_img(q["px"]); q2 = dict(q); q2["px"] = img_para_indices(im1)
            if np.array_equal(np.array(quadro_para_img(q2["px"])), np.array(im1)): ok += 1
            else: bad += 1
        if ler_frm(esc_frm(f))["dirs"][0][0]["px"].shape != f["dirs"][0][0]["px"].shape: bad += 1
    print("PNG->FRM->PNG identico em", ok, "quadros; diferentes:", bad)

if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    a = sys.argv[2:]
    {"extrair": cmd_extrair, "folhas": cmd_folhas, "volta": cmd_volta, "verificar": cmd_verificar, "achar": cmd_achar, "gerar": cmd_gerar}.get(c, lambda *x: print(__doc__))(*a)
