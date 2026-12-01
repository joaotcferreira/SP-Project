"""
Geração de datasets - cenario: empresa vs. WhatsApp.

1. Cria um conjunto-base de 100.000 numeros por parte (10.000 em comum),
   com numeros de telemovel portugueses aleatorios (prefixos 91, 92, 93, 96).
2. Exporta um TXT (um numero por linha, sem cabecalho, para o demo.exe).
"""
import csv, os, random, re

SEED = 2026
SIZES = [5_000, 10_000, 20_000, 50_000, 100_000]
OVERLAP = 0.10
PREFIXES = ["91", "92", "93", "96"]
rng = random.Random(SEED)

def random_numbers(k, exclude):
    out = set()
    while len(out) < k:
        n = rng.choice(PREFIXES) + f"{rng.randrange(10**7):07d}"
        if n not in exclude:
            out.add(n)
    return out

# ---- 1. conjunto-base -------------------------------------------------------
N = max(SIZES)
n_common = int(N * OVERLAP)
common = random_numbers(n_common, set())
only_emp = random_numbers(N - n_common, common)
only_wa = random_numbers(N - n_common, common | only_emp)
# listas ordenadas aleatoriamente uma unica vez -> subconjuntos encaixados
common, only_emp, only_wa = (rng.sample(sorted(s), len(s)) for s in (common, only_emp, only_wa))

def messy(n):
    r = rng.random()
    if r < 0.40: return "+351" + n
    if r < 0.55: return n                                   # sem indicativo
    if r < 0.65: return "00351" + n                         # 00 em vez de +
    if r < 0.80: return f"{n[:3]} {n[3:6]} {n[6:]}"         # com espacos
    if r < 0.90: return f"+351 {n[:3]} {n[3:6]} {n[6:]}"
    return f"  {n}-".replace("-", " ")                      # espacos a volta

def make_raw(numbers):
    raw = [messy(n) for n in numbers]
    dups = rng.sample(raw, len(raw) // 50)                  # ~2% duplicados
    raw += [messy(re.sub(r"\D", "", d)[-9:]) for d in dups]
    rng.shuffle(raw)
    return raw

def normalize(s):
    d = re.sub(r"\D", "", s)
    if d.startswith("00351"): d = d[5:]
    elif d.startswith("351") and len(d) == 12: d = d[3:]
    if not re.fullmatch(r"9[1236]\d{7}", d):
        return None
    return "+351" + d

def clean(raw):
    seen, out = set(), []
    for s in raw:
        n = normalize(s)
        if n and n not in seen:
            seen.add(n); out.append(n)
    return out

os.makedirs("raw", exist_ok=True); os.makedirs("csv", exist_ok=True); os.makedirs("txt", exist_ok=True)

def write(party, size, nums, raw):
    with open(f"raw/{party}_{size}_raw.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["phone_number"]); w.writerows([[x] for x in raw])
    with open(f"csv/{party}_{size}.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["phone_number"]); w.writerows([[x] for x in nums])
    with open(f"txt/{party}_{size}.txt", "w") as f:
        f.write("\n".join(nums) + "\n")

print(f"{'N':>7} | {'empresa':>7} | {'whatsapp':>8} | {'intersecao':>10} | {'%':>5}")
for size in SIZES:
    k = int(size * OVERLAP)
    emp = common[:k] + only_emp[:size - k]
    wa = common[:k] + only_wa[:size - k]
    raw_e, raw_w = make_raw(emp), make_raw(wa)
    ce, cw = clean(raw_e), clean(raw_w)
    rng.shuffle(ce); rng.shuffle(cw)
    assert len(ce) == len(cw) == size, (size, len(ce), len(cw))
    inter = len(set(ce) & set(cw))
    assert inter == k
    write("empresa", size, ce, raw_e); write("whatsapp", size, cw, raw_w)
    print(f"{size:>7} | {len(ce):>7} | {len(cw):>8} | {inter:>10} | {100*inter/size:>4.1f}%")
