import os, sys, math
sys.path.insert(0, ".")
import numpy as np
import pandas as pd
from cs_de import (CS_DE_NUM_CHANNELS as N, cs_de_combined_iq_calculate,
                   cs_de_ifft, cs_de_phase_slope, cs_de_rtt)

SES = "sessoes/20260623_dataset"
OFFSET = 87.0
CLEAN = {1: "01m", 2: "02m", 6: "06m", 7: "07m", 10: "10m"}
KIDX = np.arange(N)

# valores da tabela de variaveis manipuladas
DELAY_VALS = [-400, -200, -100, -50, 0, 50, 100, 200, 400]
RAMP_VALS = [-0.5, -0.2, -0.1, -0.05, 0, 0.05, 0.1, 0.2, 0.5]
RAMP_LINEAR = 0.2                       # faixa linear do IFFT/PS (|v| <= 0.2)
CONST_VALS = [0, math.pi / 4, math.pi / 2, math.pi]

procs = []
for d, fn in CLEAN.items():
    df = pd.read_csv(os.path.join(SES, fn + ".csv"))
    for (proc, ap), g in df.groupby(["procedure", "ap"]):
        ch = g["channel"].to_numpy().astype(int)
        m = (ch >= 0) & (ch < N)
        il = np.zeros(N); ql = np.zeros(N); ir = np.zeros(N); qr = np.zeros(N)
        il[ch[m]] = g["i_local"].to_numpy(float)[m]
        ql[ch[m]] = g["q_local"].to_numpy(float)[m]
        ir[ch[m]] = g["i_remote"].to_numpy(float)[m]
        qr[ch[m]] = g["q_remote"].to_numpy(float)[m]
        acc = int(g["rtt_acc_half_ns"].iloc[0]); cnt = int(g["rtt_count"].iloc[0])
        if cnt > 0:
            procs.append((il, ql, ir, qr, acc, cnt))
print("procedimentos limpos:", len(procs))


def estim(p, delta=0, mode=None, val=0.0):
    il, ql, ir, qr, acc, cnt = p
    if mode == "ramp":
        ph = val * KIDX; c = np.cos(ph); s = np.sin(ph)
        ira = ir * c - qr * s; qra = ir * s + qr * c
    elif mode == "constant":
        c = math.cos(val); s = math.sin(val)
        ira = ir * c - qr * s; qra = ir * s + qr * c
    else:
        ira, qra = ir, qr
    iq = cs_de_combined_iq_calculate(il, ql, ira, qra)
    rtt = cs_de_rtt(acc + int(delta) * cnt, cnt, OFFSET)
    return rtt, cs_de_phase_slope(iq), cs_de_ifft(iq)


orig = [estim(p) for p in procs]


def med_shift(values, kind):
    xs, sr, sp, sf = [], [], [], []
    for v in values:
        rr, pp, ff = [], [], []
        for p, o in zip(procs, orig):
            if kind == "delay":
                r, ps, f = estim(p, delta=v)
            elif kind == "ramp":
                r, ps, f = estim(p, mode="ramp", val=v)
            else:
                r, ps, f = estim(p, mode="constant", val=v)
            if not math.isnan(o[0]) and not math.isnan(r): rr.append(r - o[0])
            if not math.isnan(o[1]) and not math.isnan(ps): pp.append(ps - o[1])
            if not math.isnan(o[2]) and not math.isnan(f): ff.append(f - o[2])
        xs.append(v); sr.append(np.median(rr)); sp.append(np.median(pp)); sf.append(np.median(ff))
    return np.array(xs, float), np.array(sr), np.array(sp), np.array(sf)


def fit(x, y):
    a = np.polyfit(x, y, 1)
    yhat = np.polyval(a, x)
    ssr = np.sum((y - yhat) ** 2); sst = np.sum((y - np.mean(y)) ** 2)
    r2 = 1 - ssr / sst if sst > 0 else float("nan")
    return a[0], r2


print("\n=== Vetor 1: atraso (half-ns) ===")
x, r, p, f = med_shift(DELAY_VALS, "delay")
print("  valor  | RTT desl. | PS | IFFT")
for i, v in enumerate(x):
    print("  %+5.0f  | %+8.2f  | %+6.2f | %+6.2f" % (v, r[i], p[i], f[i]))
for nm, y in [("RTT", r), ("PS", p), ("IFFT", f)]:
    s, r2 = fit(x, y); print("  %-4s slope = %+8.5f m/half-ns   R2 = %.4f" % (nm, s, r2))
print("  teorico RTT = +0.07500 m/half-ns (7,5 cm)")

print("\n=== Vetor 2: rampa de fase (rad/canal) ===")
x, r, p, f = med_shift(RAMP_VALS, "ramp")
print("  valor  | RTT | PS desl. | IFFT desl.")
for i, v in enumerate(x):
    sat = "  <- satura" if abs(v) >= 0.5 else ""
    print("  %+5.2f  | %+5.2f | %+8.2f | %+8.2f%s" % (v, r[i], p[i], f[i], sat))
mask = np.abs(x) <= RAMP_LINEAR
for nm, y in [("RTT", r), ("PS", p), ("IFFT", f)]:
    s, r2 = fit(x[mask], y[mask])
    print("  %-4s slope (|v|<=%.1f) = %+8.3f m/(rad/canal)   R2 = %.4f" % (nm, RAMP_LINEAR, s, r2))
print("  teorico IFFT = %+.3f m/(rad/canal)  [-c/(4*pi*1MHz)]" % (-3e8 / (4 * math.pi * 1e6)))

print("\n=== Controle: rotacao constante (rad) ===")
x, r, p, f = med_shift(CONST_VALS, "constant")
print("  valor  | RTT | PS | IFFT")
for i, v in enumerate(x):
    print("  %+5.2f  | %+5.2f | %+6.2f | %+6.2f" % (v, r[i], p[i], f[i]))
print("  esperado = 0 (rotacao global nao desloca a distancia)")
