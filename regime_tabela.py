"""regime_tabela.py - separa as distancias em dois regimes por dispersao.

CONSOME os arquivos atacados. Para cada distancia:
  - div_MAD: dispersao (MAD) da divergencia RTT-IFFT no baseline (coluna
    rtt_minus_ifft_orig), sem ataque. Mede o quao instavel/multicaminho e o ponto.
  - deteccao@W40: taxa de deteccao (janela W=40, FP alvo 5%) sob o ataque ja
    aplicado no arquivo (coluna rtt_minus_ifft_atk).

Ordena por div_MAD para evidenciar o vao que separa os dois regimes.

"""
import os
import numpy as np
import pandas as pd

ATK = "sessoes/atacado"
FP = 0.05
W = 40
TAU = 1.5
DIST = ["01m", "02m", "04m", "05m", "06m", "07m", "09m", "10m"]


def ler_divergencias(rotulo):
    df = pd.read_csv(os.path.join(ATK, rotulo + ".csv"))
    df = df[df["rtt_orig"] > 0]
    base = df["rtt_minus_ifft_orig"].dropna().to_numpy()
    atk = df["rtt_minus_ifft_atk"].dropna().to_numpy()
    return base, atk


def mad(a):
    return float(np.median(np.abs(a - np.median(a))))


def win_medians(arr, w):
    n = len(arr) // w
    return np.array([np.median(arr[i * w:(i + 1) * w]) for i in range(n)])


def detect(base, atk, w):
    wb = win_medians(base, w); wa = win_medians(atk, w)
    if len(wb) < 1 or len(wa) < 1:
        return float("nan")
    thr = float(np.percentile(wb, 100 * (1 - FP)))
    return 100.0 * np.mean(wa > thr)


rows = []
for r in DIST:
    base, atk = ler_divergencias(r)
    rows.append((r, mad(base), detect(base, atk, W)))
rows.sort(key=lambda x: x[1])   # ordena por div_MAD

print("Ordenado por div_MAD (dispersao da divergencia no baseline). tau = %.1f m\n" % TAU)
print("dist | div_MAD | regime        | deteccao@W40 | detector")
print("-" * 62)
for r, dm, det in rows:
    regime = "LIMPO" if dm <= TAU else "MULTICAMINHO"
    acao = "decide" if dm <= TAU else "ABSTEM"
    print("%3s | %6.2f  | %-13s | %10.0f%% | %s" % (r, dm, regime, det, acao))
print("-" * 62)

limpos = [x for x in rows if x[1] <= TAU]
multi = [x for x in rows if x[1] > TAU]
print("\nvao: maior div_MAD limpo = %.2f  <  menor div_MAD multicaminho = %.2f"
      % (max(x[1] for x in limpos), min(x[1] for x in multi)))
print("tau = %.1f cai dentro do vao (nao depende do valor exato)." % TAU)
