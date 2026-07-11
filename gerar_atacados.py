import os
from relay_attack import injetar

SES = "sessoes/20260623_dataset"
OUT = "sessoes/atacado"
OFFSET = 87.0

# rotulo -> (arquivo de captura, rtt_delta, pbr_mode, pbr_value)
ATAQUES = {
    "01m": ("01m",      0, "ramp", 0.042),
    "02m": ("02m",      0, "ramp", 0.084),
    "03m": ("03m",      0, "ramp", 0.084),
    "04m": ("04m",      0, "ramp", 0.084),
    "05m": ("05m",      0, "ramp", 0.084),
    "06m": ("06m",      0, "ramp", 0.084),
    "07m": ("07m",      0, "ramp", 0.084),
    "08m": ("08m",      0, "ramp", 0.084),
    "09m": ("09m",      0, "ramp", 0.084),
    "10m": ("10m",      0, "ramp", 0.084),
}

if not os.path.isdir(OUT):
    os.makedirs(OUT)

print("gerando arquivos atacados em %s (offset=%d)\n" % (OUT, OFFSET))
for rotulo, (fn, delta, modo, valor) in ATAQUES.items():
    csv_in = os.path.join(SES, fn + ".csv")
    csv_out = os.path.join(OUT, rotulo + ".csv")
    n = injetar(csv_in, csv_out, delta, modo, valor, OFFSET, overwrite=True)
    print("  %s  <- %-9s  rampa=%.3f (%+.0f m)  -> %d procedimentos"
          % (rotulo, fn, valor, -valor * 23.86, n))
print("\nok. os scripts do detector consomem sessoes/atacado/*.csv")
