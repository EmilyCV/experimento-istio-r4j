# Retry e Circuit Breaker: Istio × Resilience4j

Experimento da monografia de MBA em Engenharia de Software. Compara **retry + circuit
breaker** implementados no **Istio (modo sidecar)** e no **Resilience4j**, usando
características de qualidade da **ISO/IEC 25010**.

Este repositório é um **índice**: reúne quatro frentes de medição, os scripts que as
executam, os manifests do cluster e os resultados já coletados. Para rodar qualquer uma
delas, **comece pelo [docs/guia-execucao.md](docs/guia-execucao.md)**.

## Os experimentos

| Experimento | O que mede (ISO/IEC 25010) | O que responde | Onde |
|---|---|---|---|
| **Experimento sem falhas** | Eficiência de desempenho: latência p50/p95, CPU e memória (sidecar separado da aplicação) | o **custo de ter** a resiliência configurada, sem falha em cena | `scripts/sem-falhas-*`, `k8s/sem-falhas/`, `results/sem-falhas/` |
| **Experimento com falhas** | Confiabilidade: taxa de sucesso e tempo de recuperação durante a falha; e a **multiplicação de tentativas** (diferencial do trabalho) | a resiliência **em ação** sob falha do `service-b`, em quatro taxas | `scripts/com-falhas-*`, `k8s/com-falhas/`, `results/com-falhas/` |
| **Modificabilidade** | Manutenibilidade (modificabilidade): roteiro manual do retry 3→2 | o **esforço e o ciclo** de mudar a config em cada abordagem | `docs/roteiro-modificabilidade.md`, `results/modificabilidade/` |
| **Testabilidade** | Manutenibilidade (testabilidade): registro qualitativo | como se **testa** cada abordagem | `results/testabilidade/` |

> **Perguntas de pesquisa (RQ):** a correspondência resultado → RQ fica em um só lugar,
> **[docs/mapa-monografia.md](docs/mapa-monografia.md)** (marcada `[confirmar]`, porque o
> texto das RQs e a numeração das seções moram na monografia, não no repositório).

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
docs/        guia de execução, parâmetros, hipóteses, roteiro de modificabilidade,
             e o mapa monografia ↔ resultados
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

## Uso rápido

Depois de preparar o cluster (passos do [docs/guia-execucao.md](docs/guia-execucao.md)):

```bash
./scripts/sem-falhas-rodar.sh baseline
./scripts/sem-falhas-rodar.sh r4j
./scripts/sem-falhas-rodar.sh istio
python scripts/sem_falhas_analisar.py
```

O resultado do experimento sem falhas fica em `results/sem-falhas/RESULTADOS.md`. O experimento com falhas é análogo,
com `./scripts/com-falhas-rodar.sh` e `python scripts/com_falhas_analisar.py` — veja o guia e o
`results/com-falhas/LEIA-ME.md` para as quatro taxas e a leitura por regime.

A versão anterior, maior (5 variantes e 7 cenários com falhas), está guardada no branch
`experimento-completo`.
