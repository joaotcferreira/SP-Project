import json
import os
import zipfile

import pandas as pd
import tenseal as ts

# Lista de colunas do CSV que serao cifradas.
# Fica de fora o user_id, que é só para o Data Holder saber quem é quem, isto de forma anonimizada.
ATTRIBUTES = ["age", "sex", "weight_kg", "avg_daily_steps", "active_minutes",
              "avg_heart_rate", "workout_heart_rate"]


# Lê o CSV, ficando só com os atributos da constante acima.
# Devolve uma lista de registos, cada registo é uma lista de valores por utilizador.
def load_dataset(path="data/fitness_users.csv"):
    """Lista de registos: uma lista de valores por utilizador."""
    return pd.read_csv(path)[ATTRIBUTES].values.tolist()



def encrypt(values, filename, scheme="bfv"):
    """
    Cifra os valores e escreve um ficheiro zip com o contexto e os atributos cifrados.

    Parâmetros:
    - values: lista de registos (uma lista de valores por utilizador)
    - filename: nome do ficheiro zip a criar
    - scheme: "bfv" ou "ckks"
    """

    # Criação do contextos.
    # Este objeto é responsável por guardar os esquemas, parâmetros e chaves de encriptação.
    if scheme == "bfv":
        # Cria-se o objeto de contexto, definindo o esquema de encriptação (BFV), o grau do polinómio e o módulo plano.
        # E os parâmetros são escolhidos de forma a permitir encriptação de inteiros e operações homomórficas.
        # poly_modulus_degree: grau do polinómio (8192 é um valor comum, permite segurança razoável)
        # plain_modulus: módulo plano (um número primo grande, usado para encriptar
        context = ts.context(ts.SCHEME_TYPE.BFV, poly_modulus_degree=8192,
                             plain_modulus=1099511922689)
    elif scheme == "ckks":
        # Cria-se o objeto de contexto para o esquema CKKS, que permite encriptação de números reais (float).
        # poly_modulus_degree: grau do polinómio (8192 é um valor comum, permite segurança razoável)
        # coeff_mod_bit_sizes: lista de tamanhos de bits para os coeficientes do módulo (define a precisão e a segurança)
        context = ts.context(ts.SCHEME_TYPE.CKKS, poly_modulus_degree=8192,
                             coeff_mod_bit_sizes=[60, 40, 40, 60])
        
        # Define a escala global para o esquema CKKS, que controla a precisão dos números reais encriptados.
        context.global_scale = 2**40
    else:
        raise ValueError(f"Unknown encryption scheme: {scheme}")

    # Geração das chaves de encriptação e relinearização.
    # A chave de encriptação é usada para cifrar os dados.
    # A chave de relinearização é usada para operações homomórficas que aumentam o tamanho do ciphertext.

    context.generate_galois_keys()  
    context.generate_relin_keys()

    # Guardar o contexto COM chave secreta (fica só no Data Holder)
    os.makedirs("keys", exist_ok=True)
    with open(f"keys/{scheme}_secret.bin", "wb") as f:
        f.write(context.serialize(save_secret_key=True))

    # Transposição da matriz utilizadores x atributos
    # A biblioteca TenSEAL trabalha com vetores, por isso é mais fácil cifrar cada coluna (atributo) separadamente.
    columns = list(zip(*values))

    # Cifrar cada coluna (atributo) separadamente, usando o esquema escolhido.
    encrypted_columns = []
    for col in columns:
        if scheme == "bfv":
            encrypted_col = ts.bfv_vector(context, [int(v) for v in col])
        else:
            encrypted_col = ts.ckks_vector(context, [float(v) for v in col])
        encrypted_columns.append(encrypted_col)

    # Guardar o contexto SEM chave secreta (fica no Data User) e os atributos cifrados num ficheiro zip.
    os.makedirs("output", exist_ok=True)
    with zipfile.ZipFile(f"output/{filename}", "w") as zf:
        zf.writestr("context.bin", context.serialize(save_secret_key=False))
        zf.writestr("meta.json", json.dumps({"scheme": scheme,
                                             "n_users": len(values),
                                             "attributes": ATTRIBUTES}))
        for name, enc_col in zip(ATTRIBUTES, encrypted_columns):
            zf.writestr(f"{name}.bin", enc_col.serialize())

    print(f"{scheme.upper()}: {len(values)} utilizadores cifrados -> {filename}")


if __name__ == "__main__":
    data = load_dataset()
    encrypt(data, "enc_bfv.zip", "bfv")
    encrypt(data, "enc_ckks.zip", "ckks")