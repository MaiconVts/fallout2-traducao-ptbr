#!/usr/bin/env bash
# Regrava vozes inteiras (1 pedido à API do Gemini por voz) e refaz tudo até o pacote. Não instala no jogo.
# Uso (na raiz do repo): bash pipeline/regravar.sh oficial_enclave     (uma voz ou mais; cada uma é 1 pedido)
# Roteiro: dublagem/<voz>/falas.json; ficha: dublagem/fichas.json. O áudio e os cortes antigos ficam
# guardados (bruto-anterior.wav, acm-anterior/). Pode rodar de novo: não regrava o que já foi regravado.
# Para regravar pela segunda vez a mesma voz, renomeie antes o bruto-anterior.wav.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONIOENCODING=utf-8 HF_HUB_OFFLINE=1
export PY_AUDIO="$HOME/Documents/ComfyUI/venv/Scripts/python.exe" PY_ASR="$HOME/ferramentas/VoiceStudio/.venv/Scripts/python.exe"
export DEMUCS_SITE="$HOME/ferramentas/VoiceStudio/.venv/Lib/site-packages" DEMUCS_DISPOSITIVO=cpu
folga() { py -3 "$HOME/.claude/ferramentas/com-folga.py" --fila ia --espera-max 36000 -- "$@"; }

VOZES=("$@"); [ ${#VOZES[@]} -gt 0 ] || { echo "diga a voz: bash pipeline/regravar.sh <voz>"; exit 1; }
LISTA=$(IFS=,; echo "${VOZES[*]}")

for v in "${VOZES[@]}"; do
  d=dublagem/$v
  [ -f "$d/falas.json" ] || { echo "voz desconhecida: $v"; exit 1; }
  if [ -f "$d/bruto.wav" ] && [ ! -f "$d/bruto-anterior.wav" ]; then
    mv "$d/bruto.wav" "$d/bruto-anterior.wav"
    [ ! -f "$d/bruto.asr.json" ] || mv "$d/bruto.asr.json" "$d/bruto-anterior.asr.json"
    [ ! -d "$d/acm" ] || mv "$d/acm" "$d/acm-anterior"
  fi
done

python pipeline/dublar_fila.py --so "$LISTA"   # API do Gemini; se a cota acabar, dorme até 05:10 e retoma
for v in "${VOZES[@]}"; do
  [ -f "dublagem/$v/bruto.wav" ] || { echo "$v não foi gravado: ver dublagem/fila.log e rodar de novo"; exit 1; }
done

T=$(mktemp)
folga "$PY_ASR" pipeline/asr_todos.py --paralelo 2 --threads 6
"$PY_AUDIO" pipeline/buracos_asr.py "${VOZES[@]}" > "$T"
folga "$PY_ASR" pipeline/remendar_asr.py "$T"
rm -f "$T"
"$PY_AUDIO" pipeline/pos_vozes.py "${VOZES[@]}"
folga python pipeline/cortar_todos.py --so "$LISTA" --paralelo 2

for v in "${VOZES[@]}"; do
  [ "$v" != narrador ] || continue   # o Narrador não usa .LIP
  pasta=$(python -c "import sys; sys.path.insert(0, 'pipeline'); from cortar_todos import PASTA; print(PASTA[sys.argv[1]])" "$v" | tr -d '\r')
  rm -f "dublagem/$v/lip/"*.LIP
  "$PY_AUDIO" pipeline/gerar_lip.py --acm-dir "dublagem/$v/acm" --pasta "$pasta" --saida "dublagem/$v/lip"
done

# vídeos das vozes regravadas (a separação voz/fundo fica em cache)
for video in $(python -c "import sys; sys.path.insert(0, 'pipeline'); from remixar_mve import CFG; print(' '.join(n for n, c in CFG.items() if c['voz'] in sys.argv[1:]))" "${VOZES[@]}" | tr -d '\r'); do
  folga "$PY_AUDIO" pipeline/remixar_mve.py separar "$video"
  "$PY_AUDIO" pipeline/remixar_mve.py montar "$video"
  "$PY_AUDIO" pipeline/remixar_mve.py estrutura "$video"
done

python pipeline/empacotar.py

for v in "${VOZES[@]}"; do
  echo "== $v (conferir o que aparecer abaixo)"
  grep -A2 ALERTA "dublagem/$v/corte.txt" || true
  grep -A2 SUSPEITA "dublagem/$v/auditoria.txt" || true
done
