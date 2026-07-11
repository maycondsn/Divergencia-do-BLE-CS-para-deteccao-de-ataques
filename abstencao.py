import os
import numpy as np
import pandas as pd

ATK = "sessoes/atacado"
TAU = 1.5
DIST = ["01m", "02m", "03m", "04m", "05m", "06m", "07m", "08m", "09m", "10m"]
OBS = {"03m": "descartado (RTT implausivel)", "08m": "descartado (captura defeituosa)",
       "04m": "multicaminho", "05m": "multicaminho", "09m": "multicaminho"}


def base_div(rotulo):
    df = pd.read_csv(os.path.join(ATK, rotulo + ".csv"))
    df = df[df["rtt_orig"] > 0]
    return df["rtt_minus_ifft_orig"].dropna().to_numpy()


def mad(a):
    return float(np.median(np.abs(a - np.median(a))))


print("div_MAD por distancia e decisao do detector (tau = %.1f m):\n" % TAU)
print("dist | div_MAD | decisao   | observacao")
print("-" * 58)
for r in DIST:
    dm = mad(base_div(r))
    dec = "decide" if dm <= TAU else "ABSTEM"
    print("%3s | %6.2f  | %-9s | %s" % (r, dm, dec, OBS.get(r, "")))
