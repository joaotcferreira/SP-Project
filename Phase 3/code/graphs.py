import os
import sys

import matplotlib
matplotlib.use("Agg")  # gera os gráficos diretamente em ficheiro (sem janela)
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


# Gera os gráficos do relatório a partir das medições guardadas pelo benchmark.py.
# Não executa nada: só lê o CSV com todas as execuções, por isso os gráficos
# correspondem exatamente aos números das tabelas do relatório.
RESULTS_DIR = "results"
SCHEMES = ["bfv", "ckks", "bgv"]


def load_summary(path=f"{RESULTS_DIR}/benchmark_runs.csv"):
    """
    Lê todas as execuções (uma linha por execução e esquema) e calcula, para cada esquema,
    a média e o desvio padrão de cada métrica (os mesmos valores do benchmark_summary.csv).
    """
    runs = pd.read_csv(path)
    return runs.drop(columns="run").groupby("scheme").agg(["mean", "std"]).reindex(SCHEMES)


def grouped_bars(summary, metrics, labels, title, filename):
    """
    Gráfico de barras agrupadas com o estilo por omissão do matplotlib:
    um grupo por fase/indicador, uma barra por esquema (média em ms) e o
    desvio padrão como barra de erro, com o seu valor escrito por cima.
    """
    x = np.arange(len(metrics))
    width = 0.25

    fig, ax = plt.subplots(figsize=(8, 4.5))
    for i, scheme in enumerate(SCHEMES):
        means = [summary.loc[scheme, (m, "mean")] * 1000 for m in metrics]
        stds = [summary.loc[scheme, (m, "std")] * 1000 for m in metrics]
        positions = x + (i - 1) * width
        ax.bar(positions, means, width, yerr=stds, capsize=3, label=scheme.upper())

        # Valor do desvio padrão por cima do segmento da barra de erro
        # (com vírgula decimal, como no relatório).
        for pos, mean, std in zip(positions, means, stds):
            ax.annotate(f"±{std:.2f}".replace(".", ","), xy=(pos, mean + std),
                        xytext=(0, 2), textcoords="offset points",
                        ha="center", va="bottom", fontsize=7)

    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Tempo (ms)")
    ax.set_title(title)
    ax.legend()
    ax.margins(y=0.1)                    # espaço por cima para os valores não ficarem cortados
    fig.tight_layout()
    fig.savefig(f"{RESULTS_DIR}/{filename}", dpi=200)
    plt.close(fig)
    print(f"Gráfico guardado em {RESULTS_DIR}/{filename}")


def make_charts(summary):
    """Gera os dois gráficos do relatório (os mesmos títulos e rótulos do benchmark.py)."""
    grouped_bars(summary, ["keygen_s", "encrypt_s", "analyze_s", "decrypt_s"],
                 ["Geração de chaves", "Cifra", "Análise", "Decifra"],
                 "Tempo médio de execução por fase", "time_per_phase.png")
    grouped_bars(summary, ["means_s", "variance_s", "distance_s", "calories_s"],
                 ["Médias", "Soma dos quadrados", "Distância", "Gasto energético"],
                 "Tempo médio de análise por indicador", "time_per_indicator.png")


if __name__ == "__main__":
    # Opcional: indicar outro ficheiro de execuções -> python graphs.py outro_ficheiro.csv
    path = sys.argv[1] if len(sys.argv) > 1 else f"{RESULTS_DIR}/benchmark_runs.csv"
    if not os.path.exists(path):
        sys.exit(f"Não existe {path}: corram primeiro o benchmark.py")
    make_charts(load_summary(path))