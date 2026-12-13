# Experimento com falhas — resultados por taxa de falha

Esta pasta reúne as **quatro passadas** do experimento com falhas: o `service-b` devolve erro 503 na
janela 20–40 s de cada repetição (90 s), para as variantes `baseline`, `r4j`, `istio` e
`r4j+istio` (10 repetições, 20 req/s). As passadas diferem só na **taxa de falha** dentro
da janela — o quanto das requisições o B recusa.

## As quatro taxas

| Pasta | Taxa de falha na janela | Como foi gerada |
|---|---|---|
| [`falha-parcial-10/`](falha-parcial-10/RESULTADOS-COM-FALHAS.md) | 10% | `FAILURE_RATE=10 SUBPASTA=com-falhas/falha-parcial-10 ./scripts/com-falhas-rodar.sh <variante>` |
| [`falha-parcial-30/`](falha-parcial-30/RESULTADOS-COM-FALHAS.md) | 30% | `FAILURE_RATE=30 SUBPASTA=com-falhas/falha-parcial-30 ./scripts/com-falhas-rodar.sh <variante>` |
| [`falha-parcial-50/`](falha-parcial-50/RESULTADOS-COM-FALHAS.md) | 50% | `FAILURE_RATE=50 SUBPASTA=com-falhas/falha-parcial-50 ./scripts/com-falhas-rodar.sh <variante>` |
| [`falha-total-100/`](falha-total-100/RESULTADOS-COM-FALHAS.md) | 100% (falha total) | padrão do script (`SUBPASTA=com-falhas/falha-total-100`) |

Cada pasta tem seu `RESULTADOS-COM-FALHAS.md`, os dados por repetição (`rep*.json`,
`rep*-pontos.txt`, `rep*-meta.json`) e os gráficos `.png`. A consolidação das quatro, com as
tabelas lado a lado e a discussão completa, está em
[`COMPARACAO-FALHAS.md`](COMPARACAO-FALHAS.md).

> A passada de **100%** foi gerada antes de o harness passar a gravar os contadores de
> janela, então ela **não tem** a multiplicação *na janela* — nela a multiplicação é medida
> sobre os 90 s inteiros. É por isso que os números dessa pasta não são regenerados junto
> com as demais.

## Como ler: por **regime do circuito**, não só pela taxa

O eixo que organiza os resultados é o **estado do circuito** (circuit breaker do r4j /
outlier detection do Istio), não a taxa de falha em si. Em cada repetição o circuito está
em um de dois regimes:

- **Fechado → amplifica e tolera.** O retry reenvia as falhas; chegam **mais** chamadas ao
  B do que o k6 enviou (multiplicação **> 1**) e o sucesso pode ficar **acima** do baseline.
- **Aberto/ejetado → suprime.** O circuito corta as chamadas (fail-fast); chegam **menos**
  chamadas ao B (multiplicação **< 1**) e o sucesso cai **abaixo** do baseline, trocando
  erro lento por erro rápido.

Ao longo do arco **10% → 30% → 50% → 100%**, as variantes de resiliência transitam de
**fechado** (10%) para **misto/bimodal** (30%) e para **aberto** (50% e 100%). Por isso, nas
taxas intermediárias, a **mediana sozinha engana**: os relatórios e a comparação também
trazem a contagem de repetições **fechado / aberto** e o **máximo por repetição**, que é a
leitura por regime. Os detalhes, com números, estão em
[`COMPARACAO-FALHAS.md`](COMPARACAO-FALHAS.md).
