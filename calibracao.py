
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from cs_de import cs_de_rtt, SPEED_OF_LIGHT_M_PER_S as C

SES = "sessoes/20260623_dataset"
K = 0.5 / 2.0 * (C / 1e9)          # metros por unidade de RTT bruto (~0.0749)
DIST = {1: "01m", 2: "02m", 3: "03m", 4: "04m", 5: "05m",
        6: "06m", 7: "07m", 8: "08m", 9: "09m", 10: "10m"}
EXCLUIDAS = {3, 8}                  # capturas defeituosas (RTT fora da reta)


def raw_por_distancia(fn):
    """Mediana de rtt_acc/count entre os procedimentos (meio-ns por step)."""
    df = pd.read_csv(os.path.join(SES, fn + ".csv"))
    vals = []
    for (proc, ap), g in df.groupby(["procedure", "ap"]):
        acc = float(g["rtt_acc_half_ns"].iloc[0]); 
        cnt = int(g["rtt_count"].iloc[0])
        if cnt > 0:
            vals.append(acc / cnt)

    return float(np.median(vals))


def rtt_calibrado(fn, offset):
    """Mediana do RTT calibrado (m) entre os procedimentos."""
    df = pd.read_csv(os.path.join(SES, fn + ".csv"))
    vals = []
    for (proc, ap), g in df.groupby(["procedure", "ap"]):
        r = cs_de_rtt(int(g["rtt_acc_half_ns"].iloc[0]),
                      int(g["rtt_count"].iloc[0]), offset)
        if r > 0:
            vals.append(r)
    return float(np.median(vals))


# ---- (1) derivacao do offset (so nas 8 distancias validas) ----
print("(1) DERIVACAO DO OFFSET (mediana de dois niveis, distancias validas)\n")
print("dist | raw/step (meio-ns) | offset que zera o erro")
print("-" * 52)
offsets = []
for d in sorted(DIST):
    if d in EXCLUIDAS:
        continue
    raw = raw_por_distancia(DIST[d])
    off_d = d / K - raw
    offsets.append(off_d)
    print("%3dm | %+16.2f | %18.2f" % (d, raw, off_d))
offset_adotado = float(np.median(offsets))
print("-" * 52)
print("mediana dos offsets = %.2f  ->  offset adotado = %d unidades\n"
      % (offset_adotado, round(offset_adotado)))

OFFSET = float(round(offset_adotado))   # inteiro adotado (coerente com a 3.4.5)

# ---- (2) Tabela 10 com o offset adotado ----
print("(2) Calibração")
print("Distancia real (m) | RTT Calibrado (m) | Erro (m) | obs")
print("-" * 60)
for d in sorted(DIST):
    rc = rtt_calibrado(DIST[d], OFFSET)
    obs = "EXCLUIDA (defeituosa)" if d in EXCLUIDAS else ""
    print("%18d | %17.2f | %+7.2f | %s" % (d, rc, rc - d, obs))
print("-" * 60)
print("(as duas saidas usam o mesmo offset; copie a Tabela 10 acima para o doc)")
