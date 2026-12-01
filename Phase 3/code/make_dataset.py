"""
make_dataset.py - Step 1: builds the dataset of the fitness app (Data Holder).

Base: real data from "FitBit Fitness Tracker Data" (Kaggle, Mobius, CC0),
      33 users, 12 Apr - 12 May 2016.
  * avg_daily_steps      - real for the 33 users      (dailyActivity_merged.csv)
  * active_minutes       - real for the 33 users      (VeryActive + FairlyActive minutes/day)
  * avg_heart_rate       - real for 14 users          (heartrate_seconds_merged.csv)
  * workout_heart_rate   - real for 14 users          (mean of readings > 100 bpm)
  * weight_kg            - real for 8 users           (weightLogInfo_merged.csv)
Completed synthetically:
  * age, sex             - not in the dataset -> synthetic for everyone
  * missing heart rates / weights -> drawn from the distribution of the real values
Extra users:
  * 67 synthetic users (total 100), drawn from the distributions of the real users.

Usage: python make_dataset.py <folder with the Fitabase CSV files>
       (the result, fitness_users.csv, is saved in that same folder)
"""
import sys
import numpy as np
import pandas as pd

SRC = sys.argv[1]
N_TOTAL = 100
rng = np.random.default_rng(2026)          # fixed seed -> reproducible dataset

# ---------------- real data ----------------------------------------------------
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
    """n values from a normal distribution fitted to the real values, clipped."""
    s = series.dropna()
    return np.clip(rng.normal(s.mean(), s.std(), n), lo, hi)


# ---------------- complete the real users ----------------------------------------
n_real = len(real)
for col, lo, hi in [("avg_heart_rate", 55, 100), ("workout_heart_rate", 100, 160), ("weight_kg", 45, 140)]:
    miss = real[col].isna()
    real.loc[miss, col] = draw(real[col], miss.sum(), lo, hi)

# ---------------- extra synthetic users --------------------------------------------
n_syn = N_TOTAL - n_real
syn = pd.DataFrame({
    "avg_daily_steps": draw(real.avg_daily_steps, n_syn, 500, 20000),
    "active_minutes": draw(real.active_minutes, n_syn, 0, 150),
    "avg_heart_rate": draw(real.avg_heart_rate, n_syn, 55, 100),
    "workout_heart_rate": draw(real.workout_heart_rate, n_syn, 100, 160),
    "weight_kg": draw(real.weight_kg, n_syn, 45, 140),
})

data = pd.concat([real.reset_index(drop=True), syn], ignore_index=True)
data["age"] = rng.integers(18, 66, N_TOTAL)              # synthetic for everyone
data["sex"] = rng.integers(0, 2, N_TOTAL)                 # 1 = male, 0 = female (synthetic)
data.insert(0, "user_id", [f"U{i:03d}" for i in range(1, N_TOTAL + 1)])

# integers are enough (and make life easier for the integer HE schemes)
for c in ["avg_daily_steps", "active_minutes", "avg_heart_rate", "workout_heart_rate", "weight_kg"]:
    data[c] = data[c].round().astype(int)

cols = ["user_id", "age", "sex", "weight_kg", "avg_daily_steps", "active_minutes",
        "avg_heart_rate", "workout_heart_rate"]
data[cols].to_csv(f"{SRC}/fitness_users.csv", index=False)   # saved next to the source CSVs
print(data[cols].head(8).to_string(index=False))
print(f"\n{N_TOTAL} users: {n_real} based on real data + {n_syn} synthetic -> {SRC}/fitness_users.csv")
print(data.drop(columns=["user_id"]).describe().round(1).to_string())