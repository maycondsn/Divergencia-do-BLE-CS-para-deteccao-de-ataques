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


def signed_diff(a, b):
    """Diferenca a - b, ou NaN se qualquer um dos dois for NaN."""
    if math.isnan(a) or math.isnan(b):
        return float("nan")
    return a - b


def injetar(csv_in, csv_out, rtt_delta, pbr_mode, pbr_value, offset=0.0,
            overwrite=False):
    
    if pbr_mode not in ("constant", "ramp"):
        raise ValueError("pbr_mode deve ser 'constant' ou 'ramp', recebido: "
                         + str(pbr_mode))
    if not os.path.isfile(csv_in):
        raise FileNotFoundError("arquivo de entrada nao existe: " + csv_in)
    if os.path.exists(csv_out) and not overwrite:
        raise FileExistsError(csv_out + " ja existe (nao sobrescrevo)")

    out_dir = os.path.dirname(csv_out)
    if out_dir and not os.path.isdir(out_dir):
        os.makedirs(out_dir)

    df = pd.read_csv(csv_in)
    grouped = df.groupby(["procedure", "ap"])
    resultados = []

    for (proc, ap), group in grouped:
        # Reconstroi vetor de 75 canais com zero nos ausentes, espelhando
        # o comportamento do firmware (que itera todos os slots do array).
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

        # Vetor de fase phi por canal, conforme modo
        if pbr_mode == "constant":
            phi = np.full(CS_DE_NUM_CHANNELS, pbr_value)
        else:  # ramp
            phi = pbr_value * np.arange(CS_DE_NUM_CHANNELS, dtype=float)

        cos_phi = np.cos(phi)
        sin_phi = np.sin(phi)

        # Rotaciona IQ remoto (lado do Reflector) pelo angulo phi por canal
        i_remote_atk = i_remote * cos_phi - q_remote * sin_phi
        q_remote_atk = i_remote * sin_phi + q_remote * cos_phi

        # RTT atacado: aplica delta a cada step (somatorio cresce por delta*count)
        rtt_acc = int(group["rtt_acc_half_ns"].iloc[0])
        rtt_count = int(group["rtt_count"].iloc[0])
        rtt_acc_atk = rtt_acc + rtt_delta * rtt_count

        # Estimativas originais (sem ataque, com offset de calibracao)
        iq_orig = cs_de_combined_iq_calculate(i_local, q_local, i_remote, q_remote)
        rtt_orig = cs_de_rtt(rtt_acc, rtt_count, offset_half_ns=offset)
        ps_orig = cs_de_phase_slope(iq_orig)
        ifft_orig = cs_de_ifft(iq_orig)

        # Estimativas atacadas (com perturbacao, mesmo offset)
        iq_atk = cs_de_combined_iq_calculate(i_local, q_local, i_remote_atk, q_remote_atk)
        rtt_atk = cs_de_rtt(rtt_acc_atk, rtt_count, offset_half_ns=offset)
        ps_atk = cs_de_phase_slope(iq_atk)
        ifft_atk = cs_de_ifft(iq_atk)

        # Divergencias entre estimadores (base do detector).
        # RTT x IFFT e o detector principal: modalidades fisicas independentes
        # (tempo de voo x pico de caminho direto). RTT x PS e PS x IFFT sao
        # complementares (PS x IFFT e cego a uma rampa de fase limpa).
        rtt_minus_ifft_orig = signed_diff(rtt_orig, ifft_orig)
        rtt_minus_ifft_atk = signed_diff(rtt_atk, ifft_atk)
        rtt_minus_ps_orig = signed_diff(rtt_orig, ps_orig)
        rtt_minus_ps_atk = signed_diff(rtt_atk, ps_atk)
        ps_minus_ifft_orig = signed_diff(ps_orig, ifft_orig)
        ps_minus_ifft_atk = signed_diff(ps_atk, ifft_atk)

        resultados.append(
            {
                "procedure": int(proc),
                "ap": int(ap),
                "rtt_count": rtt_count,
                "rtt_delta": rtt_delta,
                "pbr_mode": pbr_mode,
                "pbr_value": pbr_value,
                "rtt_orig": rtt_orig,
                "rtt_atk": rtt_atk,
                "ps_orig": ps_orig,
                "ps_atk": ps_atk,
                "ifft_orig": ifft_orig,
                "ifft_atk": ifft_atk,
                "rtt_minus_ifft_orig": rtt_minus_ifft_orig,
                "rtt_minus_ifft_atk": rtt_minus_ifft_atk,
                "rtt_minus_ps_orig": rtt_minus_ps_orig,
                "rtt_minus_ps_atk": rtt_minus_ps_atk,
                "ps_minus_ifft_orig": ps_minus_ifft_orig,
                "ps_minus_ifft_atk": ps_minus_ifft_atk,
            }
        )

    df_out = pd.DataFrame(resultados)
    df_out.to_csv(csv_out, index=False)
    return len(df_out)


def main():
    if len(sys.argv) < 6:
        print("uso: relay_attack.py <csv_in> <csv_out> <rtt_delta> "
              "<pbr_mode> <pbr_value> [offset]", file=sys.stderr)
        sys.exit(1)

    csv_in = sys.argv[1]
    csv_out = sys.argv[2]
    rtt_delta = int(sys.argv[3])
    pbr_mode = sys.argv[4]
    pbr_value = float(sys.argv[5])
    offset = float(sys.argv[6]) if len(sys.argv) > 6 else 0.0

    try:
        n = injetar(csv_in, csv_out, rtt_delta, pbr_mode, pbr_value, offset)
    except (ValueError, FileNotFoundError, FileExistsError) as e:
        print("erro: " + str(e), file=sys.stderr)
        sys.exit(1)

    print("escrito " + csv_out + " (" + str(n) + " linhas)", file=sys.stderr)
    print("parametros: rtt_delta=" + str(rtt_delta) + " half-ns"
          + ", pbr_mode=" + pbr_mode
          + ", pbr_value=" + str(pbr_value)
          + ", offset=" + str(offset) + " half-ns", file=sys.stderr)


if __name__ == "__main__":
    main()
