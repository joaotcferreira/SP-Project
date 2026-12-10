"""
make_dataset.py - Passo 1: constrói o conjunto de dados da aplicação de fitness (Data Holder).

Base: dados reais do "FitBit Fitness Tracker Data" (Kaggle, Mobius, CC0),
      33 utilizadores, 12 de abril a 12 de maio de 2016.
  * avg_daily_steps      - reais para os 33 utilizadores   (dailyActivity_merged.csv)
  * active_minutes       - reais para os 33 utilizadores   (minutos VeryActive + FairlyActive por dia)
  * avg_heart_rate       - reais para 14 utilizadores      (heartrate_seconds_merged.csv)
  * workout_heart_rate   - reais para 14 utilizadores      (média das leituras acima de 100 bpm)
  * weight_kg            - reais para 8 utilizadores       (weightLogInfo_merged.csv)
Completados de forma sintética:
  * age, sex             - não existem no dataset -> sintéticos para todos
  * frequências cardíacas / pesos em falta -> gerados a partir da distribuição dos valores reais
Utilizadores adicionais:
  * 67 utilizadores sintéticos (total de 100), gerados a partir das distribuições dos reais.

Utilização: python make_dataset.py <pasta com os ficheiros CSV do Fitabase>
            (o resultado, fitness_users.csv, é guardado nessa mesma pasta)
"""
import sys
import numpy as np
import pandas as pd

SRC = sys.argv[1]
N_TOTAL = 100
rng = np.random.default_rng(2026)          # semente fixa -> conjunto de dados reprodutível

# ---------------- dados reais --------------------------------------------------------
daily = pd.read_csv(f"{SRC}/dailyActivity_merged.csv")
hr = pd.read_csv(f"{SRC}/heartrate_seconds_merged.csv")
weight = pd.read_csv(f"{SRC}/weightLogInfo_merged.csv")

real = daily.groupby("Id").agg(avg_daily_steps=("TotalSteps", "mean"),
                               very=("VeryActiveMinutes", "mean"),
                               fair=("FairlyActiveMinutes", "mean"))
real["active_minutes"] = real.very + real.fair
real = real.drop(columns=["very", "fair"])
real = real.join(hr.groupby("Id").Value.mean().rename("avg_heart_rate"))
real = real.join(hr[hr.Value > 100].groupby("Id").Value.mean().rename("workout_heart_rate"))
real = real.join(weight.groupby("Id").WeightKg.mean().rename("weight_kg"))


def draw(series, n, lo, hi):
    """n valores de uma distribuição normal ajustada aos valores reais, limitados a [lo, hi]."""
    s = series.dropna()
    return np.clip(rng.normal(s.mean(), s.std(), n), lo, hi)


# ---------------- completar os utilizadores reais ------------------------------------
n_real = len(real)
for col, lo, hi in [("avg_heart_rate", 55, 100), ("workout_heart_rate", 100, 160), ("weight_kg", 45, 140)]:
    miss = real[col].isna()
    real.loc[miss, col] = draw(real[col], miss.sum(), lo, hi)

# ---------------- utilizadores sintéticos adicionais ---------------------------------
n_syn = N_TOTAL - n_real
syn = pd.DataFrame({
    "avg_daily_steps": draw(real.avg_daily_steps, n_syn, 500, 20000),
    "active_minutes": draw(real.active_minutes, n_syn, 0, 150),
    "avg_heart_rate": draw(real.avg_heart_rate, n_syn, 55, 100),
    "workout_heart_rate": draw(real.workout_heart_rate, n_syn, 100, 160),
    "weight_kg": draw(real.weight_kg, n_syn, 45, 140),
})

data = pd.concat([real.reset_index(drop=True), syn], ignore_index=True)
data["age"] = rng.integers(18, 66, N_TOTAL)              # sintética para todos
data["sex"] = rng.integers(0, 2, N_TOTAL)                 # 1 = homem, 0 = mulher (sintético)
data.insert(0, "user_id", [f"U{i:03d}" for i in range(1, N_TOTAL + 1)])

# inteiros são suficientes (e facilitam o uso dos esquemas de HE que trabalham com inteiros)
for c in ["avg_daily_steps", "active_minutes", "avg_heart_rate", "workout_heart_rate", "weight_kg"]:
    data[c] = data[c].round().astype(int)

cols = ["user_id", "age", "sex", "weight_kg", "avg_daily_steps", "active_minutes",
        "avg_heart_rate", "workout_heart_rate"]
data[cols].to_csv(f"{SRC}/fitness_users.csv", index=False)   # guardado junto aos CSV de origem
print(data[cols].head(8).to_string(index=False))
print(f"\n{N_TOTAL} utilizadores: {n_real} com base em dados reais + {n_syn} sintéticos "
      f"-> {SRC}/fitness_users.csv")
print(data.drop(columns=["user_id"]).describe().round(1).to_string())