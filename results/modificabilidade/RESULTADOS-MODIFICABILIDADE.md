# Resultados do roteiro de modificabilidade - Istio × Resilience4j

Execução manual do `ROTEIRO-MODIFICABILIDADE.md` em 2026-12-09. Avalia a
**modificabilidade** (subcaracterística da **manutenibilidade**, ISO/IEC 25010):
o grau em que o produto pode ser modificado de forma eficaz e eficiente, sem
introduzir defeitos. **Não é teste estatístico e não houve cronômetro** - é uma
comparação qualitativa do impacto de mudar um parâmetro de retry em cada
abordagem.

## A tarefa executada

Mudar o retry de **3 para 2 tentativas no total**, uma vez em cada abordagem, e
**confirmar no cluster que a mudança entrou em vigor**. As duas linhas abaixo
significam a mesma coisa (ver `PARAMETROS.md`): o Resilience4j conta a primeira
tentativa, o Istio conta só as repetições, então `max-attempts: 2` (r4j)
corresponde a `attempts: 1` (Istio) - ambos = 2 tentativas no total.

| Abordagem | Arquivo | Mudança |
|---|---|---|
| Resilience4j | `services/src/main/resources/application-r4j.yaml` | `max-attempts: 3` → `max-attempts: 2` |
| Istio | `k8s/sem-falhas/istio/virtual-service.yaml` | `attempts: 2` → `attempts: 1` |

> As duas edições foram **revertidas ao final**: os dois arquivos estão
> idênticos ao original (`git diff` limpo) e as variantes foram removidas do
> cluster. Nada do experimento sem falhas ficou alterado.

## O que cada abordagem exigiu (observado)

### Resilience4j

1. Editar 1 linha em `application-r4j.yaml` (`max-attempts: 3` → `2`).
2. `git diff --stat`: **1 arquivo, 1 linha** (1 inserção, 1 remoção).
3. Recompilar o jar: `mvn -f services/pom.xml clean package -DskipTests`.
4. Gerar a imagem: `docker build -t resilience-service:1.0 services`.
5. Carregar no kind: `kind load docker-image resilience-service:1.0 --name exp-cluster`.
6. Reiniciar o pod: `kubectl -n r4j rollout restart deployment/service-a`.
7. **Confirmação (Actuator):** só **depois** de recompilar, regerar a imagem,
   recarregar e reiniciar o pod é que apareceu `"maxAttempts":2`. Antes disso o
   valor continuava `3`.

A configuração do Resilience4j **mora dentro do artefato** (o
`application-r4j.yaml` vai para o jar). Por isso a mudança percorre todo o ciclo
de build e **exige reiniciar o pod** - ou seja, há indisponibilidade da
instância durante a troca; a mudança **não** aplica com a aplicação rodando.

### Istio

1. Editar 1 linha em `virtual-service.yaml` (`attempts: 2` → `1`).
2. `git diff --stat`: **1 arquivo, 1 linha** (1 inserção, 1 remoção).
3. Aplicar: `kubectl apply -f k8s/sem-falhas/istio/virtual-service.yaml` →
   `virtualservice.networking.istio.io/service-b configured`.
4. **Confirmação (istioctl proxy-config):** `"numRetries": 1` já aparecia na
   **primeira verificação** (istiod propaga ao sidecar em ~1 s). **Nada foi
   recompilado nem reiniciado**, e a aplicação continuou servindo durante a
   troca.

A configuração do Istio é um recurso do cluster (CRD `VirtualService`), **fora
do artefato**. A mudança é só um `kubectl apply`; o plano de controle
reconfigura o proxy em quente, sem recompilar e sem reiniciar o pod.

## Tabela de critérios de impacto

| Mudança | Abordagem | Arquivos alterados | Linhas alteradas | Precisou de rebuild da imagem? | Precisou reiniciar o pod? | Aplica com a aplicação rodando? | Alcance da mudança |
|---|---|---|---|---|---|---|---|
| Retry 3→2 | Resilience4j | 1 | 1 | **Sim** | **Sim** | **Não** | editar YAML → `mvn package` → `docker build` → `kind load` → `rollout restart` |
| Retry 3→2 | Istio | 1 | 1 | Não | Não | **Sim** | editar YAML → `kubectl apply` (istiod propaga ao sidecar em ~1 s) |

**Alcance da mudança:** no Resilience4j a mudança só vale após o ciclo completo
de build e o restart do pod (com indisponibilidade); no Istio vale com um único
`kubectl apply`, em quente, sem downtime.

## Leitura (modificabilidade, ISO/IEC 25010)

- **Esforço do artefato é igual:** as duas abordagens trocam **1 arquivo, 1
  linha**. A diferença de modificabilidade **não** está em quanto código se
  altera.
- **A diferença está no ciclo de ativação e na disponibilidade:** como a
  configuração do Resilience4j é **compilada dentro do artefato**, mudá-la custa
  um ciclo de build (Maven → imagem → load) e **reinício do pod**, com janela de
  indisponibilidade. A configuração do Istio vive **fora do artefato**, como
  recurso do cluster, e troca **em quente**, sem rebuild e sem downtime.
- **Implicação prática:** para ajustes operacionais de resiliência (afinar
  retry/timeout em produção), a abordagem de malha de serviço oferece
  modificabilidade mais barata e sem interrupção; a abordagem de biblioteca
  acopla o parâmetro ao ciclo de vida do artefato.

## Observação sobre a configuração externalizada (para discussão)

O Spring permitiria sobrescrever o valor **fora** do jar, por exemplo com
`SPRING_APPLICATION_JSON='{"resilience4j":{"retry":{"instances":{"serviceB":{"max-attempts":2}}}}}'`
no YAML do Kubernetes. Isso evitaria o recompile, **mas o pod ainda precisaria
reiniciar** para reler a configuração - ou seja, a indisponibilidade
permaneceria. Este roteiro usou o caminho adotado no projeto (configuração junto
do código). Vale citar a alternativa ao discutir os resultados: ela reduz o
custo de build, não o de disponibilidade.

## Como foi confirmado (rastreabilidade)

| Abordagem | Comando de confirmação | Antes | Depois |
|---|---|---|---|
| Resilience4j | `wget .../actuator/configprops/resilience4j.retry` | `"maxAttempts":3` | `"maxAttempts":2` (só após rebuild + restart) |
| Istio | `istioctl proxy-config route … \| grep numRetries` | `"numRetries": 2` | `"numRetries": 1` (~1 s após `kubectl apply`, sem restart) |

## Limitações

- **Qualitativo, sem cronômetro:** mede o que cada mudança **exige** (artefatos,
  ciclo de build, disponibilidade), não quanto tempo leva.
- **Ambiente local:** cluster kind de um único nó; o `kind load` substitui o
  registry de produção. Num cluster real, o passo equivalente seria
  `docker push` + `rollout`, mas a natureza da diferença (rebuild+restart ×
  apply em quente) se mantém.
- **Uma linha por abordagem:** a tarefa altera um único parâmetro; mudanças
  maiores (ex.: trocar a política de retry inteira) poderiam ampliar a diferença
  de esforço, não reduzi-la.
