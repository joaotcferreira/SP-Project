"""Compara o demo.exe (vosso dataset) com o psi.exe (dados aleatorios) - passo extra para grupos de 3.
Uso: python3 compara.py <resultados.csv do demo> <bench_resultados.csv do psi.exe> [pasta_saida]
Cria: comparacao.csv, 5_comparacao_tempo.png, 6_comparacao_dados.png
"""
import csv, os, sys
from collections import defaultdict
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt

def le(path):
    runs = defaultdict(lambda: {"t": None, "d": 0.0})
    rows = list(csv.DictReader(open(path)))
    # TTP invalido: o servidor auxiliar nao recebeu nada (defeito do psi.exe) -> descartar a execucao
    invalidos = {(r["tamanho"], r["run"]) for r in rows if r["protocolo"] == "TTP" and r["parte"] == "servidor_aux"
                 and (not r["recebido_MB"] or float(r["recebido_MB"]) == 0)}
    for r in rows:
        if r["protocolo"] == "TTP" and (r["tamanho"], r["run"]) in invalidos: continue
        if not r["enviado_MB"]: continue
        k = (int(r["tamanho"]), r["protocolo"], int(r["run"]))
        runs[k]["d"] += float(r["enviado_MB"])
        if r["parte"] == "empresa" and r["tempo_s"]: runs[k]["t"] = float(r["tempo_s"])
    agg = defaultdict(lambda: {"t": [], "d": []})
    for (n, p, _), v in runs.items():
        if v["t"] is not None:
            agg[(n, p)]["t"].append(v["t"]); agg[(n, p)]["d"].append(v["d"])
    m = lambda x: sum(x) / len(x)
    return {k: (m(v["t"]), m(v["d"])) for k, v in agg.items() if v["t"]}

demo, bench = le(sys.argv[1]), le(sys.argv[2])
out = sys.argv[3] if len(sys.argv) > 3 else "."
PROTOS = ["Naive", "TTP", "DH", "OT"]
sizes = sorted({n for n, _ in bench} & {n for n, _ in demo})
with open(os.path.join(out, "comparacao.csv"), "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["tamanho", "protocolo", "tempo_demo_s", "tempo_bench_s", "diferenca_%", "dados_demo_MB", "dados_bench_MB"])
    for n in sizes:
        for p in PROTOS:
            d, b = demo.get((n, p)), bench.get((n, p))
            if not d: continue
            if not b:
                w.writerow([n, p, f"{d[0]:.4f}", "falhou", "", f"{d[1]:.4f}", ""]); continue
            w.writerow([n, p, f"{d[0]:.4f}", f"{b[0]:.4f}", f"{100*(d[0]-b[0])/b[0]:+.1f}", f"{d[1]:.4f}", f"{b[1]:.4f}"])
print(open(os.path.join(out, "comparacao.csv")).read())

for idx, ylab, nome in [(0, "Tempo medio (s)", "5_comparacao_tempo.png"), (1, "Dados trocados (MB)", "6_comparacao_dados.png")]:
    fig, axs = plt.subplots(2, 2, figsize=(11, 7.5))
    for ax, p in zip(axs.flat, PROTOS):
        for src, lab, est in [(demo, "demo.exe (dataset proprio)", "-o"), (bench, "psi.exe (dados aleatorios)", "--s")]:
            xs = [n for n in sizes if (n, p) in src]
            if xs: ax.plot(xs, [src[(n, p)][idx] for n in xs], est, lw=2, label=lab)
        if not any((n, p) in bench for n in sizes):
            ax.text(.97, .05, "psi.exe falhou neste protocolo", transform=ax.transAxes, ha="right", color="gray", fontsize=9)
        ax.set_title(p); ax.set_ylabel(ylab); ax.grid(alpha=.3)
        ax.set_xticks(sizes); ax.set_xticklabels([f"{n//1000}k" for n in sizes], rotation=90 if len(sizes) > 5 else 0, fontsize=8)
        ax.legend(fontsize=8, frameon=False)
    fig.suptitle(ylab + ": demo.exe vs psi.exe"); fig.tight_layout()
    fig.savefig(os.path.join(out, nome), dpi=150); plt.close(fig); print("Gravado", nome)