"""Procura colisoes de 32 bits entre os hashes da Empresa e do WhatsApp (protocolo Naive).
Uso: python3 colisoes.py /tmp/cli.txt /tmp/srv.txt
"""
import struct, sys

def meus_hashes(path):
    hs, on = [], False
    for l in open(path, encoding="utf-8", errors="ignore"):
        l = l.strip()
        if l.startswith("Hashes of my elements"): on = True; continue
        if l.startswith("Hashes of partner"): break
        if on and l: hs.append(bytes.fromhex(l))
    return hs

emp, wa = meus_hashes(sys.argv[1]), meus_hashes(sys.argv[2])
for nome, path, hs in [("Empresa", sys.argv[1], emp), ("WhatsApp", sys.argv[2], wa)]:
    if not hs:
        linhas = open(path, errors="ignore").read().splitlines()
        print(f"ERRO: nao encontrei a seccao 'Hashes of my elements' em {path} ({nome}).")
        print(f"O ficheiro tem {len(linhas)} linhas. Primeiras linhas:")
        for l in linhas[:8]: print("   ", l[:100])
        sys.exit(1)
print("hashes empresa:", len(emp), "| hashes whatsapp:", len(wa), "| bytes por hash:", len(emp[0]))
wa_set = set(wa)
reais = sum(h in wa_set for h in emp)
print("intersecao real (hashes completos iguais):", reais)

def k64(h): return struct.unpack("<Q", h[:8].ljust(8, b"\0"))[0]
for nome, f in [("GLib antiga  (32 bits baixos)", lambda v: v & 0xffffffff),
                ("GLib recente (v ^ v>>32)", lambda v: (v ^ (v >> 32)) & 0xffffffff)]:
    tab = {}
    for h in emp: tab.setdefault(f(k64(h)), []).append(h)
    falsos = [(w, e) for w in wa for e in tab.get(f(k64(w)), []) if e != w]
    print(f"{nome}: {reais + len(falsos)} resultados -> {len(falsos)} falso(s) positivo(s)")
    for w, e in falsos:
        print("   WhatsApp", w.hex(), " colide com Empresa", e.hex())
