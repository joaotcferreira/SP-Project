"""Gera o resumo e os graficos do Projeto 2 (PSI) a partir de resultados.csv (e pcaps.csv, se existir).

Uso:   python3 graficos.py [pasta]          (por omissao, a pasta atual)

Cria na pasta:
  resumo.csv                   medias e desvios-padrao por tamanho e protocolo
  1_tempo_linear.png           tempo, 4 protocolos, escala normal
  2_tempo_paineis.png          tempo, DH | Naive+TTP+OT, escala normal
  3_tempo_log.png              tempo, 4 protocolos, eixo do tempo em escala log
  4_dados.png                  dados totais trocados (MB), escala normal

Tempo = tempo reportado pela Empresa (a parte que recebe a intersecao).
Dados = soma dos dados enviados por todas as partes (2 partes: enviado+recebido da Empresa;
        no TTP inclui as duas ligacoes ao servidor auxiliar).
"""
import csv, os, sys, statistics as st
from collections import defaultdict
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

PASTA = sys.argv[1] if len(sys.argv) > 1 else "."
P = lambda f: os.path.join(PASTA, f)
PROTOS = ["Naive", "TTP", "DH", "OT"]
CORES = {"Naive": "#2a78b5", "TTP": "#e08a1e", "DH": "#c4384b", "OT": "#3a9a5b"}

# ---------- leitura e medias ----------
runs = defaultdict(lambda: {"t": None, "d": 0.0})
for r in csv.DictReader(open(P("resultados.csv"))):
    k = (int(r["tamanho"]), r["protocolo"], int(r["run"]))
    runs[k]["d"] += float(r["enviado_MB"])
    if r["parte"] == "empresa":
        runs[k]["t"] = float(r["tempo_s"])
agg = defaultdict(lambda: {"t": [], "d": []})
for (n, p, _), v in runs.items():
    agg[(n, p)]["t"].append(v["t"]); agg[(n, p)]["d"].append(v["d"])
pcap = defaultdict(list)
if os.path.exists(P("pcaps.csv")):
    for r in csv.DictReader(open(P("pcaps.csv"))):
        pcap[(int(r["tamanho"]), r["protocolo"])].append(float(r["bytes_totais_MB"]))

sizes = sorted({n for n, _ in agg})
media = lambda xs: sum(xs) / len(xs)
T = {k: media(v["t"]) for k, v in agg.items()}
D = {k: media(v["d"]) for k, v in agg.items()}

with open(P("resumo.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["tamanho", "protocolo", "runs", "tempo_medio_s", "tempo_desvio_s", "dados_totais_MB", "pcap_medio_MB"])
    for n in sizes:
        for p in PROTOS:
            if (n, p) in agg:
                a = agg[(n, p)]
                w.writerow([n, p, len(a["t"]), f"{T[(n,p)]:.4f}", f"{st.pstdev(a['t']):.4f}", f"{D[(n,p)]:.4f}",
                            f"{media(pcap[(n,p)]):.4f}" if pcap[(n, p)] else ""])
print(open(P("resumo.csv")).read())

# ---------- graficos ----------
MUITOS = len(sizes) > 5
def eixo_x(ax):
    ax.set_xticks(sizes)
    ax.set_xticklabels([f"{n//1000}k" for n in sizes], rotation=90 if MUITOS else 0, fontsize=8 if MUITOS else None)
    ax.set_xlabel("Tamanho de cada conjunto (N elementos)")
    ax.grid(alpha=.3, which="both")

def linhas(ax, valores, protos=PROTOS):
    for p in protos:
        ax.plot(sizes, [valores[(n, p)] for n in sizes], marker="o", lw=2, color=CORES[p], label=p)

def grava(fig, nome):
    fig.tight_layout(); fig.savefig(P(nome), dpi=150); plt.close(fig); print("Gravado", nome)

larg = (12, 5) if MUITOS else (8, 4.8)
legenda = dict(loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False)

# 1. tempo, escala normal
fig, ax = plt.subplots(figsize=larg)
linhas(ax, T); eixo_x(ax); ax.set_ylabel("Tempo medio (s)")
ax.set_title("Tempo de execucao por protocolo"); ax.legend(**legenda); grava(fig, "1_tempo_linear.png")

# 2. tempo, dois paineis, escala normal
fig, (a1, a2) = plt.subplots(2, 1, figsize=(12, 9)) if MUITOS else plt.subplots(1, 2, figsize=(12, 4.6))
linhas(a1, T, ["DH"]); a1.set_title("DH")
linhas(a2, T, ["Naive", "TTP", "OT"]); a2.set_title("Naive, TTP e OT")
for a in (a1, a2):
    eixo_x(a); a.set_ylabel("Tempo medio (s)"); a.legend(frameon=False)
fig.suptitle("Tempo de execucao por protocolo"); grava(fig, "2_tempo_paineis.png")

# 3. tempo, eixo do tempo em escala log
fig, ax = plt.subplots(figsize=larg)
linhas(ax, T); eixo_x(ax); ax.set_yscale("log"); ax.set_ylabel("Tempo medio (s, escala log)")
ax.set_title("Tempo de execucao por protocolo (eixo do tempo em escala log)"); ax.legend(**legenda)
grava(fig, "3_tempo_log.png")

# 4. dados trocados
fig, ax = plt.subplots(figsize=larg)
linhas(ax, D); eixo_x(ax); ax.set_ylabel("Dados totais trocados (MB)")
ax.set_title("Dados trocados por protocolo"); ax.legend(**legenda); grava(fig, "4_dados.png")
