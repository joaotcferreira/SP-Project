# Projeto 2 - Private Set Intersection (anexos)

Seguranca e Privacidade 2026/2027 - Francisco Vasconcelos, Helder Ramos, Joao Ferreira

## Estrutura

| Pasta / ficheiro | Conteudo |
|---|---|
| `scripts/gerar_datasets.py` | Gera os datasets sinteticos de 5k a 100k (seed fixa, 10% de intersecao) |
| `scripts/gerar_grandes.py` | Gera as versoes de 250k e 500k, encaixadas nas anteriores |
| `scripts/run_psi.sh` | Corre os 4 protocolos com o `demo.exe` (N repeticoes), regista tempo e dados e grava pcaps |
| `scripts/run_bench.sh` | Corre o `psi.exe` (benchmark da ferramenta) com os mesmos tamanhos |
| `scripts/verifica_dataset.sh` | Compara a intersecao devolvida pela ferramenta com a real (`sort`/`comm`) |
| `scripts/colisoes.py` | Identifica as colisoes de 32 bits a partir dos hashes escritos pela ferramenta |
| `scripts/graficos.py` | Calcula medias/desvios (`resumo.csv`) e gera os graficos de tempo e dados |
| `scripts/compara.py` | Compara `demo.exe` com `psi.exe` (`comparacao.csv` e graficos) |
| `datasets/` | Conjuntos usados pela ferramenta (um numero por linha), 5k a 500k |
| `results/resultados.csv` | Resultados brutos do `demo.exe`: 7 tamanhos x 4 protocolos x 30 repeticoes, por parte |
| `results/pcaps.csv` | Trafego total medido nas capturas (ver nota abaixo) |
| `results/resumo.csv` | Medias e desvios-padrao |
| `results/graficos/` | Graficos de tempo (normal, paineis, escala log) e de dados |
| `results_bench/` | Resultados do `psi.exe`, comparacao com o `demo.exe` e graficos |
| `validacao/verificacao.csv` | Intersecao reportada vs. real, por tamanho e protocolo |
| `validacao/colisoes_50000.txt` | Saida do `colisoes.py` que identifica o par de hashes que colide |
| `validacao/cli_50000.txt` | Saida do `demo.exe` (Naive, N = 50 000) com a intersecao devolvida: 5001 linhas, uma repetida |

## Como reproduzir

Na pasta do `demo.exe`/`psi.exe` (branch `benchmark`, com `setprecision(4)`):

    ./scripts/run_psi.sh 30 datasets
    ./scripts/run_bench.sh 30
    ./scripts/verifica_dataset.sh datasets
    python3 scripts/graficos.py results
    python3 scripts/compara.py results/resultados.csv results_bench/bench_resultados.csv results_bench

## Notas

- `pcaps.csv`: as capturas so estao completas para N = 5000. Nos tamanhos maiores o `tcpdump`
  perdeu pacotes (buffer cheio na interface loopback), pelo que a coluna `pcap_medio_MB` do
  `resumo.csv` nao e valida a partir de 10k. A versao incluida do `run_psi.sh` ja usa
  `tcpdump -B 262144 -s 128`, que elimina as perdas.
- Os ficheiros `.pcap` e os logs de cada execucao nao foram incluidos por ocuparem centenas de MB.
- O TTP nao funciona no `psi.exe` (argumentos desalinhados na chamada a `ttppsi` em
  `bench_psi.cpp`); essas execucoes sao descartadas pelo `compara.py`.
