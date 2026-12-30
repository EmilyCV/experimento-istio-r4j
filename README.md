# Retry e circuit breaker: Istio (service mesh) × Resilience4j (biblioteca de aplicação)

Experimento comparativo que mede o efeito de retry e circuit breaker implementados
no nível de infraestrutura (Istio, sidecar) e no nível de aplicação (Resilience4j)
sobre a confiabilidade e a manutenibilidade de um sistema de microsserviços.

**Status:** Concluído (dez/2026).

## Pergunta

Como retry e circuit breaker, implementados via service mesh (Istio) ou via biblioteca
de aplicação (Resilience4j), diferem em confiabilidade e manutenibilidade em
microsserviços?

## Requisitos

| Componente       | Versão usada                                                  |
|------------------|---------------------------------------------------------------|
| Docker Desktop   | 4.x (~8 GB de memória)                                        |
| kind             | v0.33.0                                                       |
| kubectl          | 1.34                                                          |
| Istio (istioctl) | 1.24.2                                                        |
| Java             | 21 (Eclipse Temurin)                                          |
| Maven            | 3.9                                                           |
| k6               | roda no cluster como imagem `grafana/k6:2.2.0`                |
| Python           | 3.11 (pandas, scipy, matplotlib — para os scripts de análise) |

> Verificar [docs/guia-execucao.md](docs/guia-execucao.md) para a lista completa, as versões
> exatas e as instruções de instalação.

## Teste rápido (~5 min)

```bash
# 1. Compilar o jar e gerar a imagem
mvn -f services/pom.xml clean package -DskipTests
docker build -t resilience-service:1.0 services

# 2. Criar o cluster e carregar a imagem
kind create cluster --name exp-cluster --config k8s/kind-config.yaml
kind load docker-image resilience-service:1.0 --name exp-cluster

# 3. Instalar metrics-server e Istio
kubectl apply -f k8s/metrics-server/components.yaml
istioctl install --set profile=minimal -y

# 4. Rodar uma passada curta de validação (2 repetições de 15 s)
./scripts/sem-falhas-rodar.sh baseline 2 15
```

> Para a reprodução completa dos blocos de experimento, ver [docs/guia-execucao.md](docs/guia-execucao.md).

## Experimentos e resultados

| Bloco                      | O que testa                                                     | Comando                                                                         | Resultado                                                                                                            | Limite                                            |
|----------------------------|-----------------------------------------------------------------|---------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------|---------------------------------------------------|
| Sem falhas                 | Overhead do sidecar e da biblioteca na latência e nos recursos  | `scripts/sem-falhas-rodar.sh`                                                   | [`results/sem-falhas/RESULTADOS.md`](results/sem-falhas/RESULTADOS.md)                                               | Só carga de leitura, 1 réplica, sem falha em cena |
| Com falhas (10/30/50/100%) | Tolerância a falhas e recuperação sob injeção de falha HTTP 503 | `scripts/com-falhas-rodar.sh`                                                   | [`results/com-falhas/COMPARACAO-FALHAS.md`](results/com-falhas/COMPARACAO-FALHAS.md)                                 | Falha sintética (abort), sem degradação gradual   |
| Modificabilidade           | Esforço para alterar o retry (3→2 tentativas)                   | Manual ([`docs/roteiro-modificabilidade.md`](docs/roteiro-modificabilidade.md)) | [`results/modificabilidade/RESULTADOS-MODIFICABILIDADE.md`](results/modificabilidade/RESULTADOS-MODIFICABILIDADE.md) | Avaliação qualitativa, um avaliador               |
| Testabilidade              | Capacidade de injetar e observar falhas em teste                | Manual (roteiro no próprio resultado)                                           | [`results/testabilidade/RESULTADOS-TESTABILIDADE.md`](results/testabilidade/RESULTADOS-TESTABILIDADE.md)             | Avaliação qualitativa, um avaliador               |

## Variantes

- `baseline` — sem resiliência e sem sidecar;
- `r4j` — Resilience4j no `service-a`;
- `istio` — VirtualService e DestinationRule, com sidecar nos dois serviços;
- `r4j+istio` — as duas camadas juntas (apenas no experimento com falhas).

Dois serviços Spring Boot numa única imagem: o `service-a` (`GET /api/a/{id}`) chama o
`service-b` (`GET /api/b/{id}`), que gasta 5 ms de CPU. Carga constante de 20 req/s com o
k6, dentro de um cluster kind local; 10 repetições de 90 s por variante; teste de hipótese
por Mann-Whitney U unilateral (Istio > Resilience4j), Bonferroni e δ de Cliff.

## Organização do repositório

```
docs/        guia de execução, roteiro de modificabilidade,
             e os parâmetros e hipóteses
scripts/     sem-falhas-rodar.sh   sem_falhas_analisar.py   sem_falhas_sensibilidade.py
             com-falhas-rodar.sh   com_falhas_analisar.py
k8s/         kind-config.yaml, metrics-server/
             sem-falhas/{baseline, r4j, istio, k6}
             com-falhas/{baseline, r4j, istio, r4jistio, k6}
results/     sem-falhas/   RESULTADOS.md, SENSIBILIDADE.md, boxplots e dados por repetição
             com-falhas/   falha-total-100/, falha-parcial-50/, falha-parcial-30/,
                       falha-parcial-10/, COMPARACAO-FALHAS.md, LEIA-ME.md
             modificabilidade/, testabilidade/
services/    projeto Java (Clean Architecture), pom.xml e Dockerfile
```

## Limites e ameaças à validade

- Cluster local (kind, 1 nó, 1 réplica por serviço) — não representa escala de produção.
- Falha sintética (HTTP 503 via abort) — não cobre falhas de rede, lentidão gradual ou falhas parciais.
- Carga constante (20 req/s) — não testa rajadas ou variação de carga.
- Um único avaliador nos experimentos qualitativos (modificabilidade e testabilidade).
- Protocolo de observação, não com participantes humanos — sem randomização de avaliadores.

## Licença

MIT — ver [`LICENSE`](LICENSE).
