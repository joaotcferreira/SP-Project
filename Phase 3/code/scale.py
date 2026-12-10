import contextlib
import io
import os
import sys

import matplotlib
matplotlib.use("Agg")  # gera os gráficos diretamente em ficheiro (sem janela)
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from data_analyzer import analyze
from data_holder import decrypt, encrypt, load_dataset, show_indicators, PLAIN_MODULUS


# Tamanhos do conjunto de dados a testar (número de utilizadores) e execuções por tamanho.
# O limite é 4096 utilizadores: é o número de valores que cabem num vetor cifrado do CKKS
# com N = 8192 (no BFV/BGV cabem 8192). Acima disso seria preciso mais de um vetor por atributo.
SIZES = [100, 250, 400, 600, 1000, 2000, 4000]
SCHEMES = ["bfv", "ckks", "bgv"]
DEFAULT_RUNS = 10
RESULTS_DIR = "results"
SCALE_DIR = "data/scale"
# Estilo de cada linha: o BFV e o BGV dão erros iguais, por isso o BGV é tracejado
# e com outro marcador, para a linha do BFV continuar visível por baixo.
STYLES = {"bfv": ("o", "-"), "ckks": ("s", "-"), "bgv": ("^", "--")}


def make_scaled_dataset(n, path="data/fitness_users.csv", seed=2026):
    """
    Cria um conjunto com n utilizadores: mantém os 100 originais e acrescenta n - 100
    utilizadores sintéticos novos, gerados com o mesmo método do make_dataset.py:
    - cada atributo numérico segue uma distribuição normal com a média e o desvio padrão dos
      100 utilizadores, limitada aos mesmos intervalos e arredondada a inteiros;
    - a idade é escolhida ao acaso entre 18 e 65 anos e o sexo ao acaso (1 homem, 0 mulher).
    Assim os valores são todos novos, mas a distribuição é a mesma e só muda o tamanho.
    Devolve o caminho do CSV criado.
    """
    df = pd.read_csv(path)
    n_new = n - len(df)
    if n_new > 0:
        rng = np.random.default_rng(seed + n)    # semente fixa (diferente para cada tamanho)

        def draw(col, lo, hi):
            return np.clip(rng.normal(df[col].mean(), df[col].std(), n_new), lo, hi).round().astype(int)

        new = pd.DataFrame({
            "age": rng.integers(18, 66, n_new),
            "sex": rng.integers(0, 2, n_new),
            "weight_kg": draw("weight_kg", 45, 140),
            "avg_daily_steps": draw("avg_daily_steps", 500, 20000),
            "active_minutes": draw("active_minutes", 0, 150),
            "avg_heart_rate": draw("avg_heart_rate", 55, 100),
            "workout_heart_rate": draw("workout_heart_rate", 100, 160),
        })
        df = pd.concat([df, new], ignore_index=True)
    df["user_id"] = [f"U{i:04d}" for i in range(1, n + 1)]
    os.makedirs(SCALE_DIR, exist_ok=True)
    out = f"{SCALE_DIR}/fitness_users_{n}.csv"
    df.to_csv(out, index=False)
    return out


def relative_error(got, ref):
    return abs(got - ref) / max(abs(ref), 1)


def run_once(path, scheme):
    """
    Ciclo completo (cifra -> análise -> decifra) para um conjunto de dados e um esquema.
    Além do erro máximo, guarda o erro de dois indicadores que dependem do tamanho:
    - desvio padrão dos passos: usa a soma dos quadrados, o maior valor intermédio do BFV/BGV;
    - média do gasto energético: no CKKS é o valor que mais cresce depois de duas multiplicações.
    """
    data = load_dataset(path)
    with contextlib.redirect_stdout(io.StringIO()):
        m_enc = encrypt(data, f"enc_{scheme}.zip", scheme)
        m_ana = analyze(f"enc_{scheme}.zip", f"res_{scheme}.zip")
        results, m_dec = decrypt(f"res_{scheme}.zip")
        max_error = show_indicators(results, path)

    # Valores de referência em claro para os dois indicadores.
    df = pd.read_csv(path)
    std_ref = df.avg_daily_steps.std(ddof=0)
    mean = results["mean_daily_steps"][0]
    std_got = max(results["mean_sq_daily_steps"][0] - mean ** 2, 0) ** 0.5

    def keytel(a, b, c, d):
        return df.active_minutes * (a + b * df.workout_heart_rate + c * df.weight_kg + d * df.age) / 4.184
    calories_ref = (df.sex * keytel(-55.0969, 0.6309, 0.1988, 0.2017)
                    + (1 - df.sex) * keytel(-20.4022, 0.4472, -0.1263, 0.0740)).mean()

    return {
        "scheme": scheme,
        "keygen_s": m_enc["keygen_s"],
        "encrypt_s": m_enc["encrypt_s"],
        "analyze_s": m_ana["total_s"],
        "decrypt_s": m_dec["decrypt_s"],
        "file_mb": m_enc["file_mb"],
        "max_rel_error": max_error,
        "std_steps_error": relative_error(std_got, std_ref),
        "mean_calories_error": relative_error(results["mean_exercise_calories"][0], calories_ref),
        # soma dos quadrados em claro, para comparar com o limite t/2 do BFV/BGV
        "sum_sq_steps": int((df.avg_daily_steps.astype(np.int64) ** 2).sum()),
    }


def line_chart(summary, metric, ylabel, title, filename, factor=1, logy=False):
    """Gráfico de linhas: uma linha por esquema, com o número de utilizadores no eixo x."""
    fig, ax = plt.subplots(figsize=(8, 4))
    for scheme in SCHEMES:
        rows = summary[summary.scheme == scheme]
        ax.errorbar(rows.n_users, rows[f"{metric}_mean"] * factor,
                    yerr=None if logy else rows[f"{metric}_std"] * factor,
                    marker=STYLES[scheme][0], linestyle=STYLES[scheme][1],
                    capsize=3, label=scheme.upper())
    # eixo x linear: a distância entre pontos é proporcional à diferença no número de utilizadores
    ax.set_xlim(0, max(SIZES) * 1.03)
    if logy:
        ax.set_yscale("log")
    ax.set_xlabel("Número de utilizadores")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend()
    fig.tight_layout()
    fig.savefig(f"{RESULTS_DIR}/{filename}", dpi=200)
    plt.close(fig)


def make_charts(summary):
    """Gera os dois gráficos do relatório a partir do resumo."""
    line_chart(summary, "analyze_s", "Tempo (ms)", "Tempo médio de análise por número de utilizadores",
               "scale_time.png", factor=1000)
    line_chart(summary, "max_rel_error", "Erro relativo máximo",
               "Erro relativo máximo por número de utilizadores", "scale_error.png", logy=True)


if __name__ == "__main__":
    # python scale.py --plot
    if len(sys.argv) > 1 and sys.argv[1] == "--plot":
        make_charts(pd.read_csv(f"{RESULTS_DIR}/scale_summary.csv"))
        print(f"Gráficos gerados em {RESULTS_DIR}/ a partir de scale_summary.csv")
        sys.exit()

    # Número de execuções por tamanho: python scale.py 10 (por omissão DEFAULT_RUNS).
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_RUNS
    os.makedirs(RESULTS_DIR, exist_ok=True)

    # Para cada tamanho, criar o conjunto de dados e executar o ciclo completo várias vezes,
    # alternando os esquemas em cada repetição (tal como no benchmark.py).
    rows = []
    for n in SIZES:
        path = make_scaled_dataset(n)
        for r in range(1, runs + 1):
            for scheme in SCHEMES:
                rows.append({"n_users": n, "run": r, **run_once(path, scheme)})
        print(f"{n} utilizadores: {runs} execuções concluídas")
    df = pd.DataFrame(rows)
    df.to_csv(f"{RESULTS_DIR}/scale_runs.csv", index=False)

    # Resumo: média e desvio padrão por tamanho e esquema.
    metrics = ["keygen_s", "encrypt_s", "analyze_s", "decrypt_s", "file_mb",
               "max_rel_error", "std_steps_error", "mean_calories_error"]
    summary = df.groupby(["n_users", "scheme"])[metrics].agg(["mean", "std"])
    summary.columns = [f"{m}_{stat}" for m, stat in summary.columns]
    summary = summary.reset_index()
    summary.to_csv(f"{RESULTS_DIR}/scale_summary.csv", index=False)

    # Tabela
    print(f"\nLimite do BFV/BGV: t/2 = {PLAIN_MODULUS // 2:,}")
    for n in SIZES:
        sum_sq = df[df.n_users == n].sum_sq_steps.iloc[0]
        print(f"  {n} utilizadores: soma dos quadrados dos passos = {sum_sq:,}"
              f" ({'cabe' if sum_sq < PLAIN_MODULUS // 2 else 'EXCEDE'})")
    print(f"\n{'n':>5} {'Esquema':>8} {'Análise (ms)':>14} {'ZIP (MB)':>9} "
          f"{'Erro máx.':>10} {'Erro DP':>10} {'Erro energia':>13}")
    for _, row in summary.iterrows():
        print(f"{row.n_users:>5} {row.scheme.upper():>8} "
              f"{row.analyze_s_mean * 1000:>8.2f} ± {row.analyze_s_std * 1000:<4.2f}"
              f"{row.file_mb_mean:>9.2f} {row.max_rel_error_mean:>10.2e} "
              f"{row.std_steps_error_mean:>10.2e} {row.mean_calories_error_mean:>13.2e}")

    # Gráficos
    make_charts(summary)
    print(f"\nGuardado em {RESULTS_DIR}/: scale_runs.csv, scale_summary.csv, "
          "scale_time.png, scale_error.png")