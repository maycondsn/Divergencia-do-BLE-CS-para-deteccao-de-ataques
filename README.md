# Channel-Sounding-Detector

Detecção de ataques de retransmissão (relay) contra o Bluetooth Channel
Sounding a partir da divergência entre os estimadores de distância RTT e IFFT,
sobre a implementação de referência da Nordic (nRF54L15). As perturbações do
ataque são aplicadas de forma offline sobre os buffers coletados, e um detector
agrega a divergência por janelas para sinalizar o ataque sem conhecer a
distância real.

## Requisitos

- Python 3.10+
- numpy, pandas, matplotlib

```bash
pip install numpy pandas matplotlib
```

## Como reproduzir

Rode a partir desta pasta (os caminhos são relativos a ela).

```bash
# 1. injeta o ataque sobre o dataset -> sessoes/atacado/
python3 gerar_atacados.py

# 2. resultados do detector (leem sessoes/atacado/)
python3 sweep_janela.py        # deteccao por tamanho de janela
python3 regime_tabela.py       # dispersao (MAD) e regimes
python3 abstencao.py           # decisao por distancia (abstencao)

# calibracao, validacao e resposta a injecao
python3 calibracao.py
python3 analisar_validacao.py sessoes/20260623_dataset
python3 resposta_injecao.py

# figura da separacao dos conjuntos por janela
python3 hist_progressao.py

# verificacao de todos os numeros
python3 verifica_cap4.py       # imprime "0 divergencias"
```

## Arquivos

| Arquivo | Papel |
|---------|-------|
| `cs_de.py` | estimadores RTT, Phase Slope e IFFT |
| `relay_attack.py` | injeção dos vetores de ataque (atraso e rampa de fase) |
| `gerar_atacados.py` | aplica o ataque sobre o dataset |
| `calibracao.py` | offset de calibração e RTT calibrado por distância |
| `analisar_validacao.py` | validação da reimplementação Python contra o firmware |
| `resposta_injecao.py` | resposta linear dos estimadores à injeção |
| `sweep_janela.py` | taxa de detecção por tamanho de janela |
| `regime_tabela.py` | dispersão da divergência e separação em regimes |
| `abstencao.py` | decisão do detector (decide/abstém) por distância |
| `hist_progressao.py` | histograma dos conjuntos normal e atacado por janela |
| `verifica_cap4.py` | recalcula os resultados e confere |
| `dump.py` | captura dos buffers via porta serial |
| `ras_initiator/`, `ras_reflector/` | firmware (fonte) usado na coleta |

## Observações

- Rode `gerar_atacados.py` antes dos scripts do detector, que leem `sessoes/atacado/`.
- `sessoes/atacado/` e `analise/` são gerados e não são versionados.
