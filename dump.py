"""
python3 dump.py sessoes/20260601_baseline 03m
python3 dump.py sessoes/20260601_baseline 03m /dev/ttyACM3
"""

import os
import sys
import time

import serial


DEFAULT_PORT = "/dev/ttyACM1"
BAUD = 115200


def main():
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        sys.exit(1)

    file_path = sys.argv[1]
    label = sys.argv[2]
    port = sys.argv[3] if len(sys.argv) > 3 else DEFAULT_PORT

    if not os.path.isdir(file_path):
        print("erro: pasta nao existe: " + file_path, file=sys.stderr)
        sys.exit(1)

    log_path = os.path.join(file_path, label + ".log")
    csv_path = os.path.join(file_path, label + ".csv")

    if os.path.exists(log_path):
        print("erro: " + log_path + " ja existe (nao sobrescrevo)", file=sys.stderr)
        sys.exit(1)

    try:
        ser = serial.Serial(port, BAUD, timeout=0.5)
    except serial.SerialException as e:
        print("erro abrindo " + port + ": " + str(e), file=sys.stderr)
        sys.exit(1)

    print("[" + hhmmss() + "] " + port + " @ " + str(BAUD), file=sys.stderr)
    print("[" + hhmmss() + "] capturando em " + log_path, file=sys.stderr)
    print("[" + hhmmss() + "] Ctrl+C para encerrar", file=sys.stderr)

    boots = 0
    crashes = 0
    procs = set()
    buffer_text = b""
    start = time.time()
    last_status = start

    log = open(log_path, "wb")
    try:
        while True:
            data = ser.read(4096)
            if data:
                log.write(data)
                log.flush()
                buffer_text += data
                while b"\n" in buffer_text:
                    line, buffer_text = buffer_text.split(b"\n", 1)
                    text = line.decode("utf-8", errors="replace")
                    if "Booting Zephyr" in text:
                        boots += 1
                    if "FATAL" in text or "ASSERT" in text:
                        crashes += 1
                    i = text.find("cs_calc p=")
                    if i >= 0:
                        try:
                            n = int(text[i + 10:].split()[0])
                            procs.add(n)
                        except (ValueError, IndexError):
                            pass

            now = time.time()
            if now - last_status >= 10:
                print(
                    "[" + hhmmss() + "] "
                    + str(len(procs)) + " procedures - "
                    + str(boots) + " boots - "
                    + str(crashes) + " crashes",
                    file=sys.stderr,
                )
                last_status = now

    except KeyboardInterrupt:
        pass
    finally:
        log.close()
        ser.close()

    duration = time.time() - start
    print(
        "[" + hhmmss() + "] captura encerrada - "
        + str(len(procs)) + " procedures em " + fmt_dur(duration),
        file=sys.stderr,
    )

    print("[" + hhmmss() + "] gerando " + csv_path, file=sys.stderr)
    n_lines = parse_log_to_csv(log_path, csv_path)
    print("[" + hhmmss() + "] " + csv_path + ": " + str(n_lines) + " linha",
          file=sys.stderr)


def hhmmss():
    return time.strftime("%H:%M:%S")


def fmt_dur(s):
    m = int(s) // 60
    s = int(s) % 60
    return str(m) + "min" + ("0" + str(s) if s < 10 else str(s)) + "s"


def strip_ansi(s):
    """Remove sequencias ANSI (ESC [ ... letra) usadas pela coloracao do Zephyr."""
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\x1b" and i + 1 < len(s) and s[i + 1] == "[":
            j = i + 2
            while j < len(s) and not s[j].isalpha():
                j += 1
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def parse_log_to_csv(log_path, csv_path):
    procs = {}  # n -> {"iq": {ap: {ch: (il,ql,ir,qr)}}, "calc": {...}}

    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        for raw_line in f:
            line = strip_ansi(raw_line)

            i = line.find("iq p=")
            if i >= 0:
                proc, ap, channels = parse_iq(line[i:].rstrip())
                if proc is not None:
                    procs.setdefault(proc, {}).setdefault("iq", {})[ap] = channels
                continue

            i = line.find("cs_calc p=")
            if i >= 0:
                proc, calc = parse_calc(line[i:].rstrip())
                if proc is not None:
                    procs.setdefault(proc, {})["calc"] = calc
                continue

    n_lines = 0
    with open(csv_path, "w", encoding="utf-8") as f:
        f.write(
            "procedure,ap,channel,i_local,q_local,i_remote,q_remote,"
            "rtt_acc_half_ns,rtt_count,quality,ifft,phase_slope,rtt,best\n"
        )
        for proc in sorted(procs):
            entry = procs[proc]
            if "iq" not in entry or "calc" not in entry:
                continue
            calc = entry["calc"]
            for ap in sorted(entry["iq"]):
                channels = entry["iq"][ap]
                for ch in sorted(channels):
                    il, ql, ir, qr = channels[ch]
                    f.write(
                        str(proc) + "," + str(ap) + "," + str(ch) + ","
                        + str(il) + "," + str(ql) + "," + str(ir) + "," + str(qr) + ","
                        + str(calc["rtt_acc"]) + "," + str(calc["rtt_count"]) + ","
                        + str(calc["quality"]) + ","
                        + ("%.6f" % calc["ifft"]) + ","
                        + ("%.6f" % calc["ps"]) + ","
                        + ("%.6f" % calc["rtt"]) + ","
                        + ("%.6f" % calc["best"]) + "\n"
                    )
                    n_lines += 1
    return n_lines


def parse_iq(line):
    # "iq p=42 ap=0 ch:il:ql:ir:qr 0,1234,-5678,3456,-2345;1,..."
    part = line.split(None, 4)
    if len(part) < 5:
        return None, None, None
    try:
        proc = int(part[1].split("=")[1])
        ap = int(part[2].split("=")[1])
    except (ValueError, IndexError):
        return None, None, None

    channels = {}
    for tupla in part[4].rstrip(";").split(";"):
        vals = tupla.split(",")
        if len(vals) != 5:
            continue
        try:
            ch = int(vals[0])
            il = int(vals[1])
            ql = int(vals[2])
            ir = int(vals[3])
            qr = int(vals[4])
            channels[ch] = (il, ql, ir, qr)
        except ValueError:
            continue
    return proc, ap, channels


def parse_calc(line):
    # "cs_calc p=N rtt_accumulated_half_ns=X rtt_count=Y quality=Z
    #  ifft=F phase_slope=F rtt=F best=F"
    campos = {}
    for tok in line.split():
        if "=" in tok:
            k, _, v = tok.partition("=")
            campos[k] = v
    try:
        proc = int(campos["p"])
        calc = {
            "rtt_acc": int(campos["rtt_accumulated_half_ns"]),
            "rtt_count": int(campos["rtt_count"]),
            "quality": int(campos["quality"]),
            "ifft": float(campos["ifft"]),
            "ps": float(campos.get("phase_slope", campos.get("ps", "nan"))),
            "rtt": float(campos["rtt"]),
            "best": float(campos["best"]),
        }
        return proc, calc
    except (KeyError, ValueError):
        return None, None


if __name__ == "__main__":
    main()
