import os
import numpy as np
import pandas as pd

ATK = "sessoes/atacado"
FP = 0.05
WINDOWS = [1, 5, 10, 20, 40]

# rotulo -> (reducao ~m do ataque, regime)
DIST = {
    "01m": (-1.0, "Limpo"),
    "02m": (-2.0, "Limpo"),
    "06m": (-2.0, "Limpo"),
    "07m": (-2.0, "Limpo"),
    "10m": (-2.0, "Limpo"),
    "04m": (-2.0, "Multicaminho"),
    "05m": (-2.0, "Multicaminho"),
    "09m": (-2.0, "Multicaminho"),
}


def ler_divergencias(rotulo):
    """Le base e atacada da serie RTT-IFFT de um arquivo atacado."""
    df = pd.read_csv(os.path.join(ATK, rotulo + ".csv"))
    df = df[df["rtt_orig"] > 0]                      # RTT do firmware tem clamp em 0
    base = df["rtt_minus_ifft_orig"].dropna().to_numpy()
    atk = df["rtt_minus_ifft_atk"].dropna().to_numpy()
    return base, atk


def win_medians(arr, w):
    n = len(arr) // w
    return np.array([np.median(arr[i * w:(i + 1) * w]) for i in range(n)])


def detect(base, atk, w):
    wb = win_medians(base, w); wa = win_medians(atk, w)
    if len(wb) < 1 or len(wa) < 1:
        return float("nan")
    thr = float(np.percentile(wb, 100 * (1 - FP)))
    return 100.0 * np.mean(wa > thr)


cache = {r: ler_divergencias(r) for r in DIST}

# ordem: limpos primeiro, depois multicaminho
ordem = ([r for r in DIST if DIST[r][1] == "Limpo"] +
         [r for r in DIST if DIST[r][1] == "Multicaminho"])

print("Deteccao (%) por distancia x tamanho de janela W  |  FP alvo = 5%")
print("(consome sessoes/atacado/; regime vem do MAD)\n")
hdr = "dist | ataque | regime       |" + "".join("  W=%-2d " % w for w in WINDOWS)
print(hdr)
print("-" * len(hdr))
last = None
for r in ordem:
    red, reg = DIST[r]
    if last == "Limpo" and reg == "Multicaminho":
        print("-" * len(hdr))
    last = reg
    base, atk = cache[r]
    row = "%3s | %+4.0f m | %-12s |" % (r, red, reg)
    for w in WINDOWS:
        row += " %4.0f%% " % detect(base, atk, w)
    print(row)
print("-" * len(hdr))

print("\nnumero de janelas por distancia (W=40):")
for r in ordem:
    base, atk = cache[r]
    print("  %3s (%-12s): %d procedimentos atacados -> %d janelas de 40"
          % (r, DIST[r][1], len(atk), len(atk) // 40))
