# Roteiro de modificabilidade

Roteiro manual, sem estatística, para comparar o **impacto de mudar um parâmetro de retry** em cada abordagem. Ele avalia a **modificabilidade**, subcaracterística da **manutenibilidade** na ISO/IEC 25010: o grau em que um produto pode ser modificado de forma eficaz e eficiente, sem introduzir defeitos nem degradar a qualidade existente.

## A tarefa

**Mudar o retry de 3 para 2 tentativas no total**, uma vez em cada abordagem, e confirmar que a mudança está valendo.

| Abordagem | Onde fica o parâmetro | De → para |
|---|---|---|
| Resilience4j | `services/src/main/resources/application-r4j.yaml` | `max-attempts: 3` → `max-attempts: 2` |
| Istio | `k8s/sem-falhas/istio/virtual-service.yaml` | `attempts: 2` → `attempts: 1` |

As duas linhas significam a mesma coisa (ver `PARAMETROS.md`): o Resilience4j conta a primeira tentativa, e o Istio conta só as repetições.

## Regras para execução

- **Pré-requisitos:** o cluster, o metrics-server e o Istio no ar (passos 5.1 a 5.6 do `GUIA.md`). Nenhuma outra variante pode estar rodando.
- Faça a mudança **uma vez em cada abordagem** e anote o que cada uma exigiu na tabela ao final.
- Use `git diff --stat` logo depois da edição, antes de voltar o valor, para contar arquivos e linhas alterados.

---

## Abordagem 1: Resilience4j

**Preparação:**

```bash
kubectl apply -f k8s/sem-falhas/r4j/
```
```bash
kubectl -n r4j rollout status deployment/service-a
```

Confirme que o valor inicial é 3:

```bash
kubectl -n r4j exec deploy/service-b -- wget -qO- http://service-a:8080/actuator/configprops/resilience4j.retry | grep -o '"maxAttempts":[0-9]*' | head -1
```

Deve aparecer `"maxAttempts":3`.

**Passos da mudança:**

1. **Editar** `services/src/main/resources/application-r4j.yaml`: trocar `max-attempts: 3` por `max-attempts: 2` e salvar.
2. **Rodar `git diff --stat`** para registrar arquivos e linhas alterados.
3. **Recompilar o jar:**
   ```bash
   mvn -f services/pom.xml clean package -DskipTests
   ```
4. **Gerar a imagem de novo:**
   ```bash
   docker build -t resilience-service:1.0 services
   ```
5. **Carregar a imagem no kind:**
   ```bash
   kind load docker-image resilience-service:1.0 --name exp-cluster
   ```
6. **Reiniciar o pod do service-a**, para ele subir com a imagem nova:
   ```bash
   kubectl -n r4j rollout restart deployment/service-a
   ```
   ```bash
   kubectl -n r4j rollout status deployment/service-a
   ```
7. **Confirmar pelo Actuator:**
   ```bash
   kubectl -n r4j exec deploy/service-b -- wget -qO- http://service-a:8080/actuator/configprops/resilience4j.retry | grep -o '"maxAttempts":[0-9]*' | head -1
   ```
   Deve aparecer `"maxAttempts":2`.

**Voltar ao original:** repita os passos 1, 3 a 6 com `max-attempts: 3`. Depois remova a variante:

```bash
kubectl delete -f k8s/sem-falhas/r4j/
```

> **Observação para a monografia:** neste experimento, a configuração do Resilience4j fica **dentro do artefato** (o `application-r4j.yaml` vai para o jar). Por isso a mudança exige recompilar, gerar a imagem e reiniciar o pod. O Spring também permitiria sobrescrever o valor no YAML do Kubernetes, por exemplo com a variável `SPRING_APPLICATION_JSON='{"resilience4j":{"retry":{"instances":{"serviceB":{"max-attempts":2}}}}}'`. Assim não seria preciso recompilar, mas o pod ainda precisaria reiniciar. O roteiro usa o caminho em que a configuração mora junto do código, que é o modelo adotado no projeto. Vale citar essa alternativa ao discutir os resultados.

---

## Abordagem 2: Istio

**Preparação:**

```bash
kubectl apply -f k8s/sem-falhas/istio/
```
```bash
kubectl -n istio rollout status deployment/service-a
```
```bash
POD=$(kubectl -n istio get pod -l app=service-a -o jsonpath='{.items[0].metadata.name}')
```

Confirme que o valor inicial é 2:

```bash
istioctl proxy-config route $POD.istio --name 8080 -o json | grep -A25 '"name": "service-b.istio' | grep numRetries
```

Deve aparecer `"numRetries": 2,`.

**Passos da mudança:**

1. **Editar** `k8s/sem-falhas/istio/virtual-service.yaml`: trocar `attempts: 2` por `attempts: 1` e salvar.
2. **Rodar `git diff --stat`** para registrar arquivos e linhas alterados.
3. **Aplicar no cluster:**
   ```bash
   kubectl apply -f k8s/sem-falhas/istio/virtual-service.yaml
   ```
   Deve aparecer `virtualservice.networking.istio.io/service-b configured`.
4. **Confirmar no sidecar do service-a.** O `istiod` envia a nova configuração ao proxy em cerca de 1 s, sem reiniciar nada:
   ```bash
   istioctl proxy-config route $POD.istio --name 8080 -o json | grep -A25 '"name": "service-b.istio' | grep numRetries
   ```
   Deve aparecer `"numRetries": 1,`.

Atenção: use o `grep -A25 '"name": "service-b.istio'` do comando. Sem ele, aparece também um `numRetries: 2` de outra rota, que é o retry padrão do Istio para o próprio service-a (ver `PARAMETROS.md`).

**Voltar ao original:** repita os passos 1 e 3 com `attempts: 2`. Depois remova a variante:

```bash
kubectl delete -f k8s/sem-falhas/istio/
```

---

## Tabela para preencher

Para contar as linhas alteradas, rode `git diff --stat` logo depois da edição, antes de voltar o valor.

| Mudança | Abordagem | Arquivos alterados | Linhas alteradas | Precisou de rebuild da imagem? | Precisou reiniciar o pod? | Aplica com a aplicação rodando? | Alcance da mudança |
|---|---|---|---|---|---|---|---|
| Retry de 3→2 | Resilience4j | | | | | | |
| Retry de 3→2 | Istio | | | | | | |

**Alcance da mudança:** descreva brevemente o que é preciso para a mudança entrar em vigor (ex.: "rebuild + restart do pod" ou "só kubectl apply").

**Resultado esperado**, para conferir o que você anotar:
- **Resilience4j:** 1 arquivo, 1 linha; recompila (Maven + imagem + `kind load`) e reinicia o pod do service-a. A mudança não aplica com a aplicação rodando.
- **Istio:** 1 arquivo, 1 linha; não recompila e não reinicia nada (só `kubectl apply`). A mudança aplica com a aplicação rodando.

## Como relatar

Para cada abordagem, descreva os passos necessários e preencha a tabela de critérios. Isso **não é um teste estatístico**: é uma comparação qualitativa do impacto de cada mudança, ligada à **modificabilidade** da ISO/IEC 25010. A análise compara o que cada abordagem exige em termos de artefatos alterados, ciclo de build e disponibilidade durante a mudança.