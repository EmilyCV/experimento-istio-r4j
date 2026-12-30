# Resultados do experimento com falhas - Istio × Resilience4j

Gerado por `com_falhas_analisar.py` em 2026-12-12 23:33.

> **Cenário com falhas.** O próprio `service-b` responde HTTP 503 em 30% das requisições durante uma janela de falha (segundos 20–40 de cada repetição de 90 s); fora da janela ele responde 200 normalmente. A falha é igual nas quatro variantes e **não** usa o fault injection do Istio (ela vem da aplicação). Mede-se a resiliência **em ação**: confiabilidade (tolerância a falhas e recuperabilidade) e a multiplicação de tentativas.

## Condições da execução

| Variante | Repetições | Duração (s) | Taxa (req/s) | Sucesso antes da falha (mediana) | Iterações descartadas (soma) |
|---|---|---|---|---|---|
| baseline | 10 | 90 | 20 | 100,00% | 0 |
| r4j | 10 | 90 | 20 | 100,00% | 0 |
| istio | 10 | 90 | 20 | 100,00% | 0 |
| r4j+istio | 10 | 90 | 20 | 100,00% | 0 |

Perfil de falha: rate = 30%, status = 503, delay = 0 ms. O script deixa esse perfil parametrizado para uma passada parcial futura.

## Medianas por variante (dispersão = p25–p75)

A unidade de análise é a repetição (10 por variante). Só estatística descritiva; sem teste inferencial.

| Medida | baseline | r4j | istio | r4j+istio |
|---|---|---|---|---|
| Taxa de sucesso durante a falha (%) | 70,6 (68,3–72,2) | 3,2 (2,2–12,7) | 53,3 (33,1–73,6) | 39,1 (11,9–100,0) |
| Tempo de recuperação (s) | 0,0 (0,0–0,0) | 11,0 (10,0–12,5) | 19,0 (14,0–27,8) | 16,0 (0,0–41,0) |
| Multiplicação de tentativas - total 90 s (×) | 1,00 (1,00–1,00) | 0,67 (0,67–0,67) | 0,67 (0,64–0,69) | 0,55 (0,34–1,09) |
| **Multiplicação de tentativas - NA JANELA (×)** | 1,00 (1,00–1,00) | 0,03 (0,01–0,15) | 0,77 (0,46–0,99) | 0,59 (0,17–1,40) |
| Chegadas em B por repetição | 1801 (1801–1801) | 1207 (1205–1214) | 1213 (1147–1238) | 998 (621–1968) |
| Enviadas pelo k6 por repetição | 1801 (1801–1801) | 1801 (1800–1801) | 1801 (1800–1801) | 1801 (1801–1801) |

> **Multiplicação NA JANELA** (chegadas em B durante a janela ÷ requisições do k6 na janela) é o indicador de *retry storm* (RQ5): **> 1** = o circuito ficou FECHADO e o retry amplificou as chamadas que chegaram ao B; **< 1** = o circuit breaker / outlier detection ABRIU e suprimiu chamadas. A multiplicação sobre os 90 s inteiros dilui esse efeito com os trechos saudáveis; por isso a leitura da janela é a que vale para a RQ5. Fica **-** na passada total (os campos `entradas_fault_on`/`off` não existiam).

> r4j+istio: 1 de 10 repetições **não recuperaram** dentro da janela observada. Essas repetições são reportadas como observações censuradas (tempo de recuperação registrado como "> duração observada"), sem excluí-las da análise nem imputar um valor arbitrário.

## Resumo por regime (proxy do estado do circuito)

Classificação **aproximada** de cada repetição pela multiplicação na janela, usada como *proxy* do estado do circuito durante a falha (não é leitura direta do circuit breaker / outlier detection): **≥ 1,0 = circuito FECHADO (amplificou)**; **< 1,0 = circuito ABERTO / réplica EJETADA (suprimiu)**. O `baseline` não tem circuito e entra só como referência (mult ~1,0). Quando os dois regimes coexistem na mesma variante, a mediana sozinha engana; o quadro abaixo separa os grupos.

| Variante | Reps fechado (≥1,0) | Sucesso jan. — fechado (med.) | Mult. jan. — fechado (med.) | Reps aberto (<1,0) | Sucesso jan. — aberto (med.) | Mult. jan. — aberto (med.) |
|---|---|---|---|---|---|---|
| baseline | 6 | 71,1 | 1,00 | 4 | 69,5 | 1,00 |
| r4j | 0 | — | — | 10 | 3,2 | 0,03 |
| istio | 3 | 97,1 | 1,41 | 7 | 38,8 | 0,57 |
| r4j+istio | 4 | 100,0 | 1,43 | 6 | 16,4 | 0,23 |

> A classificação é um **proxy aproximado**: usa a multiplicação na janela como indício do estado do circuito, não os contadores do Resilience4j/Envoy. Numa variante **bimodal** (reps nos dois regimes), a amplificação do *retry storm* fica na coluna *fechado* (mult ≥ 1, sucesso alto) e a supressão do circuit breaker / ejeção na coluna *aberto* (mult < 1, sucesso baixo). Para análise, variantes bimodais são separadas por regime (circuito fechado vs. aberto) em vez de reportadas apenas pela mediana agregada, que mascara a dinâmica subjacente.

## Leitura

- **Taxa de sucesso durante a falha (tolerância a falhas, RQ2):** sob falha parcial (30% de erro) o resultado é **bimodal** (ver o *Resumo por regime* acima). Nas repetições em que o circuito fica **fechado**, o retry alcança as respostas boas e **converte falha em sucesso**, ficando **acima** do `baseline`. Nas repetições em que o circuit breaker do `r4j` **abre** ou o outlier detection do Istio **ejeta** a réplica, as chamadas falham rápido (*fail-fast*) ou ficam sem destino saudável e o sucesso cai **abaixo** do `baseline`. Por isso a **mediana sozinha engana**: a leitura correta é por regime, não pela mediana agregada.
- **Tempo de recuperação:** mede quanto tempo após o B sarar a taxa de sucesso volta a ≥ 99% e assim fica por ≥ 3 s. O `baseline` tende a voltar na hora; as abordagens com circuit breaker (r4j, istio, r4j+istio) podem demorar enquanto o circuito/ejeção continua aberto (~30 s).
- **Multiplicação de tentativas NA JANELA (retry storm, RQ5):** também **bimodal**. Nas reps de circuito **fechado**, o retry **amplifica** as chamadas que chegam ao B (multiplicação na janela **> 1**, maior no `r4j+istio`, onde o retry da aplicação e o do proxy se somam). Nas reps em que o circuito **abre / ejeta**, as chamadas são **suprimidas** (multiplicação **< 1**). Dois motivos para o circuito engajar mesmo com erro parcial: **(a)** o CB do `r4j` avalia o limiar de 50% sobre uma **janela rolante de só 10 chamadas** (`sliding-window-size: 10`), então uma taxa real abaixo de 50% ainda produz, com frequência, rajadas locais ≥ 50% que o abrem — e o retry multiplica as chamadas físicas, cada uma contando no CB; **(b)** o outlier detection do Istio ejeta por **5 erros 5xx *consecutivos*** (não por taxa), o que ocorre de vez em quando mesmo em taxas baixas. A taxa de falha **NÃO** foi ajustada para contornar nenhum dos dois efeitos — ambos ficam **registrados**.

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

![Multiplicação de tentativas na janela](boxplot_multiplicacao_janela.png)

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
| baseline | 1 | 1801 | 1801 | 1,00 | 1,00 | 70,2 | 0,0 |
| baseline | 2 | 1801 | 1801 | 1,00 | 1,00 | 72,4 | 0,0 |
| baseline | 3 | 1801 | 1801 | 1,00 | 1,00 | 68,4 | 0,0 |
| baseline | 4 | 1801 | 1801 | 1,00 | 1,00 | 72,3 | 0,0 |
| baseline | 5 | 1801 | 1801 | 1,00 | 1,00 | 72,5 | 0,0 |
| baseline | 6 | 1801 | 1801 | 1,00 | 1,00 | 68,0 | 0,0 |
| baseline | 7 | 1801 | 1801 | 1,00 | 1,01 | 68,2 | 0,0 |
| baseline | 8 | 1801 | 1801 | 1,00 | 1,00 | 72,0 | 0,0 |
| baseline | 9 | 1801 | 1801 | 1,00 | 1,00 | 71,0 | 0,0 |
| baseline | 10 | 1801 | 1801 | 1,00 | 1,00 | 67,5 | 0,0 |
| r4j | 1 | 1800 | 1207 | 0,67 | 0,01 | 2,4 | 10,0 |
| r4j | 2 | 1801 | 1224 | 0,68 | 0,20 | 15,5 | 13,0 |
| r4j | 3 | 1800 | 1204 | 0,67 | 0,00 | 1,0 | 10,0 |
| r4j | 4 | 1801 | 1205 | 0,67 | 0,03 | 2,7 | 11,0 |
| r4j | 5 | 1801 | 1207 | 0,67 | 0,04 | 3,6 | 11,0 |
| r4j | 6 | 1801 | 1206 | 0,67 | 0,02 | 2,2 | 10,0 |
| r4j | 7 | 1800 | 1220 | 0,68 | 0,19 | 15,5 | 13,0 |
| r4j | 8 | 1801 | 1207 | 0,67 | 0,04 | 4,1 | 11,0 |
| r4j | 9 | 1801 | 1216 | 0,68 | 0,19 | 16,3 | 13,0 |
| r4j | 10 | 1801 | 1205 | 0,67 | 0,01 | 1,2 | 10,0 |
| istio | 1 | 1801 | 1138 | 0,63 | 0,83 | 56,2 | 31,0 |
| istio | 2 | 1801 | 1990 | 1,10 | 1,45 | 97,1 | 0,0 |
| istio | 3 | 1801 | 1127 | 0,63 | 0,70 | 50,4 | 28,0 |
| istio | 4 | 1801 | 1234 | 0,69 | 0,57 | 38,8 | 20,0 |
| istio | 5 | 1801 | 1974 | 1,10 | 1,41 | 97,8 | 0,0 |
| istio | 6 | 1800 | 1217 | 0,68 | 0,42 | 31,2 | 18,0 |
| istio | 7 | 1801 | 1173 | 0,65 | 0,10 | 7,1 | 14,0 |
| istio | 8 | 1800 | 1239 | 0,69 | 0,92 | 64,6 | 27,0 |
| istio | 9 | 1801 | 1209 | 0,67 | 1,01 | 76,6 | 31,0 |
| istio | 10 | 1800 | 1128 | 0,63 | 0,01 | 0,7 | 14,0 |
| r4j+istio | 1 | 1801 | 1992 | 1,11 | 1,46 | 100,0 | 0,0 |
| r4j+istio | 2 | 1801 | 643 | 0,36 | 0,35 | 25,5 | 45,0 |
| r4j+istio | 3 | 1801 | 607 | 0,34 | 0,05 | 3,7 | 41,0 |
| r4j+istio | 4 | 1801 | 614 | 0,34 | 0,11 | 7,3 | 42,0 |
| r4j+istio | 5 | 1801 | 1970 | 1,09 | 1,41 | 100,0 | 0,0 |
| r4j+istio | 6 | 1801 | 1997 | 1,11 | 1,47 | 100,0 | 0,0 |
| r4j+istio | 7 | 1801 | 723 | 0,40 | 0,71 | 49,0 | - |
| r4j+istio | 8 | 1801 | 1273 | 0,71 | 0,46 | 29,3 | 16,0 |
| r4j+istio | 9 | 1801 | 1962 | 1,09 | 1,39 | 100,0 | 0,0 |
| r4j+istio | 10 | 1801 | 607 | 0,34 | 0,05 | 2,9 | 41,0 |
