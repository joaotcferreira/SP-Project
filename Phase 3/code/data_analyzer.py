import csv
import json
import os
import sys
import time
import zipfile
from datetime import datetime

import numpy as np
import tenseal as ts

from Pyfhel import Pyfhel, PyCtxt


# Coeficientes das equações de Keytel et al. (2005) para as calorias gastas por minuto de exercício:
#   kcal/min = (a + b * FC + c * peso + d * idade) / 4.184
# (a divisão por 4.184 converte kJ em kcal). As equações são diferentes para homens e mulheres.
KEYTEL_MALE = {"a": -55.0969, "b": 0.6309, "c": 0.1988, "d": 0.2017}
KEYTEL_FEMALE = {"a": -20.4022, "b": 0.4472, "c": -0.1263, "d": 0.0740}

# Comprimento médio da passada (metros), usado para estimar a distância: distância = passos x 0.75
STRIDE_M = 0.75

# O BFV e o BGV só trabalham com inteiros, por isso as constantes com casas decimais são
# multiplicadas por uma escala e arredondadas (representação em "vírgula fixa"). O Data Holder
# divide o resultado decifrado pela mesma escala. O CKKS trabalha com reais e não precisa disto.
SCALE_STRIDE = 100      # 0.75 -> 75
SCALE_KEYTEL = 10000    # ex.: 0.6309 / 4.184 = 0.150789 -> 1508


class Operations:
    """
    Operações homomórficas usadas pelo Analyzer, com a mesma interface para os três esquemas.
    O TenSEAL (BFV e CKKS) permite usar os operadores normais (+, -, *), enquanto o Pyfhel (BGV)
    precisa de funções próprias e de codificar as constantes antes de as usar.
    """

    def __init__(self, scheme, context, n_users):
        self.scheme = scheme
        self.context = context
        self.n_users = n_users

    def add(self, a, b):                     # cifrado + cifrado
        if self.scheme == "bgv":
            return self.context.add(a, b, in_new_ctxt=True)
        return a + b

    def sub(self, a, b):                     # cifrado - cifrado
        if self.scheme == "bgv":
            return self.context.sub(a, b, in_new_ctxt=True)
        return a - b

    def mul(self, a, b):                     # cifrado x cifrado (seguido de relinearização)
        if self.scheme == "bgv":
            result = self.context.multiply(a, b, in_new_ctxt=True)
            self.context.relinearize(result)
            return result
        return a * b                         # o TenSEAL relineariza automaticamente

    def mul_const(self, a, k):               # cifrado x constante em claro
        if self.scheme == "bgv":
            return self.context.multiply_plain(a, self._encode(k), in_new_ctxt=True)
        return a * k

    def add_const(self, a, k):               # cifrado + constante em claro
        if self.scheme == "bgv":
            return self.context.add_plain(a, self._encode(k), in_new_ctxt=True)
        return a + k

    def total(self, a):
        """Soma os valores de todos os utilizadores; o resultado fica na primeira posição."""
        if self.scheme == "bgv":
            # Rodar e somar: ao somar o vetor com uma cópia rodada 1, 2, 4, ... posições,
            # a primeira posição acumula a soma de todas. Com 100 utilizadores bastam
            # 7 rotações (2^7 = 128 >= 100). Usa as chaves de rotação enviadas pelo Data Holder.
            result, step = a, 1
            while step < self.n_users:
                result = self.add(result, self.context.rotate(result, step, in_new_ctxt=True))
                step *= 2
            return result
        return a.sum()                       # no TenSEAL o sum() faz as rotações internamente

    def _encode(self, k):
        # O Pyfhel só multiplica/soma cifrados por textos em claro codificados:
        # cria-se um vetor com a constante repetida em todas as posições.
        return self.context.encodeBGV(np.full(self.context.get_nSlots(), int(k), dtype=np.int64))


def load_encrypted(filename):
    """
    Lê o ficheiro zip enviado pelo Data Holder: contexto PÚBLICO e vetores cifrados.
    Devolve o meta.json, o contexto e um dicionário {atributo: vetor cifrado}.
    """
    with zipfile.ZipFile(f"output/{filename}") as zf:
        meta = json.loads(zf.read("meta.json"))
        scheme = meta["scheme"]

        # Carregar o contexto público (sem chave secreta: o Analyzer não consegue decifrar).
        if scheme == "bgv":
            context = Pyfhel()
            context.from_bytes_context(zf.read("context.bin"))
            context.from_bytes_public_key(zf.read("public_key.bin"))
            context.from_bytes_relin_key(zf.read("relin_key.bin"))
            context.from_bytes_rotate_key(zf.read("rotate_key.bin"))
        else:
            context = ts.context_from(zf.read("context.bin"))

        # Converter os bytes de cada atributo de volta num vetor cifrado.
        encrypted = {}
        for name in meta["attributes"]:
            data = zf.read(f"{name}.bin")
            if scheme == "bfv":
                encrypted[name] = ts.bfv_vector_from(context, data)
            elif scheme == "ckks":
                encrypted[name] = ts.ckks_vector_from(context, data)
            else:
                encrypted[name] = PyCtxt(pyfhel=context)
                encrypted[name].from_bytes(data)
    return meta, context, encrypted


def analyze(filename_in, filename_out):
    """
    Calcula os indicadores sobre os dados cifrados e escreve os resultados (cifrados) num zip.

    Parâmetros:
    - filename_in: ficheiro zip recebido do Data Holder (dentro da pasta output/)
    - filename_out: ficheiro zip com os resultados, para devolver ao Data Holder (em output/)

    Devolve um dicionário com o tempo (segundos) de cada indicador e o tempo total.
    """
    meta, context, enc = load_encrypted(filename_in)
    scheme, n_users = meta["scheme"], meta["n_users"]
    ops = Operations(scheme, context, n_users)
    integer = scheme in ("bfv", "bgv")       # esquemas que precisam de vírgula fixa

    # Cada resultado fica com: nome, vetor cifrado, quantos valores ler ao decifrar ("slots")
    # e por quanto dividir depois de decifrar ("divide_by"). Como o BFV e o BGV não fazem
    # divisões, as médias e as escalas de vírgula fixa são aplicadas pelo Data Holder.
    results = []
    times = {}

    # 1) Média dos passos diários e da frequência cardíaca (só somas).
    #    O Analyzer calcula a soma de todos os utilizadores; o Data Holder divide por n.
    t_start = time.perf_counter()
    results.append(("mean_daily_steps", ops.total(enc["avg_daily_steps"]), 1, n_users))
    results.append(("mean_heart_rate", ops.total(enc["avg_heart_rate"]), 1, n_users))
    times["means_s"] = time.perf_counter() - t_start

    # 2) Variância dos passos diários: Var(x) = média(x^2) - média(x)^2.
    #    O Analyzer calcula a soma dos quadrados (cifrado x cifrado, depois soma de todos);
    #    o Data Holder divide por n e subtrai o quadrado da média.
    t_start = time.perf_counter()
    steps_sq = ops.mul(enc["avg_daily_steps"], enc["avg_daily_steps"])
    results.append(("mean_sq_daily_steps", ops.total(steps_sq), 1, n_users))
    times["variance_s"] = time.perf_counter() - t_start

    # 3) Distância diária de cada utilizador: passos x 0.75 m (cifrado x constante).
    t_start = time.perf_counter()
    if integer:
        distance = ops.mul_const(enc["avg_daily_steps"], round(STRIDE_M * SCALE_STRIDE))
        results.append(("daily_distance_m", distance, n_users, SCALE_STRIDE))
    else:
        distance = ops.mul_const(enc["avg_daily_steps"], STRIDE_M)
        results.append(("daily_distance_m", distance, n_users, 1))
    times["distance_s"] = time.perf_counter() - t_start

    # 4) Calorias gastas em exercício por dia (Keytel et al., 2005):
    #      C = s * t * L_homem + (1 - s) * t * L_mulher
    #    onde s = sexo (1 homem, 0 mulher), t = minutos ativos e
    #    L = (a + b*FC + c*peso + d*idade) / 4.184 são as calorias por minuto.
    #    O sexo também está cifrado, por isso o Analyzer calcula as duas equações e "escolhe" a
    #    correta multiplicando por s ou por (1 - s), sem nunca saber o sexo de ninguém.
    #    Para gastar só 2 multiplicações seguidas (o máximo do CKKS com estes parâmetros):
    #      - s*t e (1-s)*t = t - s*t   -> 1 multiplicação entre cifrados
    #      - L_homem e L_mulher         -> multiplicações por constantes (1 nível)
    #      - (s*t)*L_homem + (t - s*t)*L_mulher -> 2.ª multiplicação entre cifrados
    t_start = time.perf_counter()
    scale = SCALE_KEYTEL if integer else 1

    def calories_per_minute(coef):
        # L = (a + b*FC + c*peso + d*idade) / 4.184, com os coeficientes já divididos por 4.184
        # (e em vírgula fixa nos esquemas de inteiros).
        k = {key: value / 4.184 * scale for key, value in coef.items()}
        if integer:
            k = {key: round(value) for key, value in k.items()}
        L = ops.mul_const(enc["workout_heart_rate"], k["b"])
        L = ops.add(L, ops.mul_const(enc["weight_kg"], k["c"]))
        L = ops.add(L, ops.mul_const(enc["age"], k["d"]))
        return ops.add_const(L, k["a"])

    s_t = ops.mul(enc["sex"], enc["active_minutes"])        # s * t
    not_s_t = ops.sub(enc["active_minutes"], s_t)            # (1 - s) * t = t - s*t
    calories = ops.add(ops.mul(s_t, calories_per_minute(KEYTEL_MALE)),
                       ops.mul(not_s_t, calories_per_minute(KEYTEL_FEMALE)))
    results.append(("daily_exercise_calories", calories, n_users, scale))
    results.append(("mean_exercise_calories", ops.total(calories), 1, scale * n_users))
    times["calories_s"] = time.perf_counter() - t_start

    times["total_s"] = sum(times.values())

    # Escrever os resultados (cifrados) para o Data Holder.
    # Não é preciso enviar o contexto: o Data Holder já tem as chaves.
    os.makedirs("output", exist_ok=True)
    with zipfile.ZipFile(f"output/{filename_out}", "w") as zf:
        zf.writestr("meta.json", json.dumps({
            "scheme": scheme,
            "n_users": n_users,
            "results": [{"name": name, "slots": slots, "divide_by": div}
                        for name, _, slots, div in results],
        }))
        for name, ct, _, _ in results:
            zf.writestr(f"{name}.bin", ct.to_bytes() if scheme == "bgv" else ct.serialize())

    print(f"{scheme.upper()}: indicadores calculados em {times['total_s']:.3f} s -> output/{filename_out}")
    print("  " + " | ".join(f"{k[:-2]}: {v:.3f} s" for k, v in times.items() if k != "total_s"))
    return {"scheme": scheme, **times}


# Guarda as métricas de uma execução num ficheiro CSV (uma linha por esquema e execução),
# tal como no Data Holder, para depois calcular médias de várias execuções.
def save_metrics(metrics, path="results/metrics_analyze.csv"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    row = {"timestamp": datetime.now().isoformat(timespec="seconds"), **metrics}
    new_file = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        if new_file:
            writer.writeheader()
        writer.writerow(row)


if __name__ == "__main__":
    # Por omissão analisa os três esquemas; também se pode indicar só um: python data_analyzer.py bgv
    schemes = sys.argv[1:] or ["bfv", "ckks", "bgv"]
    for scheme in schemes:
        metrics = analyze(f"enc_{scheme}.zip", f"res_{scheme}.zip")
        save_metrics(metrics)
    print("Métricas guardadas em results/metrics_analyze.csv")
