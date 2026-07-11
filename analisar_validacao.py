

import math
import os
import sys

import numpy as np
import pandas as pd

from cs_de import (
    CS_DE_NUM_CHANNELS,
    cs_de_combined_iq_calculate,
    cs_de_ifft,
    cs_de_phase_slope,
    cs_de_rtt,
)


def calcular_estimativas_python(group):
    """Aplica cs_de.py sobre as linhas de um procedimento (grupo do groupby)."""
    i_local = np.zeros(CS_DE_NUM_CHANNELS)
    q_local = np.zeros(CS_DE_NUM_CHANNELS)
    i_remote = np.zeros(CS_DE_NUM_CHANNELS)
    q_remote = np.zeros(CS_DE_NUM_CHANNELS)

    for _, row in group.iterrows():
        ch = int(row["channel"])
        if 0 <= ch < CS_DE_NUM_CHANNELS:
            i_local[ch] = row["i_local"]
            q_local[ch] = row["q_local"]
            i_remote[ch] = row["i_remote"]
            q_remote[ch] = row["q_remote"]

    iq = cs_de_combined_iq_calculate(i_local, q_local, i_remote, q_remote)
    rtt_acc = int(group["rtt_acc_half_ns"].iloc[0])
    rtt_count = int(group["rtt_count"].iloc[0])

    py_rtt = cs_de_rtt(rtt_acc, rtt_count, offset_half_ns=0.0)
    py_ps = cs_de_phase_slope(iq)
    py_ifft = cs_de_ifft(iq)
    return py_rtt, py_ps, py_ifft


def validar_csv(csv_path):
    """Compara estimativas Python vs firmware em um CSV. Devolve dicionario."""
    df = pd.read_csv(csv_path)
    # ignora arquivos que nao sao capturas de CS (ex.: test.csv)
    obrigatorias = {"procedure", "ap", "rtt", "phase_slope", "ifft"}
    if not obrigatorias.issubset(df.columns):
        return None
    grouped = df.groupby(["procedure", "ap"])

    diffs_rtt = []
    diffs_ps = []
    diffs_ifft = []

    for (proc, ap), group in grouped:
        py_rtt, py_ps, py_ifft = calcular_estimativas_python(group)
        fw_rtt = group["rtt"].iloc[0]
        fw_ps = group["phase_slope"].iloc[0]
        fw_ifft = group["ifft"].iloc[0]

        # RTT do firmware tem clamp em 0 (cf. cs_de.c:108).
        # So entram na comparacao casos em que o firmware reportou valor positivo.
        if fw_rtt > 0 and not math.isnan(py_rtt):
            diffs_rtt.append(py_rtt - fw_rtt)
        if not math.isnan(fw_ps) and not math.isnan(py_ps):
            diffs_ps.append(py_ps - fw_ps)
        if not math.isnan(fw_ifft) and not math.isnan(py_ifft):
            diffs_ifft.append(py_ifft - fw_ifft)

    return {
        "n_procs": len(grouped),
        "rtt": np.array(diffs_rtt),
        "ps": np.array(diffs_ps),
        "ifft": np.array(diffs_ifft),
    }


def estatisticas(arr):
    if len(arr) == 0:
        return None
    abs_arr = np.abs(arr)
    return {
        "n": len(arr),
        "mediana_abs_mm": float(np.median(abs_arr) * 1000.0),
        "std_mm": float(np.std(arr) * 1000.0),
        "p95_abs_mm": float(np.percentile(abs_arr, 95) * 1000.0),
        "p99_abs_mm": float(np.percentile(abs_arr, 99) * 1000.0),
        "pct_lt_1mm": float((abs_arr < 0.001).mean() * 100.0),
    }


def main():
    if len(sys.argv) < 2:
        print(__doc__, file=sys.stderr)
        sys.exit(1)

    pasta_sessao = sys.argv[1]
    pasta_saida = sys.argv[2] if len(sys.argv) > 2 else "analise/validacao"

    if not os.path.isdir(pasta_sessao):
        print("erro: pasta nao existe: " + pasta_sessao, file=sys.stderr)
        sys.exit(1)

    if not os.path.isdir(pasta_saida):
        os.makedirs(pasta_saida)

    arquivos = sorted([f for f in os.listdir(pasta_sessao) if f.endswith(".csv")])
    if not arquivos:
        print("erro: nenhum .csv em " + pasta_sessao, file=sys.stderr)
        sys.exit(1)

    print("validando " + str(len(arquivos)) + " capturas em " + pasta_sessao,
          file=sys.stderr)

    linhas_tabela = []
    todos_diffs = {"rtt": [], "ps": [], "ifft": []}

    for nome in arquivos:
        csv_path = os.path.join(pasta_sessao, nome)
        print("  " + nome + " ...", file=sys.stderr)
        resultado = validar_csv(csv_path)
        if resultado is None:
            print("    (ignorado: nao e captura de CS)", file=sys.stderr)
            continue

        for chave in ("rtt", "ps", "ifft"):
            todos_diffs[chave].extend(resultado[chave].tolist())

        linha = {"captura": nome.replace(".csv", ""),
                 "n_procs": resultado["n_procs"]}
        for est in ("rtt", "ps", "ifft"):
            stats = estatisticas(resultado[est])
            if stats is None:
                linha[est + "_n"] = 0
                linha[est + "_med_mm"] = float("nan")
                linha[est + "_p95_mm"] = float("nan")
                linha[est + "_pct_1mm"] = float("nan")
            else:
                linha[est + "_n"] = stats["n"]
                linha[est + "_med_mm"] = stats["mediana_abs_mm"]
                linha[est + "_p95_mm"] = stats["p95_abs_mm"]
                linha[est + "_pct_1mm"] = stats["pct_lt_1mm"]
        linhas_tabela.append(linha)

    df_tab = pd.DataFrame(linhas_tabela)
    tabela_path = os.path.join(pasta_saida, "tabela_validacao.csv")
    df_tab.to_csv(tabela_path, index=False)
    print("tabela escrita em " + tabela_path, file=sys.stderr)

    # Resumo agregado (todas as capturas juntas)
    print(file=sys.stderr)
    print("=== RESUMO AGREGADO (todas as capturas) ===", file=sys.stderr)
    for est in ("rtt", "ps", "ifft"):
        arr = np.array(todos_diffs[est])
        stats = estatisticas(arr)
        if stats is None:
            print("  " + est + ": sem amostras", file=sys.stderr)
            continue
        print("  " + est.upper() + " (N=" + str(stats["n"]) + "):", file=sys.stderr)
        print("    mediana |desvio|: " + ("%.4f mm" % stats["mediana_abs_mm"]),
              file=sys.stderr)
        print("    percentil 95:     " + ("%.4f mm" % stats["p95_abs_mm"]),
              file=sys.stderr)
        print("    percentil 99:     " + ("%.4f mm" % stats["p99_abs_mm"]),
              file=sys.stderr)
        print("    % <1mm:           " + ("%.2f%%" % stats["pct_lt_1mm"]),
              file=sys.stderr)

    # Tabela formatada legivel
    print(file=sys.stderr)
    print("=== TABELA POR CAPTURA ===", file=sys.stderr)
    print("{:>12} {:>7} {:>14} {:>14} {:>14}".format(
        "captura", "procs", "RTT med(mm)/<1mm", "PS med(mm)/<1mm", "IFFT med(mm)/<1mm"),
        file=sys.stderr)
    for linha in linhas_tabela:
        rtt_str = "{:>5.2f} / {:>5.1f}%".format(linha["rtt_med_mm"], linha["rtt_pct_1mm"]) \
            if not math.isnan(linha["rtt_med_mm"]) else "      n/a"
        ps_str = "{:>5.2f} / {:>5.1f}%".format(linha["ps_med_mm"], linha["ps_pct_1mm"]) \
            if not math.isnan(linha["ps_med_mm"]) else "      n/a"
        ifft_str = "{:>5.2f} / {:>5.1f}%".format(linha["ifft_med_mm"], linha["ifft_pct_1mm"]) \
            if not math.isnan(linha["ifft_med_mm"]) else "      n/a"
        print("{:>12} {:>7} {:>14} {:>14} {:>14}".format(
            linha["captura"], linha["n_procs"], rtt_str, ps_str, ifft_str),
            file=sys.stderr)


if __name__ == "__main__":
    main()
