# Resultados do experimento com falhas - Istio × Resilience4j

Gerado por `com_falhas_analisar.py` em 2026-12-29 21:41.

> **Cenário com falhas.** O próprio `service-b` responde HTTP 503 em 100% das requisições durante uma janela de falha (segundos 20–40 de cada repetição de 90 s); fora da janela ele responde 200 normalmente. A falha é igual nas quatro variantes e **não** usa o fault injection do Istio (ela vem da aplicação). Mede-se a resiliência **em ação**: confiabilidade (tolerância a falhas e recuperabilidade) e a multiplicação de tentativas.

## Condições da execução

| Variante | Repetições | Duração (s) | Taxa (req/s) | Sucesso antes da falha (mediana) | Iterações descartadas (soma) |
|---|---|---|---|---|---|
| baseline | 10 | 90 | 20 | 99,42% | 63 |
| r4j | 10 | 90 | 20 | 99,77% | 0 |
| istio | 10 | 90 | 20 | 99,88% | 0 |
| r4j+istio | 10 | 90 | 20 | 100,00% | 0 |

Perfil de falha: rate = 100%, status = 503, delay = 0 ms. O script deixa esse perfil parametrizado para uma passada parcial futura.

### Avisos

- baseline: o k6 descartou iterações; a taxa pedida pode não ter sido mantida.

## Medianas por variante (dispersão = p25–p75)

A unidade de análise é a repetição (10 por variante). Análise descritiva; sem teste inferencial.

| Medida | baseline | r4j | istio | r4j+istio |
|---|---|---|---|---|
| Taxa de sucesso durante a falha (%) | 0,5 (0,5–2,5) | 0,0 (0,0–0,0) | 0,0 (0,0–0,0) | 0,0 (0,0–0,0) |
| Tempo de recuperação (s) | 0,0 (0,0–0,0) | 10,0 (10,0–10,0) | 14,0 (13,0–17,0) | 40,0 (40,0–40,0) |
| Multiplicação de tentativas - total 90 s (×) | 1,00 (1,00–1,00) | 0,67 (0,67–0,67) | 0,62 (0,59–0,64) | 0,33 (0,33–0,33) |
| **Multiplicação de tentativas - NA JANELA (×)** | - | - | - | - |
| Chegadas em B por repetição | 1801 (1796–1801) | 1204 (1204–1204) | 1125 (1060–1148) | 601 (600–602) |
| Enviadas pelo k6 por repetição | 1801 (1796–1801) | 1801 (1801–1801) | 1801 (1801–1801) | 1801 (1800–1801) |

> **Multiplicação NA JANELA** (chegadas em B durante a janela ÷ requisições do k6 na janela) é o indicador de *retry storm* (RQ5): **> 1** = o circuito ficou FECHADO e o retry amplificou as chamadas que chegaram ao B; **< 1** = o circuit breaker / outlier detection ABRIU e suprimiu chamadas. A multiplicação sobre os 90 s inteiros dilui esse efeito com os trechos saudáveis; por isso a leitura da janela é a que vale para a RQ5. Fica **-** na passada total (os campos `entradas_fault_on`/`off` não existiam).

## Leitura

- **Taxa de sucesso durante a falha:** com falha total do B, o retry não tem a quem recorrer (só existe uma réplica), então o sucesso cai perto de zero em todas as variantes. A diferença entre as abordagens aparece na **recuperação**, não aqui.
- **Tempo de recuperação:** mede quanto tempo após o B sarar a taxa de sucesso volta a ≥ 99% e assim fica por ≥ 3 s. O `baseline` tende a voltar na hora; as abordagens com circuit breaker (r4j, istio, r4j+istio) podem demorar enquanto o circuito/ejeção continua aberto (~30 s).
- **Multiplicação de tentativas:** chegadas em B ÷ enviadas pelo k6. Espera-se a maior multiplicação no `r4j+istio`, onde o retry da aplicação e o do proxy se somam.

## Testabilidade (resultado qualitativo)

Como a falha foi simulada em cada variante, do ponto de vista do que foi preciso fazer:

| Variante | Como a falha foi injetada | Precisou mudar código? | Só configuração? |
|---|---|---|---|
| baseline | endpoint do próprio service-b (`GET /admin/fault/set`) | não | sim (flag + chamada HTTP) |
| r4j | idem | não | sim |
| istio | idem | não | sim |
| r4j+istio | idem | não | sim |

A injeção de falha é **a mesma** nas quatro variantes: um endpoint administrativo do service-b, ligado por um flag (`app.fault-admin.enabled`, desligado no experimento sem falhas) e acionado pelo orquestrador via `wget` por localhost dentro do pod (não passa pelo sidecar). Nenhuma variante exigiu alterar o código da aplicação para simular a falha; a diferença de testabilidade entre elas, neste experimento, é nula — o mecanismo de falha é independente da abordagem de resiliência. As diferenças nativas de testabilidade entre as abordagens são analisadas separadamente no roteiro de testabilidade (`results/testabilidade/RESULTADOS-TESTABILIDADE.md`).

## Gráficos

![Taxa de sucesso por segundo](sucesso_tempo.png)

![Tempo de recuperação por variante](boxplot_recuperacao.png)

![Multiplicação de tentativas por variante](boxplot_multiplicacao.png)

## Teste inferencial (preparado, não executado)

A análise permanece descritiva. O script `com_falhas_analisar.py` inclui a função `comparar_recuperacao()`, preparada para comparar o tempo de recuperação entre variantes pelo método do experimento sem falhas (Mann-Whitney U unilateral + δ de Cliff). Para ativá-la, alterar `RODAR_INFERENCIA = True` no topo do script.

## Limitações

- **Ambiente local:** cluster kind de um único nó num notebook; os números absolutos não valem para produção.
- **Uma réplica por serviço:** com o B totalmente fora, não há instância saudável para onde o retry possa cair; por isso o sucesso durante a janela é ~0 em todas as variantes.
- **Repetições no mesmo deploy:** as repetições de uma variante rodam em sequência, sobre os mesmos pods, sem reiniciar; não são totalmente independentes.
- **Aquecimento da JVM:** 30 s de aquecimento descartados antes das repetições.
- **Alinhamento da janela:** a janela de falha é acionada pelo orquestrador por relógio de parede; o início real pode diferir do nominal em ~1–2 s por causa da inicialização do k6. A análise usa as épocas REAIS dos toggles (gravadas em cada rep*-meta.json), não o nominal.
- **Contagem de chegadas em B:** o contador do service-b conta toda requisição que chega ao endpoint, inclusive as que recebem falha injetada; quando o circuit breaker abre, a chamada falha antes de chegar ao B e não é contada (comportamento esperado).
- **Amostragem da janela:** `entradas_fault_on`/`entradas_fault_off` são lidos por `kubectl exec` logo após cada toggle; o round-trip (~décimos de segundo a ~1 s) introduz um pequeno desvio de borda entre o delta de entradas e as requisições do k6 contadas na janela. O efeito é de segundos sobre uma janela de ~20 s e tende a se cancelar entre as bordas; a multiplicação na janela é, portanto, aproximada (serve de sinal >1 x <1, não de medida exata).
- **Sem CPU/memória:** por decisão de método, o experimento com falhas não mede recursos (isso é o experimento sem falhas).

## Dados por repetição

| Variante | Rep. | Enviadas (k6) | Chegadas em B | Mult. total (×) | Mult. janela (×) | Sucesso durante (%) | Recuperação (s) |
|---|---|---|---|---|---|---|---|
| baseline | 1 | 1801 | 1801 | 1,00 | - | 0,5 | 0,0 |
| baseline | 2 | 1801 | 1801 | 1,00 | - | 0,5 | 0,0 |
| baseline | 3 | 1801 | 1801 | 1,00 | - | 0,5 | 0,0 |
| baseline | 4 | 1801 | 1801 | 1,00 | - | 0,5 | 0,0 |
| baseline | 5 | 1801 | 1801 | 1,00 | - | 0,5 | 0,0 |
| baseline | 6 | 1801 | 1801 | 1,00 | - | 0,2 | 0,0 |
| baseline | 7 | 1801 | 1801 | 1,00 | - | 1,0 | 0,0 |
| baseline | 8 | 1794 | 1794 | 1,00 | - | 3,0 | 0,0 |
| baseline | 9 | 1786 | 1785 | 1,00 | - | 8,8 | 0,0 |
| baseline | 10 | 1757 | 1757 | 1,00 | - | 9,4 | 0,0 |
| r4j | 1 | 1800 | 1203 | 0,67 | - | 0,0 | 10,0 |
| r4j | 2 | 1801 | 1204 | 0,67 | - | 0,0 | 10,0 |
| r4j | 3 | 1801 | 1204 | 0,67 | - | 0,0 | 10,0 |
| r4j | 4 | 1801 | 1204 | 0,67 | - | 0,0 | 10,0 |
| r4j | 5 | 1801 | 1204 | 0,67 | - | 0,0 | 10,0 |
| r4j | 6 | 1801 | 1204 | 0,67 | - | 0,0 | 10,0 |
| r4j | 7 | 1801 | 1204 | 0,67 | - | 0,0 | 10,0 |
| r4j | 8 | 1801 | 1204 | 0,67 | - | 0,0 | 10,0 |
| r4j | 9 | 1800 | 1203 | 0,67 | - | 0,0 | 10,0 |
| r4j | 10 | 1801 | 1204 | 0,67 | - | 0,0 | 10,0 |
| istio | 1 | 1801 | 1192 | 0,66 | - | 0,0 | 11,0 |
| istio | 2 | 1801 | 1149 | 0,64 | - | 0,0 | 13,0 |
| istio | 3 | 1801 | 1057 | 0,59 | - | 0,0 | 17,0 |
| istio | 4 | 1801 | 1164 | 0,65 | - | 0,0 | 12,0 |
| istio | 5 | 1801 | 1118 | 0,62 | - | 0,0 | 14,0 |
| istio | 6 | 1801 | 1069 | 0,59 | - | 0,0 | 17,0 |
| istio | 7 | 1801 | 1024 | 0,57 | - | 0,0 | 19,0 |
| istio | 8 | 1801 | 1132 | 0,63 | - | 0,0 | 14,0 |
| istio | 9 | 1801 | 1039 | 0,58 | - | 0,0 | 18,0 |
| istio | 10 | 1800 | 1146 | 0,64 | - | 0,0 | 13,0 |
| r4j+istio | 1 | 1801 | 601 | 0,33 | - | 0,0 | 40,0 |
| r4j+istio | 2 | 1800 | 600 | 0,33 | - | 0,0 | 40,0 |
| r4j+istio | 3 | 1801 | 602 | 0,33 | - | 0,0 | 40,0 |
| r4j+istio | 4 | 1801 | 602 | 0,33 | - | 0,0 | 40,0 |
| r4j+istio | 5 | 1801 | 601 | 0,33 | - | 0,0 | 40,0 |
| r4j+istio | 6 | 1800 | 600 | 0,33 | - | 0,0 | 40,0 |
| r4j+istio | 7 | 1801 | 602 | 0,33 | - | 0,0 | 40,0 |
| r4j+istio | 8 | 1801 | 602 | 0,33 | - | 0,0 | 40,0 |
| r4j+istio | 9 | 1800 | 600 | 0,33 | - | 0,0 | 40,0 |
| r4j+istio | 10 | 1800 | 600 | 0,33 | - | 0,0 | 40,0 |
