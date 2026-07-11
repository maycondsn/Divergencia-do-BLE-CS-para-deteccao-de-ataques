
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

ATK = "sessoes/atacado"
CLEAN = ["02m", "06m", "07m", "10m"]
WS = [1, 10, 20, 40]
NBINS = 30
C_NORM = "#378ADD"
C_ATK = "#D85A30"


def ler(rotulo):
    df = pd.read_csv(os.path.join(ATK, rotulo + ".csv"))
    df = df[df["rtt_orig"] > 0]
    return (df["rtt_minus_ifft_orig"].dropna().to_numpy(),
            df["rtt_minus_ifft_atk"].dropna().to_numpy())


def win_medians(arr, w):
    n = len(arr) // w
    return np.array([np.median(arr[i * w:(i + 1) * w]) for i in range(n)])


def pooled(w):
    B, A = [], []
    for r in CLEAN:
        base, atk = ler(r)
        m0 = np.median(base)
        B.append(win_medians(base - m0, w))
        A.append(win_medians(atk - m0, w))
    return np.concatenate(B), np.concatenate(A)


def sep_desvios(b, a):
    # largura = MAD puro do conjunto normal (sem fator 1.4826)
    mad = np.median(np.abs(b - np.median(b)))
    return (np.median(a) - np.median(b)) / (mad + 1e-9)


fig, axes = plt.subplots(2, 2, figsize=(11, 7.5))
for ax, w in zip(axes.ravel(), WS):
    b, a = pooled(w)
    lo = min(b.min(), a.min()); hi = max(b.max(), a.max())
    bins = np.linspace(lo, hi, NBINS)
    ax.hist(b, bins=bins, color=C_NORM, alpha=0.6, label="sem ataque")
    ax.hist(a, bins=bins, color=C_ATK, alpha=0.6, label="com ataque")
    ax.axvline(np.median(b), color=C_NORM, lw=1.5, ls="--")
    ax.axvline(np.median(a), color=C_ATK, lw=1.5, ls="--")
    ax.set_title("W = %d   (afastamento ≈ %.1f)" % (w, sep_desvios(b, a)),
                 fontsize=11)
    ax.set_xlabel("divergência da janela em relação à base (m)", fontsize=9)
    ax.set_ylabel("número de janelas", fontsize=9)
    ax.grid(ls=":", alpha=0.3)
    if w == 1:
        h, l = ax.get_legend_handles_labels()
        h.append(Line2D([0], [0], color="gray", lw=1.5, ls="--"))
        l.append("mediana de cada conjunto")
        ax.legend(h, l, loc="upper right", fontsize=8.5)

#fig.suptitle("Separação entre janelas normais e atacadas conforme W cresce",
#             fontsize=12)
fig.tight_layout()
out = "analise/hist_progressao.png"
os.makedirs("analise", exist_ok=True)
fig.savefig(out, dpi=150)
print("salvo:", out)
for w in WS:
    b, a = pooled(w)
    print("W=%2d: %d janelas/monte | centro normal=%.2f atacado=%.2f | separacao=%.1f desvios"
          % (w, len(b), np.median(b), np.median(a), sep_desvios(b, a)))
