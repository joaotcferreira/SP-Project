#!/usr/bin/env bash
# Verifica, para cada tamanho e protocolo, se a intersecao reportada pela ferramenta
# coincide com a intersecao real (calculada com sort/comm).
# Quando ha diferenca, mostra os elementos repetidos ou a mais.
# Uso: ./verifica_intersecao.sh [pasta_datasets]      ex.: ./verifica_intersecao.sh Project/datasets
# Correr na pasta do demo.exe. Outros tamanhos: SIZES="250000 500000" ./verifica_intersecao.sh Project/datasets
# Uma execucao por caso (o DH com 100k demora ~1 min; com 500k pode passar dos 5 min).

DATA=${1:-datasets}
SIZES=${SIZES:-"5000 10000 20000 50000 100000"}
NOMES=(Naive TTP DH OT)
OUT=verificacao.csv
TMP=$(mktemp -d)
echo "tamanho,protocolo,intersecao_real,reportada,distintos_na_lista,repetidos,a_mais,estado" > "$OUT"

corre() { # protocolo tamanho -> lista do cliente (Empresa) em $TMP/cli.txt
  local p=$1 n=$2 E="$DATA/empresa_$2.txt" W="$DATA/whatsapp_$2.txt"
  if [ "$p" = 1 ]; then
    ./demo.exe -r 0 -p 1 -f "$E" > "$TMP/ttp.txt" 2>&1 & S=$!; sleep 1
    ./demo.exe -r 1 -p 1 -f "$W" > "$TMP/srv.txt" 2>&1 & A=$!; sleep 0.5
    ./demo.exe -r 1 -p 1 -f "$E" > "$TMP/cli.txt" 2>&1
    wait $A; wait $S
  else
    ./demo.exe -r 0 -p $p -f "$W" > "$TMP/srv.txt" 2>&1 & S=$!; sleep 1
    ./demo.exe -r 1 -p $p -f "$E" > "$TMP/cli.txt" 2>&1
    wait $S
  fi
  sleep 1
}

for n in $SIZES; do
  sort -u "$DATA/empresa_$n.txt" > "$TMP/e"; sort -u "$DATA/whatsapp_$n.txt" > "$TMP/w"
  comm -12 "$TMP/e" "$TMP/w" > "$TMP/real"; real=$(wc -l < "$TMP/real")
  for p in 0 1 2 3; do
    printf "N=%-6s %-5s ... " $n ${NOMES[$p]}
    corre $p $n
    rep=$(grep -m1 -o 'Found [0-9]*' "$TMP/cli.txt" | awk '{print $2}')
    sed -n '/Computation finished/,$p' "$TMP/cli.txt" | tail -n +2 | grep '^+351' > "$TMP/lista"
    dist=$(sort -u "$TMP/lista" | wc -l)
    reps=$(sort "$TMP/lista" | uniq -d | tr '\n' ' ')
    extra=$(sort -u "$TMP/lista" | comm -13 "$TMP/real" - | tr '\n' ' ')
    if [ "$rep" = "$real" ] && [ "$dist" = "$real" ]; then estado=OK; else estado=DIFERENTE; fi
    echo "real=$real reportada=${rep:-?} distintos=$dist $estado ${reps:+| repetidos: $reps}${extra:+| a mais: $extra}"
    echo "$n,${NOMES[$p]},$real,${rep:-},$dist,${reps% },${extra% },$estado" >> "$OUT"
  done
done
rm -rf "$TMP"
echo "Resumo gravado em $OUT"