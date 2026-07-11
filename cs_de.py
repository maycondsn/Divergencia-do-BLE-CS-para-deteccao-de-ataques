import math
import sys

import numpy as np
import pandas as pd

# Constantes do firmware (cs_de.c:27-33 e cs_de.h:13)
SPEED_OF_LIGHT_M_PER_S = 299792458.0
CHANNEL_SPACING_HZ = 1e6
CS_DE_NUM_CHANNELS = 75
NFFT_SIZE = 512
NORMAL_PEAK_TO_NULL = (NFFT_SIZE + CS_DE_NUM_CHANNELS - 1) // CS_DE_NUM_CHANNELS

def cs_de_rtt(rtt_accumulated_half_ns, rtt_count, offset_half_ns=0.0):
    if rtt_count == 0:
            return float("nan")

    # Aplica offset (por step), antes do calculo da distancia
    adjusted_acc = rtt_accumulated_half_ns + offset_half_ns * rtt_count

    rtt_avg_measured_ns = (adjusted_acc * 0.5) / rtt_count
    tof_ns = rtt_avg_measured_ns / 2.0
    rtt_distance_m = tof_ns * (SPEED_OF_LIGHT_M_PER_S / 1e9)
    return rtt_distance_m
    
def cs_de_combined_iq_calculate(i_local, q_local, i_remote, q_remote):
    n_channels = len(i_local)
    combined = np.zeros(n_channels, dtype=complex)
    for n in range(n_channels):
        real_part = i_local[n] * i_remote[n] - q_local[n] * q_remote[n]
        imag_part = i_local[n] * q_remote[n] + i_remote[n] * q_local[n]
        combined[n] = complex(real_part, imag_part)
    return combined

def cs_de_phase_slope(iq_combined):
    sum_i = 0.0
    sum_q = 0.0
    n_channels = len(iq_combined)

    for n in range(1, n_channels):
        # z[n] * conj(z[n-1]) = (a+jb)(c-jd) = (ac+bd) + j(bc-ad)
        a = iq_combined[n].real
        b = iq_combined[n].imag
        c = iq_combined[n - 1].real
        d = iq_combined[n - 1].imag
        sum_i += a * c + b * d
        sum_q += -a * d + b * c

    dist = -(SPEED_OF_LIGHT_M_PER_S * math.atan2(sum_q, sum_i)) / (
        4.0 * math.pi * CHANNEL_SPACING_HZ
    )

    if dist < 0:
        return float("nan")
    return dist

def calculate_ifft_mag(iq_combined, nfft):
    padded = np.zeros(nfft, dtype=complex)
    n = len(iq_combined)
    # Conjuga o input (apenas as N primeiras posicoes; resto fica zero)
    padded[:n] = np.conj(iq_combined)

    fft_result = np.fft.fft(padded)
    magnitudes = np.abs(fft_result) / nfft
    return magnitudes

def calculate_ifft_find_left_null(peak_index, ifft_mag, nfft):
    left_null_index = peak_index
    found_left_null = False

    while not found_left_null:
        if left_null_index == 0:
            next_left_null_index = nfft - 1
        else:
            next_left_null_index = left_null_index - 1

        cond_a = (
            ifft_mag[left_null_index] * 2 > ifft_mag[peak_index]
            or ifft_mag[left_null_index] > 1.10 * ifft_mag[next_left_null_index]
        )
        cond_b = ifft_mag[left_null_index] * 10 > ifft_mag[peak_index]
        cond_c = next_left_null_index != peak_index

        if cond_a and cond_b and cond_c:
            left_null_index = next_left_null_index
        else:
            found_left_null = True

    return left_null_index

def calculate_distance_to_left_null(peak_index, left_null_index, nfft):
    """Porta calculate_distance_to_left_null (cs_de.c:191-196)."""
    if left_null_index > peak_index:
        return nfft + peak_index - left_null_index
    return peak_index - left_null_index

def calculate_left_null_compensation(peak_index, ifft_mag, nfft):
    """Porta calculate_left_null_compensation_of_peak (cs_de.c:198-212)."""
    compensated_peak_index = peak_index
    left_null_index = calculate_ifft_find_left_null(peak_index, ifft_mag, nfft)
    peak_to_null = calculate_distance_to_left_null(peak_index, left_null_index, nfft)

    if peak_to_null > NORMAL_PEAK_TO_NULL:
        if left_null_index > peak_index:
            candidate = left_null_index + NORMAL_PEAK_TO_NULL - nfft
            compensated_peak_index = candidate if candidate > 0 else peak_index
        else:
            compensated_peak_index = left_null_index + NORMAL_PEAK_TO_NULL

    return compensated_peak_index

def find_ifft_peak_index(ifft_mag, nfft):
    # (1) Pico de magnitude maxima
    mag_max_index = int(np.argmax(ifft_mag))
    mag_max = float(ifft_mag[mag_max_index])

    # (2) Caminhada circular procurando pico anterior forte
    nw = nfft - 2
    nw_next = nfft - 1
    shortest_path_idx = mag_max_index
    short_path_found = False
    first_rise_found = False

    while nw != mag_max_index and not short_path_found:
        if ifft_mag[nw_next] < ifft_mag[nw]:
            # nw e um pico local (proximo desce)
            if 2.5 * ifft_mag[nw] > mag_max and first_rise_found:
                shortest_path_idx = nw
                short_path_found = True
        else:
            first_rise_found = True
        nw = nw_next
        nw_next = (nw_next + 1) % nfft

    # (3) Compensacao por left null
    compensated = shortest_path_idx
    if compensated < nfft - 2:
        compensated = calculate_left_null_compensation(
            shortest_path_idx, ifft_mag, nfft
        )
    return compensated

def calculate_ifft_peak_index_to_distance(peak_index, ifft_mag, nfft):
    prompt = ifft_mag[peak_index]

    if peak_index != 0:
        early = ifft_mag[peak_index - 1]
    else:
        early = ifft_mag[nfft - 1]

    if peak_index != (nfft - 1):
        late = ifft_mag[peak_index + 1]
    else:
        late = ifft_mag[0]

    if prompt >= early and prompt >= late:
        denom = 4 * prompt - 2 * (early + late)
        t_hat = (late - early) / denom if denom != 0 else 0.0
    else:
        t_hat = 0.0

    distance = ((peak_index + t_hat) * SPEED_OF_LIGHT_M_PER_S) / (
        2.0 * nfft * CHANNEL_SPACING_HZ
    )

    if peak_index >= (nfft - 2) or distance < 0.0:
        return float("nan")
    return distance

def cs_de_ifft(iq_combined, nfft=NFFT_SIZE):
    ifft_mag = calculate_ifft_mag(iq_combined, nfft)
    peak_idx = find_ifft_peak_index(ifft_mag, nfft)
    return calculate_ifft_peak_index_to_distance(peak_idx, ifft_mag, nfft)

def main():

    if len(sys.argv) < 2:
        print("uso: python3 cs_de.py <arquivo.csv>", file=sys.stderr)
        sys.exit(1)

    csv_path = sys.argv[1]
    df = pd.read_csv(csv_path)

    print(
        "validando " + csv_path + " (" + str(len(df)) + " linhas)", file=sys.stderr
    )

    grouped = df.groupby(["procedure", "ap"])

    max_dev_rtt = 0.0
    max_dev_ps = 0.0
    max_dev_ifft = 0.0
    n_processed = 0
    n_skipped_rtt = 0
    n_skipped_ps = 0
    n_skipped_ifft = 0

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

        iq_combined = cs_de_combined_iq_calculate(i_local, q_local, i_remote, q_remote)

        rtt_acc = group["rtt_acc_half_ns"].iloc[0]
        rtt_count = group["rtt_count"].iloc[0]

        py_rtt = cs_de_rtt(rtt_acc, rtt_count, offset_half_ns=0.0)
        py_ps = cs_de_phase_slope(iq_combined)
        py_ifft = cs_de_ifft(iq_combined)

        fw_rtt = group["rtt"].iloc[0]
        fw_ps = group["phase_slope"].iloc[0]
        fw_ifft = group["ifft"].iloc[0]

        if fw_rtt > 0 and not math.isnan(py_rtt):
            max_dev_rtt = max(max_dev_rtt, abs(py_rtt - fw_rtt))
        else:
            n_skipped_rtt += 1

        if not math.isnan(fw_ps) and not math.isnan(py_ps):
            max_dev_ps = max(max_dev_ps, abs(py_ps - fw_ps))
        else:
            n_skipped_ps += 1

        if not math.isnan(fw_ifft) and not math.isnan(py_ifft):
            max_dev_ifft = max(max_dev_ifft, abs(py_ifft - fw_ifft))
        else:
            n_skipped_ifft += 1

        n_processed += 1

    print("procedures processados: " + str(n_processed), file=sys.stderr)
    print(
        "desvio maximo RTT:         " + ("%.6f" % max_dev_rtt) + " m"
        + " (ignorados: " + str(n_skipped_rtt) + ")",
        file=sys.stderr,
    )
    print(
        "desvio maximo Phase Slope: " + ("%.6f" % max_dev_ps) + " m"
        + " (ignorados: " + str(n_skipped_ps) + ")",
        file=sys.stderr,
    )
    print(
        "desvio maximo IFFT:        " + ("%.6f" % max_dev_ifft) + " m"
        + " (ignorados: " + str(n_skipped_ifft) + ")",
        file=sys.stderr,
    )

if __name__ == "__main__":
    main()