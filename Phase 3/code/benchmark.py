import contextlib
import io
import os
import sys
import time

import matplotlib
matplotlib.use("Agg")                    # gera os gráficos diretamente em ficheiro (sem janela)
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from data_analyzer import analyze, KEYTEL_MALE, KEYTEL_FEMALE, STRIDE_M
from data_holder import decrypt, encrypt, load_dataset, show_indicators


# Esquemas a comparar e número de execuções (repetições) de cada um.
# Os tempos variam de execução para execução (outros processos do computador, cache, ...),
# por isso cada esquema é executado várias vezes e são apresentados a média e o desvio padrão.
SCHEMES = ["bfv", "ckks", "bgv"]
DEFAULT_RUNS = 10
RESULTS_DIR = "results"

# Cores dos esquemas nos gráficos (paleta categórica validada para daltonismo, sempre pela
# mesma ordem: o mesmo esquema tem a mesma cor em todos os gráficos).
COLORS = {"bfv": "#257de0", "ckks": "#f47230", "bgv": "#00b894"}
TEXT, TEXT_2, GRID = "#191919", "#666666", "#e5e5e5"


def plaintext_time(path="data/fitness_users.csv", repeats=100):
    """
    Mede o tempo dos mesmos indicadores calculados em claro (sem cifra), como referência
    para mostrar o custo da privacidade. Como é muito rápido, repete-se várias vezes e
    devolve-se o tempo médio de uma execução (segundos).
    """
    df = pd.read_csv(path)
    t_start = time.perf_counter()
    for _ in range(repeats):
        steps = df.avg_daily_steps.values
        _ = steps.mean(), df.avg_heart_rate.values.mean()          # médias
        _ = (steps ** 2).mean()                                      # média dos quadrados
        _ = steps * STRIDE_M                                         # distância

        def keytel(c):
            return df.active_minutes.values * (c["a"] + c["b"] * df.workout_heart_rate.values
                                               + c["c"] * df.weight_kg.values
                                               + c["d"] * df.age.values) / 4.184
        sex = df.sex.values
        calories = sex * keytel(KEYTEL_MALE) + (1 - sex) * keytel(KEYTEL_FEMALE)
        _ = calories.mean()                                          # calorias
    return (time.perf_counter() - t_start) / repeats


def run_once(data, scheme):
    """
    Executa o ciclo completo para um esquema (Data Holder cifra -> Data Analyzer calcula ->
    Data Holder decifra) e devolve todas as métricas recolhidas numa única linha.
    As mensagens das funções são escondidas para o terminal não ficar cheio.
    """
    with contextlib.redirect_stdout(io.StringIO()):
        m_enc = encrypt(data, f"enc_{scheme}.zip", scheme)
        m_ana = analyze(f"enc_{scheme}.zip", f"res_{scheme}.zip")
        results, m_dec = decrypt(f"res_{scheme}.zip")
        max_error = show_indicators(results)
    return {
        "scheme": scheme,
        "keygen_s": m_enc["keygen_s"],
        "encrypt_s": m_enc["encrypt_s"],
        "analyze_s": m_ana["total_s"],
        "means_s": m_ana["means_s"],
        "variance_s": m_ana["variance_s"],
        "distance_s": m_ana["distance_s"],
        "calories_s": m_ana["calories_s"],
        "decrypt_s": m_dec["decrypt_s"],
        "public_context_mb": m_enc["public_context_mb"],
        "ciphertext_kb": m_enc["ciphertext_kb"],
        "file_mb": m_enc["file_mb"],
        "max_rel_error": max_error,
    }


def grouped_bars(summary, metrics, labels, title, filename):
    """
    Gráfico de barras agrupadas: um grupo por fase/indicador, uma barra por esquema.
    A altura é a média em milissegundos e a linha vertical o desvio padrão.
    """
    fig, ax = plt.subplots(figsize=(8, 4))
    x = np.arange(len(metrics))
    width = 0.26
    for i, scheme in enumerate(SCHEMES):
        row = summary.loc[scheme]
        means = [row[(m, "mean")] * 1000 for m in metrics]
        stds = [row[(m, "std")] * 1000 for m in metrics]
        bars = ax.bar(x + (i - 1) * width, means, width * 0.92, yerr=stds, label=scheme.upper(),
                      color=COLORS[scheme], capsize=3, error_kw={"elinewidth": 1, "ecolor": TEXT_2})
        # valor de cada barra por cima (as barras muito pequenas, como a distância, ficam legíveis)
        ax.bar_label(bars, labels=[f"{v:.3g}" for v in means], padding=2, fontsize=7, color=TEXT_2)
    ax.set_xticks(x, labels, color=TEXT)
    ax.set_ylabel("Tempo (ms)", color=TEXT_2)
    ax.set_title(title, color=TEXT, loc="left", fontsize=12)
    ax.tick_params(colors=TEXT_2)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(GRID)
    ax.legend(frameon=False, labelcolor=TEXT, ncol=3, loc="upper center")
    fig.tight_layout()
    fig.savefig(f"{RESULTS_DIR}/{filename}", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    # Número de execuções: python benchmark.py 20 (por omissão 10).
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_RUNS
    data = load_dataset()
    os.makedirs(RESULTS_DIR, exist_ok=True)

    # 1) Executar o ciclo completo várias vezes para cada esquema.
    #    Os esquemas são alternados em cada repetição (BFV, CKKS, BGV, BFV, ...) para que uma
    #    eventual variação do computador ao longo do tempo afete os três da mesma forma.
    rows = []
    for r in range(1, runs + 1):
        for scheme in SCHEMES:
            rows.append({"run": r, **run_once(data, scheme)})
        print(f"Execução {r}/{runs} concluída")
    df = pd.DataFrame(rows)
    df.to_csv(f"{RESULTS_DIR}/benchmark_runs.csv", index=False)

    # 2) Resumo: média e desvio padrão de cada métrica por esquema.
    metrics = [c for c in df.columns if c not in ("run", "scheme")]
    summary = df.groupby("scheme")[metrics].agg(["mean", "std"]).reindex(SCHEMES)
    summary.to_csv(f"{RESULTS_DIR}/benchmark_summary.csv")

    # 3) Referência: o mesmo cálculo em claro.
    t_plain = plaintext_time()

    # 4) Mostrar a tabela de resultados no terminal.
    print(f"\nResultados ({runs} execuções, média ± desvio padrão)\n")
    print(f"{'Métrica':<28}" + "".join(f"{s.upper():>22}" for s in SCHEMES))
    for m in metrics:
        unit, factor = ("ms", 1000) if m.endswith("_s") else ("", 1)
        cells = []
        for s in SCHEMES:
            mean, std = summary.loc[s, (m, "mean")] * factor, summary.loc[s, (m, "std")] * factor
            cells.append(f"{mean:.3g} ± {std:.2g}" if m != "max_rel_error" else f"{mean:.2e}")
        name = f"{m[:-2]} ({unit})" if unit else m
        print(f"{name:<28}" + "".join(f"{c:>22}" for c in cells))
    print(f"\nMesmo cálculo em claro: {t_plain * 1000:.3f} ms")
    for s in SCHEMES:
        print(f"  Análise {s.upper()} é ~{summary.loc[s, ('analyze_s', 'mean')] / t_plain:.0f}x mais lenta")

    # 5) Gráficos para o relatório.
    grouped_bars(summary, ["keygen_s", "encrypt_s", "analyze_s", "decrypt_s"],
                 ["Geração de chaves", "Cifra", "Análise", "Decifra"],
                 "Tempo por fase", "time_per_phase.png")
    grouped_bars(summary, ["means_s", "variance_s", "distance_s", "calories_s"],
                 ["Médias", "Variância", "Distância", "Calorias"],
                 "Tempo de cada indicador no Data Analyzer", "time_per_indicator.png")

    with open(f"{RESULTS_DIR}/plaintext_time.txt", "w") as f:
        f.write(f"{t_plain}\n")
    print(f"\nGuardado em {RESULTS_DIR}/: benchmark_runs.csv, benchmark_summary.csv, "
          "time_per_phase.png, time_per_indicator.png, plaintext_time.txt")