# Roteiro de testabilidade - Istio × Resilience4j

Roteiro **qualitativo**, sem estatística, para comparar o que cada abordagem
**oferece nativamente** para criar um cenário de falha controlado e verificar o
comportamento dos padrões de resiliência. Avalia a **testabilidade**
(subcaracterística da **manutenibilidade**, ISO/IEC 25010, RQ3): o grau de
eficácia e eficiência com que se podem estabelecer critérios de teste para um
sistema e executar testes para verificar se esses critérios foram atendidos.

> **Status:** Fase A (roteiro) + Fase B (demonstração concreta) executadas. A
> Fase B subiu a variante istio no namespace descartável `istio`, injetou o
> fault, coletou os artefatos e **reverteu tudo** (VirtualService original
> reaplicado e namespace removido). Ver a seção *Demonstração concreta* ao final.

## A pergunta (RQ3, testabilidade)

Para verificar o comportamento dos padrões de resiliência (retry, circuit
breaker, timeout), é preciso **provocar uma falha controlada** no `service-b` -
por exemplo, forçá-lo a responder HTTP 503 numa fração das requisições, por um
intervalo definido. A pergunta de testabilidade é:

> **O que cada abordagem exige para criar esse cenário de falha controlado?**
> Precisa alterar o código da aplicação? Precisa de uma ferramenta ou artefato
> externo? Dá para fazer só com configuração? Aplica com a aplicação rodando?

Não se trata de medir a confiabilidade (isso é o experimento com falhas), e sim de medir o
**custo de montar o experimento de falha** em cada abordagem.

## Observação importante: por que o experimento com falhas achou testabilidade "nula"

No **teste de confiabilidade** (experimento com falhas), a falha foi injetada **de propósito**
por um endpoint administrativo do próprio `service-b`
(`GET /admin/fault/set`, ligado pelo flag `app.fault-admin.enabled`), **igual
nas quatro variantes** (baseline, r4j, istio, r4j+istio). Essa é a abordagem adotada, e ela está **correta** para aquele teste: para a
confiabilidade ser comparável, a falha tem de ser **idêntica** nas quatro
variantes - não pode depender da abordagem de resiliência, senão não se compara
"a mesma falha" entre elas.

Como consequência, o mecanismo de falha do experimento com falhas é **independente da
abordagem**, e por isso o relatório do experimento com falhas registra testabilidade **nula
entre as variantes** - todas usaram o mesmo endpoint e nenhuma precisou de nada
diferente. **Essa conclusão continua valendo para o experimento com falhas.**

Este roteiro mede outra coisa: **não** o que o experimento fez (de propósito,
igual para todos), e sim o que **cada abordagem proveria nativamente** se o
objetivo fosse montar o cenário de falha *usando os recursos da própria
abordagem*. É aí que a seção 2.4 da monografia afirma que o fault injection do
Istio "contribui para a testabilidade" - e é essa diferença nativa que a tabela
abaixo compara.

## Tabela de critérios de testabilidade

Critério: **injetar uma falha controlada** (ex.: 503 abortado, ou atraso) nas
chamadas ao `service-b`, para exercitar os padrões de resiliência.

| Abordagem | Injeção de falha nativa? | Precisa alterar código da aplicação? | Precisa de ferramenta/artefato externo? | Só configuração? | Aplica com a aplicação rodando? | Alcance |
|---|---|---|---|---|---|---|
| **Istio** | **Sim** - `fault.abort` / `fault.delay` no `VirtualService` | **Não** | **Não** | **Sim** | **Sim** (istiod propaga ao sidecar em ~1 s) | editar `VirtualService` → `kubectl apply`; a falha é injetada pelo mesh na borda do proxy, sem tocar no serviço |
| **Resilience4j / aplicação** | **Não** - a biblioteca não injeta falha, só reage a ela | **Sim** (endpoint/stub de teste no código) **ou** não, se usar ferramenta externa | **Sim**, por uma das vias: endpoint de teste no próprio artefato **ou** proxy/mock externo (ex.: Toxiproxy, WireMock) | **Não** (exige código ou infraestrutura de teste) | depende da via (endpoint no código → rebuild + restart; proxy externo → subir o proxy) | alterar o artefato (como o `/admin/fault` do experimento) ou acrescentar infraestrutura de teste no caminho da chamada |

## Detalhamento

### Istio - fault injection nativo (configuração)

O Istio injeta falha **declarativamente** no `VirtualService`, pelo bloco
`fault`:

- `fault.abort` - aborta uma fração das requisições com um status HTTP (ex.:
  503) - equivale à falha de 503 do experimento com falhas, mas **vinda do mesh**;
- `fault.delay` - adiciona latência a uma fração das requisições (útil para
  exercitar timeout).

Características (fundamentadas nas configs do projeto e na seção 2.4):

- **Sem código:** o `service-b` não muda; a falha é imposta pelo sidecar do
  `service-a` (o lado que chama), no mesmo ponto em que ele já aplica retry e
  timeout (ver `k8s/sem-falhas/istio/virtual-service.yaml`).
- **Sem rebuild:** é um CRD do cluster, fora do artefato.
- **Em quente:** entra com `kubectl apply`; o istiod reconfigura o proxy em
  ~1 s, sem reiniciar pod (mesmo ciclo observado no roteiro de modificabilidade).
- **Controlado:** dá para parametrizar porcentagem e status, e **reverter**
  removendo o bloco `fault` e reaplicando o `VirtualService`.

Isso é o que a **seção 2.4** da monografia descreve como contribuição do Istio
para a testabilidade, alinhado a **Heorhiadi et al. (2016)** (testar
resiliência de microsserviços injetando falhas na camada de rede, sem alterar os
serviços).

### Resilience4j / aplicação - sem injeção nativa

O Resilience4j é uma **biblioteca de reação a falhas** (retry, circuit breaker,
bulkhead, rate limiter): ele **consome** falhas, mas **não tem recurso nativo
para produzi-las**. Para montar o cenário de falha controlado, é preciso uma de
duas vias, ambas fora da biblioteca:

1. **Endpoint/stub de teste no código da aplicação** - foi o caminho adotado no
   experimento: o `service-b` ganhou o endpoint `/admin/fault` (controlado por
   flag) para responder 503 sob demanda. Exige **alterar o artefato** (código +
   rebuild + restart para ativar).
2. **Ferramenta externa no caminho da chamada** - um proxy ou mock que simule a
   falha, ex.: **Toxiproxy** (injeta falhas de rede/latência) ou **WireMock**
   (stub de respostas HTTP). Não altera o código da aplicação, mas exige
   **acrescentar e operar infraestrutura de teste**.

Em ambos os casos, a capacidade de criar a falha **não vem da abordagem de
resiliência** - vem de código extra ou de uma ferramenta à parte.

## Leitura (testabilidade, ISO/IEC 25010)

- **A diferença de testabilidade é nativa, não experimental.** Como o experimento com falhas
  usou de propósito um endpoint independente da abordagem (para a falha ser
  idêntica nas quatro variantes), a diferença de testabilidade **não aparece no
  experimento de confiabilidade**. Ela aparece quando se pergunta o que cada
  abordagem provê **por si** para montar o cenário de falha.
- **Istio reduz o custo de montar o teste de falha:** injeta a falha por
  configuração, sem tocar no serviço e em quente - o próprio mesh vira
  instrumento de teste de resiliência.
- **Resilience4j não oferece isso nativamente:** para testar a reação dele a
  falhas, é preciso produzir a falha por fora (endpoint de teste no artefato ou
  ferramenta externa), acoplando o teste ao código ou somando infraestrutura.
- **Implicação prática:** a vantagem de testabilidade do Istio é na
  **montagem do cenário de falha** (instrumentação), não na qualidade da reação
  à falha - essa, o experimento com falhas mediu e mostrou depender do estado do circuito.

## Limitações

- **Qualitativo:** compara o que cada abordagem **exige/oferece** para instrumentar
  a falha, não quanto tempo leva nem a cobertura de tipos de falha.
- **Escopo da falha:** o Istio injeta falha na **camada de rede/HTTP** (abort de
  status, atraso); falhas internas do serviço (ex.: exceção de lógica) ainda
  precisariam de código de teste em qualquer abordagem.
- **Ferramentas externas citadas** (Toxiproxy, WireMock) são **exemplos** de vias
  possíveis para o lado Resilience4j; o experimento não as usou (usou o endpoint
  `/admin/fault`).

## Demonstração concreta (Fase B, executada em 2026-12-13)

Para comprovar que o Istio injeta a falha **sem tocar no código**, subiu-se a
variante istio num namespace descartável (`istio`), aplicou-se um `fault.abort`
de 503 em 100% e verificou-se o efeito com chamadas `service-a → service-b`
pelo mesh. **Tudo foi revertido ao final** (VirtualService original reaplicado,
namespace removido; `git diff` limpo nas configs, nada commitado).

### O que foi acrescentado ao `VirtualService` (único trecho novo)

Partindo do `k8s/sem-falhas/istio/virtual-service.yaml` original, o **único** acréscimo foi
o bloco `fault` (cópia descartável, fora do repositório):

```yaml
  http:
    - fault:
        abort:
          httpStatus: 503
          percentage:
            value: 100
      route:
        - destination:
            host: service-b
      # timeout/retries idênticos ao original
      timeout: 2s
      retries:
        attempts: 2
        perTryTimeout: 500ms
        retryOn: 5xx,reset,connect-failure
```

Confirmação de que o plano de controle propagou o fault ao sidecar do service-a
(`istioctl proxy-config route … -o json`):

```json
"abort": {
    "httpStatus": 503,
    "percentage": { "numerator": 1000000, ... }   // 100%
}
```

### Chamadas `service-a → service-b` (via mesh), antes e depois

Comando (do container **app** do service-a, para o tráfego passar pelo sidecar):
`kubectl -n istio exec deploy/service-a -c app -- wget -S -qO- http://service-b:8080/api/b/<id>`

**Antes (sem fault) — 200, resposta real do service-b:**

```
HTTP/1.1 200 OK   {"id":"1","value":10.48,"cpuTimeMs":5}
HTTP/1.1 200 OK   {"id":"2","value":10.49,"cpuTimeMs":5}
HTTP/1.1 200 OK   {"id":"3","value":10.50,"cpuTimeMs":5}
```

**Depois (com `fault.abort` 503 100%) — 503 injetado pelo mesh:**

```
HTTP/1.1 503 Service Unavailable
HTTP/1.1 503 Service Unavailable
HTTP/1.1 503 Service Unavailable
```

**Após reverter (VirtualService original reaplicado) — 200 de novo:**

```
HTTP/1.1 200 OK   {"id":"1","value":10.48,"cpuTimeMs":5}
HTTP/1.1 200 OK   {"id":"2","value":10.49,"cpuTimeMs":5}
```

### Leitura da demonstração

- O `service-b` **não foi alterado** (mesma imagem, mesmo código, sem rebuild, sem
  restart): o 503 foi produzido pelo **sidecar Envoy** do service-a a partir da
  configuração do `VirtualService`. A falha é controlada (status e porcentagem) e
  reversível (basta remover o bloco `fault` e reaplicar).
- Isso materializa a diferença nativa de testabilidade da tabela de critérios:
  no lado Istio bastou **configuração em quente**; no lado Resilience4j seria
  preciso o endpoint `/admin/fault` no código (o caminho do experimento com falhas) ou uma
  ferramenta externa.
- Observação de método: a chamada precisa sair do **container da aplicação**
  (não do próprio `istio-proxy`), porque o tráfego de saída originado dentro do
  sidecar não passa pela interceptação do mesh — detalhe de funcionamento do
  Istio, não da injeção de falha.
