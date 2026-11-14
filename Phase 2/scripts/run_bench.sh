#!/usr/bin/env bash
# Benchmark com o psi.exe (dados aleatorios gerados pela ferramenta), para grupos de 3.
# Usa os mesmos tamanhos que o run_psi.sh e elementos de 13 bytes (= "+351912345678").
# Uso: ./run_bench.sh [repeticoes]          ex.: ./run_bench.sh 30
#      SIZES="5000 10000" ./run_bench.sh 5   (outros tamanhos)
# Correr na pasta do psi.exe. Resultados: bench_resultados.csv e pasta bench_logs/.
# Nota: o TTP (-p 1) do psi.exe falha nesta versao da ferramenta (ver relatorio); e tentado
#       na mesma e fica registado com valores em branco se falhar.

REPS=${1:-5}
SIZES=${SIZES:-"5000 10000 20000 50000 100000 250000 500000"}
BYTES=13
NOMES=(Naive TTP DH OT)
OUT=bench_resultados.csv
mkdir -p bench_logs
[ -x ./psi.exe ] || { echo "psi.exe nao encontrado nesta pasta"; exit 1; }
echo "tamanho,protocolo,run,parte,intersecao,tempo_s,enviado_MB,recebido_MB" > "$OUT"

campo() { grep -m1 "$2" "$1" 2>/dev/null | awk -F'\t' '{print $2}' | awk '{print $1}'; }
regista() { echo "$2,${NOMES[$3]},$4,$5,,$(campo "$1" 'Required time'),$(campo "$1" 'Data sent'),$(campo "$1" 'Data received')" >> "$OUT"; }

total=$(( $(echo $SIZES | wc -w) * 4 * REPS )); i=0
for n in $SIZES; do
  for p in 0 1 2 3; do
    for r in $(seq 1 "$REPS"); do
      i=$((i+1)); echo "[$i/$total] N=$n protocolo=${NOMES[$p]} run=$r"
      b="bench_logs/${NOMES[$p]}_${n}_$r"
      if [ "$p" = 1 ]; then
        ./psi.exe -r 0 -p 1 -n $n -b $BYTES -c 2 > "${b}_ttp.log" 2>&1 & S=$!; sleep 1
        timeout 60 ./psi.exe -r 1 -p 1 -n $n -b $BYTES -c 2 > "${b}_whatsapp.log" 2>&1 & A=$!; sleep 0.5
        timeout 60 ./psi.exe -r 1 -p 1 -n $n -b $BYTES -c 2 > "${b}_empresa.log" 2>&1
        wait $A 2>/dev/null; kill $S 2>/dev/null; wait $S 2>/dev/null
        regista "${b}_ttp.log" $n $p $r servidor_aux
        regista "${b}_whatsapp.log" $n $p $r whatsapp
        regista "${b}_empresa.log" $n $p $r empresa
      else
        ./psi.exe -r 0 -p $p -n $n -b $BYTES > "${b}_whatsapp.log" 2>&1 & S=$!; sleep 1
        ./psi.exe -r 1 -p $p -n $n -b $BYTES > "${b}_empresa.log" 2>&1
        wait $S
        regista "${b}_whatsapp.log" $n $p $r whatsapp
        regista "${b}_empresa.log" $n $p $r empresa
      fi
      sleep 1
    done
  done
done
echo "Concluido. Resultados em $OUT"
