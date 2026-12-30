# Comparação entre taxas de falha (10% / 30% / 50% / 100%) — experimento com falhas

Consolida as quatro passadas do experimento com falhas (falha de 503 do próprio `service-b`, janela 20–40 s de
cada repetição de 90 s; variantes baseline / r4j / istio / r4j+istio; 10 reps; 20 req/s). Os
números vêm dos relatórios de cada passada, **sem recálculo** aqui:

- **10%** → [`results/com-falhas/falha-parcial-10/RESULTADOS-COM-FALHAS.md`](falha-parcial-10/RESULTADOS-COM-FALHAS.md)
- **30%** → [`results/com-falhas/falha-parcial-30/RESULTADOS-COM-FALHAS.md`](falha-parcial-30/RESULTADOS-COM-FALHAS.md)
- **50%** → [`results/com-falhas/falha-parcial-50/RESULTADOS-COM-FALHAS.md`](falha-parcial-50/RESULTADOS-COM-FALHAS.md)
- **100%** → [`results/com-falhas/falha-total-100/RESULTADOS-COM-FALHAS.md`](falha-total-100/RESULTADOS-COM-FALHAS.md)

> A passada de **100%** foi feita antes de o harness gravar os contadores de janela
> (`entradas_fault_on`/`off`); por isso ela **não tem multiplicação *na janela***. Onde a coluna de
> 100% precisaria desse dado, usa-se a multiplicação sobre os **90 s inteiros** (rotulada), que no
> cenário total é um limite superior frouxo — a diluição com os trechos saudáveis só aproxima a
> multiplicação para cima de 1, e ainda assim ficou ≤ 1.

## 1. Sucesso durante a janela (mediana) — tolerância a falhas (RQ2)

| Variante | 10% | 30% | 50% | 100% |
|---|---|---|---|---|
| baseline | 89,3% | 70,6% | 49,6% | 0,5% |
| r4j | 100,0% | 3,2% | 0,9% | 0,0% |
| istio | 100,0% | 53,3% | 6,7% | 0,0% |
| r4j+istio | 100,0% | 39,1% | 6,1% | 0,0% |

- **10%:** r4j/istio/r4j+istio **acima** do baseline (100% vs 89%) — o retry cobre as poucas falhas.
  É o único ponto em que a tolerância se comporta como a intuição previa.
- **30%:** inverte — baseline **no topo** (70,6%); as variantes com circuito caem abaixo porque o
  circuit breaker abre (r4j → 3,2%) ou o outlier ejeta a réplica (istio/r4j+istio, muito variáveis).
- **50%:** inversão **consolidada** — baseline ~metade (49,6%, ele só repassa os 503), e as três
  variantes de resiliência bem abaixo (r4j 0,9%, istio 6,7%, r4j+istio 6,1%) porque o circuito agora
  abre/ejeta em **10/10 reps** (nenhuma bimodalidade). Com uma só réplica, o fail-fast troca erro
  lento por erro rápido sem destino são para onde desviar.
- **100%:** todas ~0 — com B totalmente fora e uma só réplica, não há resposta boa a alcançar.

## 2. Multiplicação na janela — retry storm (RQ5)

Mediana; e o **máximo por repetição** onde o regime é bimodal (os dois regimes coexistem na variante).

| Variante | 10% (med.) | 30% (med. · máx/rep) | 50% (med. · máx/rep) | 100% |
|---|---|---|---|---|
| baseline | 1,00 | 1,00 | 1,00 | — ¹ |
| r4j | 1,11 | 0,03 · máx 0,20 | 0,00 · máx 0,05 | — ¹ |
| istio | 1,10 | 0,77 · máx 1,45 | 0,12 · máx 0,65 | — ¹ |
| r4j+istio | 1,11 | 0,59 · máx 1,47 | 0,10 · máx 0,19 | — ¹ |

¹ Sem dado de janela a 100%. Multiplicação sobre os **90 s** (do relatório de 100%): baseline 1,00;
r4j 0,67; istio 0,62; r4j+istio 0,33 — todas **≤ 1** (o circuito/outlier abriu e **suprimiu** chamadas).

- **10%:** amplificação **> 1** nas três variantes de resiliência (~1,10–1,11). **Achado:** a
  amplificação **não** foi claramente monotônica — r4j+istio (1,11) ≈ r4j (1,11) ≈ istio (1,10), e
  **não** se destacou como o pior; esperava-se r4j+istio distintamente maior (as duas camadas de
  retry não se somaram de forma visível a 10%, onde o resíduo de falha após uma camada já é ~1%).
- **30%:** mediana **< 1** nas três (circuito engajando), mas o **máximo por rep** mostra a
  amplificação onde o circuito ficou fechado — istio **1,45×** e r4j+istio **1,47×** (o pior, como
  previsto). r4j quase nunca ficou fechado (máx 0,20).
- **50%:** supressão em **todas as reps** das três (até o máximo por rep fica < 1: r4j 0,05, istio
  0,65, r4j+istio 0,19). Nenhuma rep fechada — o retry storm desaparece porque o circuito nunca deixa
  as chamadas se multiplicarem.
- **100%:** supressão em todas (≤ 1), o extremo oposto.

## 3. Regime por variante (proxy: mult. na janela ≥ 1 = fechado/amplificou; < 1 = aberto-ejetado/suprimiu)

Reps **fechado / aberto** (de 10). O baseline não tem circuito (fica em ~1,0; a divisão é ruído).

| Variante | 10% | 30% | 50% | 100% |
|---|---|---|---|---|
| baseline | 6 / 4 (ref.) | 6 / 4 (ref.) | 10 / 0 (ref.) | — ¹ |
| r4j | **10 / 0** | **0 / 10** | **0 / 10** | (aberto; supr. 90 s) |
| istio | **10 / 0** | 3 / 7 | **0 / 10** | (aberto; supr. 90 s) |
| r4j+istio | **10 / 0** | 4 / 6 | **0 / 10** | (aberto; supr. 90 s) |

## 4. Tempo de recuperação (mediana, s)

| Variante | 10% | 30% | 50% | 100% |
|---|---|---|---|---|
| baseline | 0 | 0 | 0 | 0 |
| r4j | 0 | 11 | 10 | 10 |
| istio | 0 | 19 | 17,5 | 14 |
| r4j+istio | 0 | 16 | 41 | 40 |

A 10% não há recuperação a medir (o sucesso nunca desaba). A partir de 30% o tempo aparece porque o
circuito/ejeção fica aberto depois de B sarar; a 50% o r4j+istio já chega ao patamar de ~41 s que se
mantém a 100% (40 s) — a soma das duas camadas (CB do r4j + ejeção do Istio) é a mais lenta a reabrir.

## 5. A leitura do arco

1. **10% — circuito FECHADO → amplifica e tolera.** As três variantes de resiliência ficam fechadas
   em 10/10 reps: o retry converte as poucas falhas em sucesso (100% > baseline 89%) e amplifica
   modestamente as chamadas que chegam ao B (~1,10×). Sem supressão, sem recuperação a medir.
2. **30% — bimodal; o circuito começa a engajar.** O retry ainda converte falha em sucesso e
   amplifica **nas reps em que o circuito fica fechado** (istio até 1,45×, r4j+istio até 1,47×), mas o
   circuit breaker do r4j abre quase sempre (0/10 fechado) e o outlier do Istio ejeta em parte das
   reps (istio 3/10, r4j+istio 4/10 fechado). A mediana sozinha engana; a leitura é por regime.
3. **50% — circuito ABERTO em todas; a inversão consolida.** O regime misto do 30% desaparece: as três
   variantes abrem/ejetam em 10/10 reps. O sucesso cai bem abaixo do baseline (r4j 0,9%, istio/r4j+istio
   ~6%), a multiplicação é < 1 em toda rep (sem retry storm) e a recuperação do r4j+istio já salta para
   ~41 s. É o ponto onde a resiliência passa a **render menos que não fazer nada**.
4. **100% — circuito ABERTO → suprime.** O circuito/ejeção fica aberto o tempo todo: sucesso ~0,
   multiplicação ≤ 1 (supressão) e recuperação mais longa (r4j+istio 40 s).

Ou seja: a mesma mecânica de resiliência **ajuda** quando a falha é leve (10%: retry cobre, circuito
fechado), **oscila** quando a falha é média (30%: bimodal, circuito engajando) e **protege às custas
de sucesso** a partir de falha alta (50% em diante: fail-fast / ejeção, supressão). O eixo que organiza
o arco é o **estado do circuito**, não a taxa de falha em si — e as quatro passadas mostram a transição
do regime fechado → misto → aberto entre 10% e 50%, bem antes de a falha chegar a 100%.

## 6. Por que o circuito engaja já a 30% (e não só a ≥ 50%)

Config lida (não alterada) em `application-r4j.yaml` e nos manifests de Istio:

- **r4j:** `failure-rate-threshold: 50` avaliado sobre uma **janela rolante de só 10 chamadas**
  (`sliding-window-size: 10`). Uma taxa real de 30% ainda produz, com frequência, rajadas locais de
  ≥ 5 em 10 falhas (~15% das janelas), e há centenas de janelas em 20 s — então o circuito abre quase
  sempre. O retry multiplica as chamadas físicas, cada uma contando no CB.
- **istio / r4j+istio:** o outlier detection ejeta por **5 erros 5xx consecutivos** (não por taxa), o
  que ocorre de vez em quando mesmo em taxas baixas — comportamento intermitente, daí a bimodalidade.

A passada de **50%** confirma a mecânica: quando a taxa real encosta no próprio limiar de 50%, quase
toda janela rolante de 10 chamadas estoura o limite e o circuito abre em 10/10 reps — por isso a
transição fechado → misto → aberto se completa já entre 30% e 50%.

A taxa de falha **não** foi ajustada em nenhuma passada para forçar resultado; os desvios da
expectativa a priori (r4j abrindo a 30%, amplificação não-monotônica a 10%) ficam **registrados**
como achados.
