"""Gera datasets de validacao com 250.000 e 500.000 elementos por parte,
encaixados nos de 100.000 ja existentes (cada um contem o anterior), com 10% de intersecao.
Uso: python3 gerar_grandes.py <pasta_com_os_txt_de_100000>
"""
import random, sys, os
D = sys.argv[1] if len(sys.argv) > 1 else "txt"
rng = random.Random(20261113)
E = open(f"{D}/empresa_100000.txt").read().split()
W = open(f"{D}/whatsapp_100000.txt").read().split()
common = sorted(set(E) & set(W)); only_e = sorted(set(E) - set(W)); only_w = sorted(set(W) - set(E))
used = set(E) | set(W)
def novos(k):
    out = []
    while len(out) < k:
        n = "+351" + rng.choice("1236").join(["9", ""]) + f"{rng.randrange(10**7):07d}"
        if n not in used: used.add(n); out.append(n)
    return out
prev = 100_000
for n in (250_000, 500_000):
    k_new = (n - prev) // 10
    c = novos(k_new); common += c
    only_e += novos((n - prev) - k_new); only_w += novos((n - prev) - k_new)
    e = common + only_e; w = common + only_w
    rng.shuffle(e); rng.shuffle(w)
    assert len(e) == len(w) == n and len(set(e) & set(w)) == n // 10
    open(f"{D}/empresa_{n}.txt", "w").write("\n".join(e) + "\n")
    open(f"{D}/whatsapp_{n}.txt", "w").write("\n".join(w) + "\n")
    print(n, "ok: intersecao", n // 10)
    prev = n
