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

## Estrutura do projeto
```
~/analise/
├── ras_initiator/                  # Firmware do initiator 
├── ras_reflector/                  # Firmware do reflector (sem alterações)
├── sessoes/                        # Datasets
│   ├── dataset                     # Coleta
│   └── atacado                     # Gerado após a injeção
├── abstencao.py                    # Decisão do detector (decide/abstém) por distância
├── analisar_validacao.py           # Validação da reimplementação Python contra o firmware
├── calibracao.py                   # Offset de calibração e RTT calibrado por distância
├── cs_de.py                        # Estimadores RTT, Phase Slope e IFFT
├── dump.py                         # Captura dos buffers via porta serial
├── gerar_atacados.py               # Aplica o ataque sobre o dataset
├── hist_progressao.py              # Histograma dos conjuntos normal e atacado por janela
├── regime_tabela.py                # Dispersão da divergência e separação em regimes
├── relay_attack.py                 # Injeção dos vetores de ataque (atraso e rampa de fase)
├── resposta_injecao.py             # Resposta linear dos estimadores à injeção
└── sweep_janela.py                 # Taxa de detecção por tamanho de janela
```

## Observações

- Rode `gerar_atacados.py` antes dos scripts do detector, que leem `sessoes/atacado/`.
