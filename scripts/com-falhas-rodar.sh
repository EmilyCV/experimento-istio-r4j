#!/usr/bin/env bash
#
# scripts/com-falhas-rodar.sh - Experimento com falhas. Executa UMA variante do início ao fim.
#
# Uso:
#   ./scripts/com-falhas-rodar.sh <variante> [repeticoes] [duracao_em_segundos]
#
#   variante    baseline, r4j, istio ou r4jistio
#   repeticoes  número de repetições medidas (padrão: 10)
#   duracao     duração de cada repetição em segundos (padrão: 90)
#
# Perfil de falha PARAMETRIZADO (variáveis de ambiente, com os padrões da 1ª passada):
#   FAILURE_RATE          % de requisições com erro na janela (padrão: 100 = falha total)
#   FAILURE_HTTP_STATUS   código HTTP do erro                 (padrão: 503)
#   FAILURE_DELAY_MS      atraso injetado, em ms              (padrão: 0 = sem atraso)
#   FAILURE_DELAY_PERCENT % de requisições com atraso         (padrão: 0)
# Para uma passada parcial, passe a taxa e a subpasta correspondente, ex.:
#   FAILURE_RATE=30 SUBPASTA=com-falhas/falha-parcial-30 ./scripts/com-falhas-rodar.sh baseline
#
# Janela de falha DENTRO de cada repetição (decisão D2 da Emily), em segundos
# contados a partir do início da carga do k6:
#   JANELA_INICIO   quando a falha liga  (padrão: 20)
#   JANELA_FIM      quando a falha desliga (padrão: 40)
# Ou seja: B saudável 0-20 s, em falha 20-40 s, saudável de novo 40-90 s.
#
# A taxa de carga vem de TAXA (padrão: 20 req/s), igual ao experimento sem falhas.
#
# O que o script grava por repetição em results/com-falhas/falha-total-100/<variante>/:
#   rep<N>.json         resumo agregado do k6 (latência, enviadas, etc.)
#   rep<N>-pontos.txt   uma linha "P <epoch_ms> <status>" por requisição
#   rep<N>-meta.json    épocas reais dos toggles + contador de entradas em B + enviadas
#   execucao.txt        parâmetros usados nesta execução
#
# NÃO coleta CPU/memória (decisão P2): o experimento com falhas mede só sucesso, recuperação e multiplicação.
#
# Pré-requisitos: cluster kind no ar, imagem resilience-service:1.0 carregada,
# metrics-server opcional, e - para istio/r4jistio - o Istio instalado (ver GUIA.md).

set -euo pipefail

# ---------------------------------------------------------------- parâmetros
VARIANTE="${1:-}"
REPETICOES="${2:-10}"
DURACAO_S="${3:-90}"
TAXA="${TAXA:-20}"

AQUECIMENTO_S=30
PAUSA_ENTRE_REPS_S=10

JANELA_INICIO="${JANELA_INICIO:-20}"
JANELA_FIM="${JANELA_FIM:-40}"

FAILURE_RATE="${FAILURE_RATE:-100}"
FAILURE_HTTP_STATUS="${FAILURE_HTTP_STATUS:-503}"
FAILURE_DELAY_MS="${FAILURE_DELAY_MS:-0}"
FAILURE_DELAY_PERCENT="${FAILURE_DELAY_PERCENT:-0}"

# Subpasta sob results/ (padrão: com-falhas/falha-total-100 = falha total). Para uma passada
# parcial, use SUBPASTA=com-falhas/falha-parcial-30 (ou -10, -50), que escreve em
# results/com-falhas/falha-parcial-30/ sem tocar nas outras taxas. Com a variável indefinida,
# o comportamento é a passada de falha total (100%).
SUBPASTA="${SUBPASTA:-com-falhas/falha-total-100}"

RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
NS="com-falhas-$VARIANTE"
DIR_K8S="$RAIZ/k8s/com-falhas/$VARIANTE"
PASTA_RESULTADOS="$RAIZ/results/$SUBPASTA/$VARIANTE"

# ---------------------------------------------------------------- funções
log() { echo "[$(date +%H:%M:%S)] $*"; }
erro() { echo "[$(date +%H:%M:%S)] ERRO: $*" >&2; exit 1; }

# Época atual em milissegundos (portável no Git Bash via Python).
agora_ms() { python -c "import time;print(int(time.time()*1000))"; }

# Chama um endpoint do fault-admin no service-b, por localhost dentro do pod
# (o loopback não passa pelo sidecar do Istio). Ecoa a resposta.
admin() {
  kubectl -n "$NS" exec deploy/service-b -c app -- \
    wget -qO- "http://localhost:8080/$1" 2>/dev/null || true
}

ligar_falha() {
  admin "admin/fault/set?rate=$FAILURE_RATE&status=$FAILURE_HTTP_STATUS&delayMs=$FAILURE_DELAY_MS&delayPercent=$FAILURE_DELAY_PERCENT" >/dev/null
}
desligar_falha() { admin "admin/fault/reset" >/dev/null; }

# Lê o contador de entradas do service-b (campo "entradas" do /admin/count).
ler_entradas() {
  admin "admin/count" | grep -o '"entradas":[0-9]*' | grep -o '[0-9]*$' || echo ""
}

# Remove a variante do cluster. Chamada no fim e também se o script parar no meio.
limpar() {
  if kubectl get namespace "$NS" >/dev/null 2>&1; then
    log "Removendo a variante '$VARIANTE' (namespace $NS)..."
    kubectl delete -f "$DIR_K8S/" --wait=true >/dev/null 2>&1 || true
    log "Variante removida."
  fi
}

# Cria um Job do k6 e espera o pod começar a rodar.
rodar_k6() {
  local nome="$1" rotulo="$2" duracao="$3"
  kubectl delete job "$nome" -n "$NS" --ignore-not-found >/dev/null
  sed -e "s/__NOME__/$nome/" \
      -e "s/__VARIANTE__/$VARIANTE/" \
      -e "s/__ROTULO__/$rotulo/" \
      -e "s/__TAXA__/$TAXA/" \
      -e "s/__DURACAO__/${duracao}s/" \
      "$RAIZ/k8s/com-falhas/k6/job-k6.yaml" | kubectl apply -n "$NS" -f - >/dev/null

  local inicio=$SECONDS fase=""
  while true; do
    fase=$(kubectl get pod -n "$NS" -l job-name="$nome" -o jsonpath='{.items[0].status.phase}' 2>/dev/null || true)
    [[ "$fase" == "Running" || "$fase" == "Succeeded" || "$fase" == "Failed" ]] && break
    (( SECONDS - inicio > 120 )) && erro "o pod do k6 ($nome) não começou em 2 min."
    sleep 1
  done
}

# Espera o Job do k6 terminar e guarda o log em $LOG_K6.
esperar_k6() {
  local nome="$1" duracao="$2"
  local limite=$(( duracao + 180 ))
  local inicio=$SECONDS ok falhou
  while true; do
    ok=$(kubectl get job "$nome" -n "$NS" -o jsonpath='{.status.succeeded}' 2>/dev/null || true)
    falhou=$(kubectl get job "$nome" -n "$NS" -o jsonpath='{.status.failed}' 2>/dev/null || true)
    [[ "$ok" == "1" ]] && break
    [[ -n "$falhou" && "$falhou" != "0" ]] && { kubectl logs -n "$NS" "job/$nome" | tail -20 >&2; erro "o k6 ($nome) falhou (log acima)."; }
    (( SECONDS - inicio > limite )) && erro "o k6 ($nome) passou de ${limite}s sem terminar."
    sleep 2
  done
  LOG_K6="$(kubectl logs -n "$NS" "job/$nome" | tr -d '\r')"
}

# ---------------------------------------------------------------- verificações
case "$VARIANTE" in
  baseline|r4j|istio|r4jistio) ;;
  *) erro "variante inválida: '$VARIANTE'. Use: baseline, r4j, istio ou r4jistio." ;;
esac
[[ "$REPETICOES" =~ ^[0-9]+$ && "$REPETICOES" -ge 1 ]] || erro "repetições deve ser um número >= 1."
[[ "$DURACAO_S" =~ ^[0-9]+$ && "$DURACAO_S" -ge 60 ]] || erro "duração deve ser >= 60 s (a janela vai até ${JANELA_FIM}s)."
(( JANELA_FIM > JANELA_INICIO )) || erro "JANELA_FIM deve ser maior que JANELA_INICIO."
(( DURACAO_S > JANELA_FIM + 5 )) || erro "a duração precisa deixar tempo após a janela para medir a recuperação."

kubectl get nodes >/dev/null 2>&1 || erro "não consegui falar com o cluster (kind). Ver GUIA.md."
if [[ "$VARIANTE" == "istio" || "$VARIANTE" == "r4jistio" ]]; then
  kubectl get deployment istiod -n istio-system >/dev/null 2>&1 || erro "o Istio não está instalado (ver GUIA.md)."
fi

# Uma variante de cada vez: nenhum namespace com-falhas-* pode estar no cluster.
for outra in baseline r4j istio r4jistio; do
  if kubectl get namespace "com-falhas-$outra" >/dev/null 2>&1; then
    erro "a variante '$outra' (namespace com-falhas-$outra) já está no cluster. Remova antes: kubectl delete -f k8s/com-falhas/$outra/"
  fi
done

if [[ -d "$PASTA_RESULTADOS" ]] && [[ -n "$(ls -A "$PASTA_RESULTADOS" 2>/dev/null)" ]]; then
  erro "a pasta $PASTA_RESULTADOS já tem arquivos. Mova ou apague antes de rodar de novo."
fi
mkdir -p "$PASTA_RESULTADOS"

trap limpar EXIT

# ---------------------------------------------------------------- execução
log "=== EXPERIMENTO COM FALHAS | Variante: $VARIANTE | $REPETICOES rep. de ${DURACAO_S}s | $TAXA req/s ==="
log "    Falha: rate=${FAILURE_RATE}% status=${FAILURE_HTTP_STATUS} delayMs=${FAILURE_DELAY_MS} delayPercent=${FAILURE_DELAY_PERCENT}% | janela ${JANELA_INICIO}-${JANELA_FIM}s"

log "1/4 Subindo a variante (kubectl apply -f k8s/com-falhas/$VARIANTE/)..."
kubectl apply -f "$DIR_K8S/" >/dev/null
kubectl apply -n "$NS" -f "$RAIZ/k8s/com-falhas/k6/script-k6.yaml" >/dev/null
log "    Esperando os pods ficarem prontos (o Spring leva ~15 s)..."
kubectl rollout status deployment/service-b -n "$NS" --timeout=300s >/dev/null
kubectl rollout status deployment/service-a -n "$NS" --timeout=300s >/dev/null
kubectl get pods -n "$NS" -o custom-columns='    POD:.metadata.name,CONTAINERS:.spec.containers[*].name'

# Confere que o fault-admin está no ar e começa DESLIGADO.
desligar_falha
log "    fault-admin OK, falha desligada no início: $(admin admin/fault)"

{
  echo "variante=$VARIANTE"
  echo "subpasta=$SUBPASTA"
  echo "repeticoes=$REPETICOES"
  echo "duracao_s=$DURACAO_S"
  echo "taxa_rps=$TAXA"
  echo "aquecimento_s=$AQUECIMENTO_S"
  echo "janela_inicio_s=$JANELA_INICIO"
  echo "janela_fim_s=$JANELA_FIM"
  echo "failure_rate=$FAILURE_RATE"
  echo "failure_http_status=$FAILURE_HTTP_STATUS"
  echo "failure_delay_ms=$FAILURE_DELAY_MS"
  echo "failure_delay_percent=$FAILURE_DELAY_PERCENT"
  echo "inicio=$(date '+%Y-%m-%d %H:%M:%S')"
} > "$PASTA_RESULTADOS/execucao.txt"

log "2/4 Aquecimento de ${AQUECIMENTO_S}s (B saudável, resultado descartado)..."
rodar_k6 k6-aquecimento aquecimento "$AQUECIMENTO_S"
esperar_k6 k6-aquecimento "$AQUECIMENTO_S"
kubectl delete job k6-aquecimento -n "$NS" >/dev/null
log "    Aquecimento concluído."

log "3/4 Repetições medidas (com janela de falha)..."
for (( n = 1; n <= REPETICOES; n++ )); do
  sleep "$PAUSA_ENTRE_REPS_S"
  desligar_falha   # garante B saudável no começo da repetição
  log "    Repetição $n de $REPETICOES (${DURACAO_S}s)..."

  entradas_antes=$(ler_entradas)
  rodar_k6 "k6-rep$n" "rep$n" "$DURACAO_S"
  k6_start_ms=$(agora_ms)

  # Agenda da falha, relativa ao início da carga do k6.
  sleep "$JANELA_INICIO"
  ligar_falha
  fault_on_ms=$(agora_ms)
  entradas_fault_on=$(ler_entradas)   # contador de B no INÍCIO da janela (campo adicional)
  log "    -> falha LIGADA (rate=${FAILURE_RATE}%, status=${FAILURE_HTTP_STATUS})"
  sleep "$(( JANELA_FIM - JANELA_INICIO ))"
  desligar_falha
  fault_off_ms=$(agora_ms)
  entradas_fault_off=$(ler_entradas)  # contador de B no FIM da janela (campo adicional)
  log "    -> falha DESLIGADA (B saudável de novo)"

  esperar_k6 "k6-rep$n" "$DURACAO_S"
  k6_end_ms=$(agora_ms)
  entradas_depois=$(ler_entradas)

  # Resumo agregado do k6.
  echo "$LOG_K6" | sed -n '/===RESUMO-INICIO===/,/===RESUMO-FIM===/p' | sed '1d;$d' > "$PASTA_RESULTADOS/rep$n.json"
  [[ -s "$PASTA_RESULTADOS/rep$n.json" ]] || erro "não encontrei o resumo do k6 na repetição $n."

  # Série temporal: extrai "P <epoch> <status>" de cada linha (robusto a qualquer
  # prefixo de log do k6, caso o --log-format=raw não seja honrado).
  echo "$LOG_K6" | grep -oE 'P [0-9]+ [0-9]+' > "$PASTA_RESULTADOS/rep$n-pontos.txt" || true
  [[ -s "$PASTA_RESULTADOS/rep$n-pontos.txt" ]] || erro "não encontrei a série temporal (linhas P) na repetição $n."

  enviadas=$(grep -o '"requisicoes": *[0-9]*' "$PASTA_RESULTADOS/rep$n.json" | grep -o '[0-9]*$')
  entradas_rep=$(( ${entradas_depois:-0} - ${entradas_antes:-0} ))

  # Metadados da repetição (épocas reais dos toggles + contadores).
  cat > "$PASTA_RESULTADOS/rep$n-meta.json" <<JSON
{
  "variante": "$VARIANTE",
  "repeticao": $n,
  "k6_start_ms": $k6_start_ms,
  "fault_on_ms": $fault_on_ms,
  "fault_off_ms": $fault_off_ms,
  "k6_end_ms": $k6_end_ms,
  "entradas_antes": ${entradas_antes:-0},
  "entradas_depois": ${entradas_depois:-0},
  "entradas_rep": $entradas_rep,
  "enviadas_k6": ${enviadas:-0},
  "entradas_fault_on": ${entradas_fault_on:-0},
  "entradas_fault_off": ${entradas_fault_off:-0}
}
JSON

  kubectl delete job "k6-rep$n" -n "$NS" >/dev/null
  entradas_janela=$(( ${entradas_fault_off:-0} - ${entradas_fault_on:-0} ))
  mult=$(python -c "print(f'{$entradas_rep/${enviadas:-1}:.2f}')" 2>/dev/null || echo "?")
  log "    -> enviadas=${enviadas} | chegadas em B=${entradas_rep} | multiplicação=${mult}x | chegadas na janela=${entradas_janela}"
done

echo "fim=$(date '+%Y-%m-%d %H:%M:%S')" >> "$PASTA_RESULTADOS/execucao.txt"

log "4/4 Removendo a variante..."
limpar
trap - EXIT
log "=== Pronto. Resultados em results/$SUBPASTA/$VARIANTE/ ==="
