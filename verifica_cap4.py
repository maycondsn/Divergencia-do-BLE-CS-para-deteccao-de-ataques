import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import pandas as pd
from cs_de import (CS_DE_NUM_CHANNELS as N, cs_de_combined_iq_calculate,
                   cs_de_ifft, cs_de_phase_slope, cs_de_rtt,
                   SPEED_OF_LIGHT_M_PER_S as C)

SES = "sessoes/20260623_dataset"
OFFSET = 87.0
K = 0.5 / 2.0 * (C / 1e9)
KIDX = np.arange(N)
DIST = {1: "01m", 2: "02m", 3: "03m", 4: "04m", 5: "05m",
        6: "06m", 7: "07m", 8: "08m", 9: "09m", 10: "10m"}
CLEAN = [1, 2, 6, 7, 10]
MULTI = [4, 5, 9]

nfail = [0]
def cmp(nome, got, doc, tol):
    ok = (got is not None) and (doc is not None) and abs(got - doc) <= tol
    if not ok: nfail[0] += 1
    g = "%.3f" % got if got is not None else "  -  "
    d = "%.3f" % doc if doc is not None else "  -  "
    print("   %-34s script=%-8s doc=%-8s %s" % (nome, g, d, "OK" if ok else "<-- DIFERE"))


def load(fn):
    df = pd.read_csv(os.path.join(SES, fn + ".csv"))
    procs = []
    for (proc, ap), g in df.groupby(["procedure", "ap"]):
        ch = g["channel"].to_numpy().astype(int); m = (ch >= 0) & (ch < N)
        il = np.zeros(N); ql = np.zeros(N); ir = np.zeros(N); qr = np.zeros(N)
        il[ch[m]] = g["i_local"].to_numpy(float)[m]; ql[ch[m]] = g["q_local"].to_numpy(float)[m]
        ir[ch[m]] = g["i_remote"].to_numpy(float)[m]; qr[ch[m]] = g["q_remote"].to_numpy(float)[m]
        acc = int(g["rtt_acc_half_ns"].iloc[0]); cnt = int(g["rtt_count"].iloc[0])
        fw = (float(g["rtt"].iloc[0]), float(g["phase_slope"].iloc[0]), float(g["ifft"].iloc[0]))
        procs.append((il, ql, ir, qr, acc, cnt, fw))
    return procs


# ================= TABELA 8 - validacao py x firmware =================
print("\n=== TABELA 8: validacao Python x firmware (desvio |py-fw|) ===")
diffs = {"RTT": [], "PS": [], "IFFT": []}
ntot = 0
for d, fn in DIST.items():
    for il, ql, ir, qr, acc, cnt, fw in load(fn):
        ntot += 1
        iq = cs_de_combined_iq_calculate(il, ql, ir, qr)
        prtt = cs_de_rtt(acc, cnt, 0.0); pps = cs_de_phase_slope(iq); pf = cs_de_ifft(iq)
        if fw[0] > 0 and not math.isnan(prtt): diffs["RTT"].append(prtt - fw[0])
        if not math.isnan(fw[1]) and not math.isnan(pps): diffs["PS"].append(pps - fw[1])
        if not math.isnan(fw[2]) and not math.isnan(pf): diffs["IFFT"].append(pf - fw[2])
print("   procedimentos totais: script=%d  doc=4781" % ntot)
DOC8 = {"RTT": (0.24, 99.96, 0.47, 0.5), "PS": (0.26, 96.17, 0.49, 293.4),
        "IFFT": (0.26, 96.96, 0.49, 292.7)}
for est in ("RTT", "PS", "IFFT"):
    a = np.abs(np.array(diffs[est]))
    med = np.median(a) * 1000; pct = (a < 0.001).mean() * 100
    p95 = np.percentile(a, 95) * 1000; p99 = np.percentile(a, 99) * 1000
    dm, dp, d95, d99 = DOC8[est]
    print("  [%s]" % est)
    cmp("mediana (mm)", med, dm, 0.03)
    cmp("%% < 1mm", pct, dp, 0.5)
    cmp("p95 (mm)", p95, d95, 5.0)
    cmp("p99 (mm)", p99, d99, 5.0)


# ================= TABELA 11 / 14 - div_MAD por distancia =================
print("\n=== TABELA 11 e 14: dispersao (MAD) da divergencia por distancia ===")
DOC_MAD = {1: 0.48, 2: 0.63, 4: 1.79, 5: 1.86, 6: 1.28, 7: 1.24, 9: 2.96, 10: 1.26, 8: 3.90}
mad_calc = {}
for d in [1, 2, 4, 5, 6, 7, 9, 10, 8]:
    procs = load(DIST[d])
    div = []
    for il, ql, ir, qr, acc, cnt, fw in procs:
        r = cs_de_rtt(acc, cnt, OFFSET)
        if not (r > 0): continue
        f = cs_de_ifft(cs_de_combined_iq_calculate(il, ql, ir, qr))
        if not math.isnan(f): div.append(r - f)
    div = np.array(div); mad = np.median(np.abs(div - np.median(div)))
    mad_calc[d] = mad
    cmp("MAD %d m" % d, mad, DOC_MAD[d], 0.03)
print("   (lembrete: Tabela 14 do doc troca 6/7/10 -> deve ser 6=1,28 7=1,24 10=1,26)")


# ================= TABELA 12 - resposta a injecao =================
print("\n=== TABELA 12: resposta a injecao (coef. angular e R2) ===")
allc = []
for d in CLEAN:
    allc += load(DIST[d])
def med_shift(kind, vals):
    xs, ys = [], []
    orig = []
    for il, ql, ir, qr, acc, cnt, fw in allc:
        orig.append((cs_de_rtt(acc, cnt, OFFSET), cs_de_ifft(cs_de_combined_iq_calculate(il, ql, ir, qr)),
                     cs_de_phase_slope(cs_de_combined_iq_calculate(il, ql, ir, qr))))
    for v in vals:
        sr, sf, sp = [], [], []
        for (il, ql, ir, qr, acc, cnt, fw), o in zip(allc, orig):
            if kind == "delay":
                r = cs_de_rtt(acc + int(v) * cnt, cnt, OFFSET); f = o[1]; p = o[2]
            else:
                ph = v * KIDX; c = np.cos(ph); s = np.sin(ph)
                ira = ir * c - qr * s; qra = ir * s + qr * c
                iq = cs_de_combined_iq_calculate(il, ql, ira, qra)
                r = o[0]; f = cs_de_ifft(iq); p = cs_de_phase_slope(iq)
            if not math.isnan(o[0]) and not math.isnan(r): sr.append(r - o[0])
            if not math.isnan(o[1]) and not math.isnan(f): sf.append(f - o[1])
            if not math.isnan(o[2]) and not math.isnan(p): sp.append(p - o[2])
        xs.append(v); ys.append((np.median(sr), np.median(sf), np.median(sp)))
    return np.array(xs), np.array(ys)
def fit(x, y):
    a, b = np.polyfit(x, y, 1)
    pr = a * x + b; r2 = 1 - np.sum((y - pr) ** 2) / np.sum((y - np.mean(y)) ** 2)
    return a, r2
xd, yd = med_shift("delay", [0, 25, 50, 75, 100, 150, 200])
a_rtt, r2_rtt = fit(xd, yd[:, 0])
cmp("RTT slope (m/half-ns)", a_rtt, 0.0750, 0.001)
cmp("RTT R2", r2_rtt, 1.00, 0.01)
xr, yr = med_shift("ramp", [0, 0.02, 0.04, 0.06, 0.08, 0.10])
a_ifft, r2_ifft = fit(xr, yr[:, 1]); a_ps, r2_ps = fit(xr, yr[:, 2])
cmp("IFFT slope (m/rad-canal)", a_ifft, -23.85, 0.2)
cmp("PS slope (m/rad-canal)", a_ps, -23.86, 0.2)
cmp("teorico -c/(4pi*1MHz)", -C / (4 * math.pi * 1e6), -23.87, 0.05)


# ================= TABELA 13 - deteccao x W =================
print("\n=== TABELA 13: deteccao (%) por distancia x W ===")
FP = 0.05
def win_med(a, w):
    n = len(a) // w
    return np.array([np.median(a[i * w:(i + 1) * w]) for i in range(n)])
def det_dist(d, phi, W):
    procs = load(DIST[d]); base, atk = [], []
    for il, ql, ir, qr, acc, cnt, fw in procs:
        r = cs_de_rtt(acc, cnt, OFFSET)
        if not (r > 0): continue
        f0 = cs_de_ifft(cs_de_combined_iq_calculate(il, ql, ir, qr))
        ph = phi * KIDX; c = np.cos(ph); s = np.sin(ph)
        ira = ir * c - qr * s; qra = ir * s + qr * c
        fa = cs_de_ifft(cs_de_combined_iq_calculate(il, ql, ira, qra))
        if not math.isnan(f0): base.append(r - f0)
        if not math.isnan(fa): atk.append(r - fa)
    base = np.array(base); atk = np.array(atk)
    out = []
    for W in [1, 5, 10, 20, 40]:
        wb = win_med(base, W); wa = win_med(atk, W)
        if len(wb) < 1 or len(wa) < 1: out.append(float("nan")); continue
        thr = np.percentile(wb, 100 * (1 - FP)); out.append(100 * np.mean(wa > thr))
    return out
DOC13 = {1: [50, 100, 100, 100, 100], 2: [69, 96, 100, 100, 100], 6: [13, 15, 54, 100, 100],
         7: [15, 19, 14, 21, 92], 10: [15, 13, 35, 92, 100], 4: [6, 4, 3, 0, 0],
         5: [8, 8, 14, 14, 12], 9: [4, 15, 14, 12, 75]}
PHI = {1: 0.042, 2: 0.084, 6: 0.084, 7: 0.084, 10: 0.084, 4: 0.084, 5: 0.084, 9: 0.084}
for d in [1, 2, 6, 7, 10, 4, 5, 9]:
    got = det_dist(d, PHI[d], None)
    for i, W in enumerate([1, 5, 10, 20, 40]):
        cmp("det %d m W=%d" % (d, W), got[i], DOC13[d][i], 6.0)


# ================= FIG 24 - ROC AUC =================
print("\n=== FIGURA 24: AUC da ROC por W (regime limpo, -2m) ===")
def pooled(w):
    B, A = [], []
    for d in [2, 6, 7, 10]:
        procs = load(DIST[d]); base, atk = [], []
        for il, ql, ir, qr, acc, cnt, fw in procs:
            r = cs_de_rtt(acc, cnt, OFFSET)
            if not (r > 0): continue
            f0 = cs_de_ifft(cs_de_combined_iq_calculate(il, ql, ir, qr))
            ph = 0.084 * KIDX; c = np.cos(ph); s = np.sin(ph)
            ira = ir * c - qr * s; qra = ir * s + qr * c
            fa = cs_de_ifft(cs_de_combined_iq_calculate(il, ql, ira, qra))
            if not math.isnan(f0): base.append(r - f0)
            if not math.isnan(fa): atk.append(r - fa)
        base = np.array(base); atk = np.array(atk); m0 = np.median(base)
        B.append(win_med(base - m0, w)); A.append(win_med(atk - m0, w))
    return np.concatenate(B), np.concatenate(A)
def auc(b, a):
    ts = np.linspace(min(b.min(), a.min()) - .1, max(b.max(), a.max()) + .1, 400)
    f = np.array([np.mean(b > t) for t in ts]); tp = np.array([np.mean(a > t) for t in ts])
    o = np.argsort(f); fs = f[o]; ps = tp[o]
    return float(np.sum((fs[1:] - fs[:-1]) * (ps[1:] + ps[:-1]) / 2))
DOC_AUC = {1: 0.77, 5: 0.85, 10: 0.92, 20: 0.96, 40: 0.986}
for w in [1, 5, 10, 20, 40]:
    b, a = pooled(w); cmp("AUC W=%d" % w, auc(b, a), DOC_AUC[w], 0.01)


# ================= FIG 23 - separacao dos montes =================
print("\n=== FIGURA 23: separacao dos montes (desvios) ===")
for w, doc in [(1, 1.2), (40, 4.9)]:
    b, a = pooled(w)
    sep = (np.median(a) - np.median(b)) / (1.4826 * np.median(np.abs(b - np.median(b))))
    cmp("separacao W=%d" % w, sep, doc, 0.3)

print("\n================ RESULTADO: %d divergencias ================" % nfail[0])
