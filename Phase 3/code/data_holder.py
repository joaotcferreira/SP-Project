import csv
import json
import os
import sys
import time
import zipfile
from datetime import datetime

import numpy as np
import pandas as pd
import tenseal as ts

from Pyfhel import Pyfhel, PyCtxt


# Lista de colunas do CSV que serao cifradas.
# Fica de fora o user_id, que é só para o Data Holder saber quem é quem, isto de forma anonimizada.
ATTRIBUTES = ["age", "sex", "weight_kg", "avg_daily_steps", "active_minutes",
              "avg_heart_rate", "workout_heart_rate"]


# Módulo do texto em claro usado no BFV e no BGV (o mesmo nos dois, para a comparação ser justa).
# As contas são feitas módulo este número, por isso ele limita o maior valor representável:
# os valores ficam entre -t/2 e +t/2 (cerca de +-3.4e10). Tem de ser:
# - grande o suficiente para os resultados do Analyzer (o maior é a soma dos quadrados dos
#   passos, ~7e9); com o valor do tutorial (1032193) a soma dos passos já "dava a volta";
# - não demasiado grande: quanto maior o t, mais ruído é acrescentado em cada operação, e com
#   um primo de 41 bits o BGV ficava sem margem de ruído no cálculo das calorias (2 multiplicações
#   seguidas mais as rotações da soma), dando resultados errados;
# - primo e da forma 1 (mod 2N), para permitir vários valores por cifrado (batching).
# Este primo de 37 bits cumpre as três condições.
PLAIN_MODULUS = 68720050177


# Lê o CSV, ficando só com os atributos da constante acima.
# Devolve uma lista de registos, cada registo é uma lista de valores por utilizador.
def load_dataset(path="data/fitness_users.csv"):
    """Lista de registos: uma lista de valores por utilizador."""
    return pd.read_csv(path)[ATTRIBUTES].values.tolist()



def encrypt(values, filename, scheme="bfv"):
    """
    Cifra os valores e escreve um ficheiro zip com o contexto público e os atributos cifrados.

    Parâmetros:
    - values: lista de registos (uma lista de valores por utilizador)
    - filename: nome do ficheiro zip a criar (dentro da pasta output/)
    - scheme: "bfv", "ckks" ou "bgv"

    Devolve um dicionário com as métricas usadas na comparação entre esquemas:
    - keygen_s: tempo de criação do contexto e geração de todas as chaves (segundos)
    - encrypt_s: tempo de cifra de todos os atributos (segundos)
    - public_context_mb: tamanho do contexto público enviado ao Analyzer (MB)
    - ciphertext_kb: tamanho médio de um vetor cifrado (KB)
    - file_mb: tamanho total do ficheiro zip enviado ao Analyzer (MB)
    """

    # Início da medição do tempo de geração de chaves.
    # Usa-se time.perf_counter(), o relógio mais preciso do Python para medir intervalos de tempo.
    # A medição inclui a criação do contexto e a geração de todas as chaves (pública, secreta,
    # rotação e relinearização), para os três esquemas serem comparados da mesma forma.
    t_start = time.perf_counter()

    # Criação do contexto.
    # Este objeto guarda o esquema, os parâmetros e as chaves. Ao ser criado, o TenSEAL
    # gera automaticamente a chave pública (para cifrar) e a chave secreta (para decifrar).
    if scheme == "bfv":
        # Contexto para o esquema BFV, que trabalha com números inteiros e dá resultados exatos.
        # poly_modulus_degree: grau do polinómio N. Define a segurança (8192 -> 128 bits) e o
        #                      número de valores que cabem num único vetor cifrado.
        # plain_modulus: módulo do texto em claro (ver a explicação em PLAIN_MODULUS, no topo).
        context = ts.context(ts.SCHEME_TYPE.BFV, poly_modulus_degree=8192,
                             plain_modulus=PLAIN_MODULUS)
    elif scheme == "ckks":
        # Contexto para o esquema CKKS, que trabalha com números reais (float) e dá resultados aproximados.
        # poly_modulus_degree: grau do polinómio N (igual ao BFV, para a comparação ser justa).
        # coeff_mod_bit_sizes: tamanhos (em bits) dos primos do módulo dos coeficientes. Cada primo
        #                      do meio permite uma multiplicação: [60, 40, 40, 60] -> 2 multiplicações seguidas.
        context = ts.context(ts.SCHEME_TYPE.CKKS, poly_modulus_degree=8192,
                             coeff_mod_bit_sizes=[60, 40, 40, 60])

        # Escala global: o CKKS guarda cada número real multiplicado por 2^40 e arredondado.
        # Quanto maior a escala, maior a precisão dos valores cifrados.
        context.global_scale = 2**40
    elif scheme == "bgv":
        # Contexto para o esquema BGV (biblioteca Pyfhel), que tal como o BFV trabalha com inteiros.
        # Usa os mesmos parâmetros do BFV para a comparação ser justa:
        # n = grau do polinómio, t = módulo do texto em claro, sec = nível de segurança (bits).
        context = Pyfhel()
        context.contextGen(scheme="bgv", n=8192, t=PLAIN_MODULUS, sec=128)
        # No Pyfhel as chaves não são geradas automaticamente: keyGen() cria a chave pública
        # (para cifrar) e a chave secreta (para decifrar).
        context.keyGen()
    else:
        raise ValueError(f"Unknown encryption scheme: {scheme}")

    # Geração das chaves de avaliação (públicas, usadas pelo Data Analyzer para fazer contas):
    # - chaves de Galois (rotação): permitem rodar os valores dentro de um vetor cifrado,
    #   necessárias para somar todos os utilizadores (ex.: total de passos).
    # - chaves de relinearização: depois de multiplicar dois cifrados, o resultado aumenta de
    #   tamanho; estas chaves voltam a reduzi-lo (necessárias para a variância e as calorias).
    # As funções têm nomes diferentes no TenSEAL e no Pyfhel.
    if scheme == "bgv":
        context.rotateKeyGen()
        context.relinKeyGen()
    else:
        context.generate_galois_keys()
        context.generate_relin_keys()

    # Fim da medição do tempo de geração de chaves.
    keygen_time = time.perf_counter() - t_start

    # Guardar a chave secreta (fica só no Data Holder).
    # Estes ficheiros nunca são partilhados: quem os tiver consegue decifrar os dados.
    os.makedirs("keys", exist_ok=True)
    if scheme == "bgv":
        # No Pyfhel cada parte é convertida para bytes separadamente. Para decifrar, o Pyfhel
        # precisa dos parâmetros (contexto), da chave pública e da chave secreta.
        with open("keys/bgv_context.bin", "wb") as f:
            f.write(context.to_bytes_context())
        with open("keys/bgv_public_key.bin", "wb") as f:
            f.write(context.to_bytes_public_key())
        with open("keys/bgv_secret.bin", "wb") as f:
            f.write(context.to_bytes_secret_key())
    else:
        # No TenSEAL o contexto guarda tudo: serialize(save_secret_key=True) inclui a chave secreta.
        with open(f"keys/{scheme}_secret.bin", "wb") as f:
            f.write(context.serialize(save_secret_key=True))

    # Transposição da matriz utilizadores x atributos -> uma lista por atributo.
    # Um vetor cifrado guarda milhares de valores e cada operação é aplicada a todos ao mesmo
    # tempo. Cifrando cada atributo de todos os utilizadores num único vetor, uma só operação
    # processa os 100 utilizadores (ex.: passos x 0,75 calcula a distância de todos).
    columns = list(zip(*values))

    # Início da medição do tempo de cifra (só a cifra dos vetores, sem a escrita em disco).
    t_start = time.perf_counter()

    # Cifrar cada coluna (atributo) com a chave pública, usando o esquema escolhido.
    # O BFV só aceita inteiros e o CKKS trabalha com reais, daí a conversão de cada valor.
    # O Pyfhel (BGV) espera um array NumPy de inteiros de 64 bits.
    encrypted_columns = []
    for col in columns:
        if scheme == "bfv":
            encrypted_col = ts.bfv_vector(context, [int(v) for v in col])
        elif scheme == "ckks":
            encrypted_col = ts.ckks_vector(context, [float(v) for v in col])
        else:
            encrypted_col = context.encryptBGV(np.array(col, dtype=np.int64))
        encrypted_columns.append(encrypted_col)

    # Fim da medição do tempo de cifra.
    encrypt_time = time.perf_counter() - t_start

    # Escrever o ficheiro zip enviado ao Data Analyzer:
    # - contexto público (parâmetros, chave pública e chaves de avaliação, SEM chave secreta),
    #   permite fazer contas sobre os dados cifrados mas não decifrá-los;
    #   * TenSEAL: um único ficheiro context.bin
    #   * Pyfhel: um ficheiro por parte (context.bin, public_key.bin, relin_key.bin, rotate_key.bin)
    # - meta.json: informação não sensível (esquema, número de utilizadores, nomes dos atributos);
    # - <atributo>.bin: um vetor cifrado por atributo.
    os.makedirs("output", exist_ok=True)
    with zipfile.ZipFile(f"output/{filename}", "w") as zf:
        if scheme == "bgv":
            zf.writestr("context.bin", context.to_bytes_context())
            zf.writestr("public_key.bin", context.to_bytes_public_key())
            zf.writestr("relin_key.bin", context.to_bytes_relin_key())
            zf.writestr("rotate_key.bin", context.to_bytes_rotate_key())
        else:
            zf.writestr("context.bin", context.serialize(save_secret_key=False))
        zf.writestr("meta.json", json.dumps({"scheme": scheme,
                                             "n_users": len(values),
                                             "attributes": ATTRIBUTES}))
        for name, enc_col in zip(ATTRIBUTES, encrypted_columns):
            if scheme == "bgv":
                zf.writestr(f"{name}.bin", enc_col.to_bytes())
            else:
                zf.writestr(f"{name}.bin", enc_col.serialize())

    # Tamanhos usados na comparação (custo de comunicação entre o Data Holder e o Analyzer):
    # - contexto público: soma dos ficheiros que não são vetores cifrados nem o meta.json
    #   (no TenSEAL é só o context.bin, no Pyfhel são as quatro partes);
    # - vetor cifrado: média dos ficheiros dos atributos;
    # - ficheiro total: tamanho do zip.
    with zipfile.ZipFile(f"output/{filename}") as zf:
        sizes = {info.filename: info.file_size for info in zf.infolist()}
    ciphertext_sizes = [sizes[f"{name}.bin"] for name in ATTRIBUTES]
    public_context_size = sum(size for name, size in sizes.items()
                              if name != "meta.json" and name[:-4] not in ATTRIBUTES)

    metrics = {
        "scheme": scheme,
        "keygen_s": keygen_time,
        "encrypt_s": encrypt_time,
        "public_context_mb": public_context_size / 1e6,
        "ciphertext_kb": sum(ciphertext_sizes) / len(ciphertext_sizes) / 1e3,
        "file_mb": os.path.getsize(f"output/{filename}") / 1e6,
    }

    print(f"{scheme.upper()}: {len(values)} utilizadores cifrados -> output/{filename}")
    print(f"  geração de chaves: {keygen_time:.3f} s | cifra: {encrypt_time:.3f} s | "
          f"contexto público: {metrics['public_context_mb']:.1f} MB | "
          f"vetor cifrado: {metrics['ciphertext_kb']:.0f} KB | ficheiro: {metrics['file_mb']:.1f} MB")

    # As métricas são devolvidas para depois serem agregadas no benchmark (várias execuções).
    return metrics


def decrypt(filename):
    """
    Decifra um ficheiro zip e mostra os valores.

    Parâmetros:
    - filename: nome do ficheiro zip a decifrar (dentro da pasta output/)

    Devolve:
    - results: dicionário {nome: lista de valores decifrados}
    - metrics: dicionário com o esquema e o tempo de decifra (decrypt_s, em segundos)
    """

    with zipfile.ZipFile(f"output/{filename}") as zf:
        # Ler o meta.json (texto, não sensível) para saber o esquema usado, o número de
        # utilizadores e os nomes dos vetores cifrados que estão no zip.
        meta = json.loads(zf.read("meta.json"))
        scheme = meta["scheme"]
        n_users = meta["n_users"]

        # O zip pode ser de dois tipos:
        # - criado pelo encrypt(): tem "attributes" (um vetor por atributo, n_users valores cada);
        # - criado pelo Data Analyzer: tem "results", e cada resultado indica quantos valores ler
        #   ("slots": n_users para valores por utilizador, 1 para totais) e por quanto dividir
        #   depois de decifrar ("divide_by": número de utilizadores nas médias, ou a escala de
        #   vírgula fixa usada no BFV/BGV).
        if "results" in meta:
            entries = meta["results"]
        else:
            entries = [{"name": name, "slots": n_users, "divide_by": 1} for name in meta["attributes"]]

        # Carregar as chaves guardadas pelo encrypt() na pasta keys/ (só o Data Holder as tem).
        # Sem a chave secreta não é possível decifrar: é isto que impede o Analyzer de ver os dados.
        if scheme == "bgv":
            # No Pyfhel cada parte é carregada separadamente: parâmetros (contexto),
            # chave pública e chave secreta (o Pyfhel precisa das três para decifrar).
            context = Pyfhel()
            with open("keys/bgv_context.bin", "rb") as f:
                context.from_bytes_context(f.read())
            with open("keys/bgv_public_key.bin", "rb") as f:
                context.from_bytes_public_key(f.read())
            with open("keys/bgv_secret.bin", "rb") as f:
                context.from_bytes_secret_key(f.read())
        else:
            # No TenSEAL o contexto completo (com a chave secreta) está num único ficheiro.
            with open(f"keys/{scheme}_secret.bin", "rb") as f:
                context = ts.context_from(f.read())

        # Ler do zip os bytes de todos os vetores ANTES de medir o tempo, para que a medição
        # não inclua a leitura do disco (tal como o encrypt() não inclui a escrita).
        raw = {entry["name"]: zf.read(f"{entry['name']}.bin") for entry in entries}

        # Início da medição do tempo de decifra (só a conversão dos bytes e a decifra).
        t_start = time.perf_counter()

        results = {}
        for entry in entries:
            name = entry["name"]
            data = raw[name]
            if scheme == "bfv":
                values = ts.bfv_vector_from(context, data).decrypt()
            elif scheme == "ckks":
                values = ts.ckks_vector_from(context, data).decrypt()
            else:
                enc = PyCtxt(pyfhel=context)
                enc.from_bytes(data)
                values = context.decryptBGV(enc).tolist()
            results[name] = [v / entry["divide_by"] for v in values[:entry["slots"]]]

        # Fim da medição do tempo de decifra.
        decrypt_time = time.perf_counter() - t_start

    # Mostrar os resultados: os 5 primeiros valores de cada vetor.
    # Os valores do CKKS são aproximados (ex.: 12116.9999998), por isso são arredondados.
    print(f"{scheme.upper()}: output/{filename} decifrado em {decrypt_time:.3f} s")
    for name, values in results.items():
        shown = ", ".join(str(round(v, 2)) for v in values[:5])
        print(f"  {name:<20} {shown}, ...")

    metrics = {"scheme": scheme, "decrypt_s": decrypt_time}
    return results, metrics


def show_indicators(results, path="data/fitness_users.csv"):
    """
    Mostra os indicadores decifrados e compara-os com o mesmo cálculo feito em claro sobre o
    CSV original (o Data Holder tem os dados, por isso pode verificar se o resultado está certo).
    Devolve o maior erro relativo encontrado, usado para comparar a precisão dos esquemas.
    """
    df = pd.read_csv(path)

    # Cálculo em claro, com as mesmas fórmulas do Analyzer (valores de referência).
    def keytel(a, b, c, d):
        return df.active_minutes * (a + b * df.workout_heart_rate + c * df.weight_kg + d * df.age) / 4.184
    calories = (df.sex * keytel(-55.0969, 0.6309, 0.1988, 0.2017)
                + (1 - df.sex) * keytel(-20.4022, 0.4472, -0.1263, 0.0740))
    expected = {
        "mean_daily_steps": df.avg_daily_steps.mean(),
        "std_daily_steps": df.avg_daily_steps.std(ddof=0),
        "mean_heart_rate": df.avg_heart_rate.mean(),
        "daily_distance_m": (df.avg_daily_steps * 0.75).values,
        "daily_exercise_calories": calories.values,
        "mean_exercise_calories": calories.mean(),
    }

    # Valores decifrados. A variância é calculada aqui a partir da média dos quadrados:
    # Var(x) = média(x^2) - média(x)^2 (o desvio padrão é a raiz quadrada da variância).
    mean_steps = results["mean_daily_steps"][0]
    variance = results["mean_sq_daily_steps"][0] - mean_steps ** 2
    obtained = {
        "mean_daily_steps": mean_steps,
        "std_daily_steps": max(variance, 0) ** 0.5,
        "mean_heart_rate": results["mean_heart_rate"][0],
        "daily_distance_m": np.array(results["daily_distance_m"]),
        "daily_exercise_calories": np.array(results["daily_exercise_calories"]),
        "mean_exercise_calories": results["mean_exercise_calories"][0],
    }

    # Erro relativo de cada indicador face ao cálculo em claro
    # (nos indicadores por utilizador, o maior erro entre todos os utilizadores).
    # Divide-se por max(|valor em claro|, 1) para não dividir por zero quando o valor certo é 0
    # (ex.: calorias de um utilizador com 0 minutos de atividade).
    max_error = 0
    print(f"  {'Indicador':<36} {'Decifrado':>12}   {'Em claro':>12}   Erro relativo")
    for name in expected:
        got, ref = np.atleast_1d(obtained[name]), np.atleast_1d(expected[name])
        error = float(np.max(np.abs(got - ref) / np.maximum(np.abs(ref), 1)))
        max_error = max(max_error, error)
        label = name if got.size == 1 else f"{name} (utiliz. 1)"
        print(f"  {label:<36} {got[0]:>12.3f}   {ref[0]:>12.3f}   {error:.2e}")
    return max_error


# Guarda as métricas de uma execução num ficheiro CSV (uma linha por esquema e execução).
# O ficheiro não é apagado entre execuções: cada vez que o programa corre acrescenta novas
# linhas, o que permite depois calcular a média e o desvio padrão de várias execuções.
# A coluna "timestamp" indica quando foi feita cada execução.
def save_metrics(metrics, path="results/metrics_encrypt.csv"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    row = {"timestamp": datetime.now().isoformat(timespec="seconds"), **metrics}
    new_file = not os.path.exists(path)
    with open(path, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(row.keys()))
        if new_file:                     # o cabeçalho só é escrito na primeira vez
            writer.writeheader()
        writer.writerow(row)


if __name__ == "__main__":
    # Modos de utilização:
    #   python data_holder.py encrypt  -> cifra o dataset com os três esquemas (envia ao Analyzer)
    #   python data_holder.py decrypt  -> decifra os resultados devolvidos pelo Analyzer
    mode = sys.argv[1] if len(sys.argv) > 1 else "encrypt"
    schemes = ["bfv", "ckks", "bgv"]

    if mode == "encrypt":
        data = load_dataset()
        for scheme in schemes:
            metrics = encrypt(data, f"enc_{scheme}.zip", scheme)
            save_metrics(metrics)
        print("Métricas guardadas em results/metrics_encrypt.csv")

    elif mode == "decrypt":
        # Decifrar os resultados do Analyzer, mostrar os indicadores e guardar o tempo de
        # decifra e o maior erro relativo face ao cálculo em claro.
        for scheme in schemes:
            results, metrics = decrypt(f"res_{scheme}.zip")
            metrics["max_rel_error"] = show_indicators(results)
            save_metrics(metrics, "results/metrics_decrypt.csv")
            print()
        print("Métricas guardadas em results/metrics_decrypt.csv")