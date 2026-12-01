#!/usr/bin/env bash
# Corre os 4 protocolos PSI para todos os tamanhos e repeticoes.
# Guarda:  resultados.csv  (valores reportados pela ferramenta)
#          pcaps.csv       (trafego total medido na captura de rede)
#          pcaps/          (um .pcap por execucao, abrivel no Wireshark)
#          logs/           (saida completa de cada processo)
# Uso: ./run_psi.sh [repeticoes] [pasta_datasets]      ex.: ./run_psi.sh 5 datasets
#      SIZES="250000 500000" ./run_psi.sh 5 datasets   (outros tamanhos)
# Correr na pasta onde esta o demo.exe. Para nao capturar pcaps: PCAP=0 ./run_psi.sh 5 datasets

REPS=${1:-5}
DATA=${2:-datasets}
PCAP=${PCAP:-1}
SIZES=${SIZES:-"5000 10000 20000 50000 100000 250000 500000"}
PROTOS="0 1 2 3"
NOMES=(Naive TTP DH OT)
PORT=7766
OUT=resultados.csv
mkdir -p logs

[ -x ./demo.exe ] || { echo "demo.exe nao encontrado nesta pasta"; exit 1; }
for n in $SIZES; do for p in empresa whatsapp; do
  [ -f "$DATA/${p}_$n.txt" ] || { echo "Falta $DATA/${p}_$n.txt"; exit 1; }
done; done

if [ "$PCAP" = 1 ]; then
  command -v tcpdump >/dev/null || { echo "tcpdump nao instalado: sudo apt install tcpdump"; exit 1; }
  SUDO=""; [ "$(id -u)" -ne 0 ] && SUDO="sudo"
  [ -n "$SUDO" ] && { sudo -v || exit 1; }   # pede a password uma vez
  mkdir -p pcaps
  echo "tamanho,protocolo,run,pacotes,bytes_totais_MB" > pcaps.csv
fi

echo "tamanho,protocolo,run,parte,intersecao,tempo_s,enviado_MB,recebido_MB" > "$OUT"

campo() { grep -m1 "$2" "$1" | awk -F'\t' '{print $2}' | awk '{print $1}'; }

regista() { # ficheiro_log tamanho protocolo run parte
  local log=$1 inter
  inter=$(grep -m1 -o 'Found [0-9]*' "$log" | awk '{print $2}')
  echo "$2,${NOMES[$3]},$4,$5,${inter:-},$(campo "$log" 'Required time'),$(campo "$log" 'Data sent'),$(campo "$log" 'Data received')" >> "$OUT"
}

# soma o tamanho real (orig_len) de todos os pacotes de um pcap, incluindo cabecalhos
pcap_total() {
python3 - "$1" <<'PY'
import struct, sys
d = open(sys.argv[1], "rb").read()
e = "<" if d[:4] in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1") else ">"
i, n, tot = 24, 0, 0
while i + 16 <= len(d):
    _, _, incl, orig = struct.unpack(e + "IIII", d[i:i+16]); i += 16 + incl; n += 1; tot += orig
print(f"{n},{tot/1048576:.4f}")
PY
}

inicia_captura() { # ficheiro
  $SUDO tcpdump -i lo -B 262144 -s 128 -U -w "$1" "tcp port $PORT" > /dev/null 2> logs/tcpdump.err &
  TCPD=$!
  for _ in $(seq 1 100); do grep -q listening logs/tcpdump.err 2>/dev/null && break; sleep 0.1; done
  sleep 0.5
}
para_captura() {
  sleep 2; $SUDO kill -INT $TCPD 2>/dev/null; wait $TCPD 2>/dev/null
  grep -q "^0 packets dropped by kernel" logs/tcpdump.err || echo "  AVISO: a captura perdeu pacotes ($(grep dropped logs/tcpdump.err))"
  $SUDO chown "$(id -u):$(id -g)" "$1" 2>/dev/null
}

total=$(( $(echo $SIZES | wc -w) * 4 * REPS )); i=0
for n in $SIZES; do
  E="$DATA/empresa_$n.txt"; W="$DATA/whatsapp_$n.txt"
  for p in $PROTOS; do
    for r in $(seq 1 "$REPS"); do
      i=$((i+1)); echo "[$i/$total] N=$n protocolo=${NOMES[$p]} run=$r"
      base="logs/${NOMES[$p]}_${n}_$r"
      cap="pcaps/${NOMES[$p]}_${n}_$r.pcap"
      [ "$PCAP" = 1 ] && inicia_captura "$cap"
      if [ "$p" = 1 ]; then
        # TTP: servidor auxiliar (-r 0) recebe as duas partes (ambas -r 1)
        ./demo.exe -r 0 -p 1 -f "$E" -t > "${base}_ttp.log" 2>&1 & S=$!; sleep 1
        ./demo.exe -r 1 -p 1 -f "$W" -t > "${base}_whatsapp.log" 2>&1 & A=$!; sleep 0.5
        ./demo.exe -r 1 -p 1 -f "$E" -t > "${base}_empresa.log" 2>&1
        wait $A; wait $S
        regista "${base}_ttp.log" $n $p $r servidor_aux
        regista "${base}_whatsapp.log" $n $p $r whatsapp
        regista "${base}_empresa.log" $n $p $r empresa
      else
        # WhatsApp = servidor (-r 0); Empresa = cliente (-r 1), recebe a intersecao
        ./demo.exe -r 0 -p $p -f "$W" -t > "${base}_whatsapp.log" 2>&1 & S=$!; sleep 1
        ./demo.exe -r 1 -p $p -f "$E" -t > "${base}_empresa.log" 2>&1
        wait $S
        regista "${base}_whatsapp.log" $n $p $r whatsapp
        regista "${base}_empresa.log" $n $p $r empresa
      fi
      if [ "$PCAP" = 1 ]; then
        para_captura "$cap"
        echo "$n,${NOMES[$p]},$r,$(pcap_total "$cap")" >> pcaps.csv
      fi
      sleep 1   # liberta a porta antes da proxima execucao
    done
  done
done
echo "Concluido. Resultados em $OUT$( [ "$PCAP" = 1 ] && echo ' e pcaps.csv')."
