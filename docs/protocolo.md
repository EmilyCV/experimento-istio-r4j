# Protocolo experimental

Documento de desenho do experimento, escrito antes das execuções.
Para o passo a passo de execução, ver [`guia-execucao.md`](guia-execucao.md).

## Objetivo

Comparar retry e circuit breaker implementados via service mesh (Istio, proxy sidecar)
e via biblioteca de aplicação (Resilience4j) quanto a confiabilidade e manutenibilidade,
na chamada síncrona `service-a → service-b` de um sistema de microsserviços implantado
em Kubernetes.

## Variáveis

### Independentes

- **Abordagem de resiliência:** baseline (sem resiliência), Resilience4j, Istio, Resilience4j + Istio
- **Taxa de falha injetada:** 0%, 10%, 30%, 50%, 100% (HTTP 503 via fault injection)

### Dependentes

- **Confiabilidade:** latência (p50, p95), taxa de sucesso/erro, tempo de recuperação
- **Manutenibilidade — modificabilidade:** arquivos alterados, linhas alteradas, necessidade de rebuild/restart,
  possibilidade de hot-apply
- **Manutenibilidade — testabilidade:** capacidade de injetar falhas e observar o comportamento sem alterar o código da
  aplicação

### Controladas

- Cluster: kind, 1 nó, 1 réplica por serviço
- Carga: 20 req/s constante, gerada pelo k6 de dentro do cluster (sem sidecar)
- Duração: 90 s por repetição, com 30 s de aquecimento descartados
- Topologia: `service-a` → `service-b` (cadeia síncrona; `service-b` gasta 5 ms de CPU)
- Recursos iguais para a aplicação em todas as variantes (1 core de CPU, 512 Mi de memória, `requests = limits`)

## Repetições

10 repetições por configuração, em ordem sequencial (sem randomização — a carga é automatizada e não envolve
participantes humanos). As 10 repetições rodam sobre os mesmos pods, sem reiniciar entre elas.

## Configuração de resiliência

Os parâmetros correspondentes entre as abordagens, com as equivalências e as diferenças, estão em [
`parametros-r4j-istio.md`](parametros-r4j-istio.md). Em resumo:

**Retry:**

- Resilience4j: `max-attempts: 3` (conta a chamada original), `wait-duration: 25 ms` (fixa), em 5xx, timeout e falha de
  conexão
- Istio: `retries.attempts: 2` (adicionais à chamada original → 3 tentativas no total), `perTryTimeout: 500 ms`,
  `timeout: 2s` de rota, `retryOn: 5xx,reset,connect-failure`; espera entre tentativas pelo backoff padrão do Envoy
  (base 25 ms, máx. 250 ms)

**Circuit breaker:**

- Resilience4j: `sliding-window-size: 10` e `minimum-number-of-calls: 10`, `failure-rate-threshold: 50%`, 30 s no estado
  aberto, com máquina de estados (fechado → aberto → semi-aberto)
- Istio: `outlierDetection` com `consecutive5xxErrors: 5`, `baseEjectionTime: 30s`, `maxEjectionPercent: 100` (ejeção
  estatística da instância, sem máquina de estados)

> Os dois circuit breakers têm objetivo equivalente, mas valores e mecânica diferentes (taxa em janela × erros
> consecutivos). Ver os detalhes em [`parametros-r4j-istio.md`](parametros-r4j-istio.md).

## Plano de análise

### Experimento quantitativo (sem falhas e com falhas)

- Teste: Mann-Whitney U unilateral (amostras independentes, distribuição não normal)
- Correção: Bonferroni para comparações múltiplas
- Tamanho de efeito: delta de Cliff (Romano et al., 2006)
- Interpretação: desprezível (|d| < 0,147), pequeno, médio, grande (|d| ≥ 0,474)

Hipóteses formais para o experimento sem falhas: ver [`hipoteses-sem-falhas.md`](hipoteses-sem-falhas.md).

### Experimento qualitativo (modificabilidade e testabilidade)

- Protocolo de observação estruturado (um avaliador)
- Critérios pré-definidos em roteiro (ver [`roteiro-modificabilidade.md`](roteiro-modificabilidade.md))
- Comparação por critério entre abordagens

## Desvios do plano

- Uma das 10 repetições do r4j+istio a 30% de falha não recuperou no intervalo de observação — reportada como observação
  censurada ("> X s").
