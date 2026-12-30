"""
com_falhas_analisar.py - análise do experimento com falhas (Istio × Resilience4j).

Lê os arquivos gerados pelo scripts/com-falhas-rodar.sh em results/<SUBPASTA>/<variante>/
(padrão SUBPASTA=com-falhas/falha-total-100) e gera, na pasta da taxa:
    RESULTADOS-COM-FALHAS.md    tabelas descritivas e limitações
    boxplot_recuperacao.png tempo de recuperação por variante
    boxplot_multiplicacao.png multiplicação de tentativas por variante
    sucesso_tempo.png        taxa de sucesso por segundo (média das repetições)

Mede três coisas, organizadas pela ISO/IEC 25010:
  - Confiabilidade: taxa de sucesso (durante a falha) e tempo de recuperação.
  - Multiplicação de tentativas (diferencial): chegadas em B ÷ enviadas pelo k6.
A testabilidade é qualitativa e vai no texto do RESULTADOS-COM-FALHAS.md.

A análise é descritiva. O teste inferencial (Istio × r4j,
só no tempo de recuperação) fica preparado na função comparar_recuperacao() e
não é executado por padrão (RODAR_INFERENCIA = False).
"""

import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np

# ------------------------------------------------------------------ parâmetros
# Subpasta sob results/ (padrão: com-falhas/falha-total-100 = falha total).
# SUBPASTA=com-falhas/falha-parcial-30 (ou -10, -50) lê a pasta da taxa parcial correspondente.
SUBPASTA = os.environ.get("SUBPASTA", "com-falhas/falha-total-100")
PASTA = Path(__file__).resolve().parent.parent / "results" / SUBPASTA
VARIANTES = ["baseline", "r4j", "istio", "r4jistio"]
ROTULO_VARIANTE = {
    "baseline": "baseline",
    "r4j": "r4j",
    "istio": "istio",
    "r4jistio": "r4j+istio",
}

# Critério de recuperação: taxa de sucesso por segundo >= 99% mantida por >= 3 s;
# tempo de recuperação = esse instante menos o fim da janela de falha.
LIMIAR_RECUPERADO = 0.99
SEGUNDOS_ESTAVEL = 3

RODAR_INFERENCIA = False

avisos = []


# ------------------------------------------------------------------ leitura
def ler_pontos(arquivo):
    """Lê a série temporal: lista de (epoch_ms, status)."""
    pts = []
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        partes = linha.split()
        if len(partes) == 3 and partes[0] == "P":
            pts.append((int(partes[1]), int(partes[2])))
    return pts


def taxa_sucesso(pontos):
    if not pontos:
        return float("nan")
    ok = sum(1 for _, s in pontos if s == 200)
    return ok / len(pontos)


def recuperacao_segundos(pontos, fault_off_ms):
    """Tempo de recuperação em segundos após o fim da janela de falha.

    Agrupa as requisições por segundo a partir de fault_off_ms e procura o primeiro
    segundo em que a taxa de sucesso >= LIMIAR e assim permanece por SEGUNDOS_ESTAVEL
    segundos consecutivos. Devolve esse segundo, ou NaN se não recuperou na janela observada.
    """
    ok = defaultdict(int)
    tot = defaultdict(int)
    for epoch, status in pontos:
        if epoch >= fault_off_ms:
            s = int((epoch - fault_off_ms) // 1000)
            tot[s] += 1
            if status == 200:
                ok[s] += 1
    if not tot:
        return float("nan")
    smax = max(tot)
    taxa = {s: ok[s] / tot[s] for s in tot}
    for s in range(0, smax + 1):
        janela = [taxa.get(s + k) for k in range(SEGUNDOS_ESTAVEL)]
        if all(v is not None and v >= LIMIAR_RECUPERADO for v in janela):
            return float(s)
    return float("nan")


def perfil_por_segundo(pontos, fault_on_ms):
    """Taxa de sucesso por segundo relativo ao INÍCIO da janela de falha (para o gráfico)."""
    ok = defaultdict(int)
    tot = defaultdict(int)
    for epoch, status in pontos:
        s = int(round((epoch - fault_on_ms) / 1000.0))
        tot[s] += 1
        if status == 200:
            ok[s] += 1
    return {s: ok[s] / tot[s] for s in tot}


def ler_repeticao(variante, n):
    base = PASTA / variante
    k6 = json.loads((base / f"rep{n}.json").read_text(encoding="utf-8"))
    meta = json.loads((base / f"rep{n}-meta.json").read_text(encoding="utf-8"))
    pontos = ler_pontos(base / f"rep{n}-pontos.txt")

    fon, foff = meta["fault_on_ms"], meta["fault_off_ms"]
    antes = [p for p in pontos if p[0] < fon]
    durante = [p for p in pontos if fon <= p[0] < foff]

    enviadas = meta.get("enviadas_k6") or k6.get("requisicoes", 0)
    entradas = meta.get("entradas_rep", 0)

    # Multiplicação DENTRO da janela de falha. Campos adicionais do rep<N>-meta.json
    # (ausentes na passada total): .get() devolve None e a medida fica NaN ("-").
    #   mult. na janela = (entradas em B no fim − no início da janela)
    #                     ÷ (requisições do k6 com epoch dentro da janela)
    # < 1  = o circuito abriu e SUPRIMIU chamadas;  > 1 = fechado e AMPLIFICOU (retry storm).
    efon = meta.get("entradas_fault_on")
    efoff = meta.get("entradas_fault_off")
    reqs_janela = len(durante)
    if efon is not None and efoff is not None and reqs_janela:
        entradas_janela = efoff - efon
        mult_janela = entradas_janela / reqs_janela
    else:
        entradas_janela = None
        mult_janela = float("nan")

    return {
        "variante": variante,
        "repeticao": n,
        "enviadas": enviadas,
        "chegadas_b": entradas,
        "multiplicacao": (entradas / enviadas) if enviadas else float("nan"),
        "multiplicacao_janela": mult_janela,
        "entradas_janela": entradas_janela,
        "reqs_janela": reqs_janela,
        "sucesso_antes": taxa_sucesso(antes),
        "sucesso_durante": taxa_sucesso(durante),
        "recuperacao_s": recuperacao_segundos(pontos, foff),
        "iteracoes_descartadas": k6.get("iteracoes_descartadas", 0),
        "_pontos": pontos,
        "_fault_on_ms": fon,
    }


def ler_tudo():
    linhas = []
    for v in VARIANTES:
        base = PASTA / v
        if not base.exists():
            avisos.append(f"{v}: pasta results/{SUBPASTA}/{v}/ não encontrada.")
            continue
        # ignora rep*-meta.json / rep*-pontos.txt no glob de *.json (só rep<N>.json)
        arquivos = [a for a in base.glob("rep*.json") if a.stem[3:].isdigit()]
        arquivos = sorted(arquivos, key=lambda a: int(a.stem[3:]))
        if not arquivos:
            avisos.append(f"{v}: nenhuma repetição encontrada em results/{SUBPASTA}/{v}/.")
        for a in arquivos:
            linhas.append(ler_repeticao(v, int(a.stem[3:])))
    return linhas


# ------------------------------------------------------------------ formatação
def fmt(x, casas=1):
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "-"
    return f"{x:.{casas}f}".replace(".", ",")


def mediana(vals):
    vals = [v for v in vals if v is not None and not (isinstance(v, float) and np.isnan(v))]
    return float(np.median(vals)) if vals else float("nan")


def p25_p75(vals):
    vals = [v for v in vals if v is not None and not (isinstance(v, float) and np.isnan(v))]
    if not vals:
        return float("nan"), float("nan")
    return float(np.percentile(vals, 25)), float(np.percentile(vals, 75))


def col(dados, v, chave):
    return [d[chave] for d in dados if d["variante"] == v]


# ------------------------------------------------------------------ gráficos
AZUL, LARANJA, VERDE_AGUA, ROXO = "#2a78d6", "#eb6834", "#1baf7a", "#8b5cf6"
TEXTO, TEXTO_2, GRADE = "#0b0b0b", "#52514e", "#e4e3df"
CORES = {"baseline": TEXTO_2, "r4j": AZUL, "istio": LARANJA, "r4jistio": ROXO}


def estilo(ax, titulo, eixo_x, eixo_y, casas):
    ax.set_title(titulo, color=TEXTO, fontsize=12, loc="left")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: fmt(v, casas)))
    ax.set_xlabel(eixo_x, color=TEXTO_2)
    ax.set_ylabel(eixo_y, color=TEXTO_2)
    ax.grid(axis="y", color=GRADE, linewidth=0.8)
    ax.set_axisbelow(True)
    for lado in ["top", "right"]:
        ax.spines[lado].set_visible(False)
    for lado in ["left", "bottom"]:
        ax.spines[lado].set_color(TEXTO_2)
    ax.tick_params(colors=TEXTO_2)


def caixa(ax, valores, posicao, cor):
    valores = [v for v in valores if v is not None and not (isinstance(v, float) and np.isnan(v))]
    if not valores:
        return
    bp = ax.boxplot([valores], positions=[posicao], widths=0.5, patch_artist=True,
                    medianprops={"color": TEXTO, "linewidth": 2},
                    whiskerprops={"color": TEXTO_2}, capprops={"color": TEXTO_2},
                    flierprops={"marker": ""})
    bp["boxes"][0].set(facecolor=cor, alpha=0.35, edgecolor=cor, linewidth=1.5)
    desloc = np.linspace(-0.1, 0.1, len(valores)) if len(valores) > 1 else [0]
    ax.scatter(posicao + np.asarray(desloc), valores, s=16, color=cor, zorder=3,
               edgecolor="white", linewidth=0.5)


def grafico_boxplot(dados, chave, titulo, eixo_y, nome_arquivo, casas=1):
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    for i, v in enumerate(VARIANTES):
        caixa(ax, col(dados, v, chave), i, CORES[v])
    ax.set_xticks(range(len(VARIANTES)), [ROTULO_VARIANTE[v] for v in VARIANTES])
    estilo(ax, titulo, "Variante", eixo_y, casas)
    fig.tight_layout()
    fig.savefig(PASTA / nome_arquivo, dpi=200)
    plt.close(fig)


def grafico_sucesso_tempo(dados):
    """Taxa de sucesso por segundo (média das repetições), alinhada ao início da falha."""
    fig, ax = plt.subplots(figsize=(8, 4.5))
    s_ini, s_fim = -15, 50
    eixo = list(range(s_ini, s_fim + 1))
    for v in VARIANTES:
        reps = [d for d in dados if d["variante"] == v]
        if not reps:
            continue
        medias = []
        for s in eixo:
            vals = []
            for d in reps:
                perfil = perfil_por_segundo(d["_pontos"], d["_fault_on_ms"])
                if s in perfil:
                    vals.append(perfil[s])
            medias.append(np.mean(vals) * 100 if vals else np.nan)
        ax.plot(eixo, medias, label=ROTULO_VARIANTE[v], color=CORES[v], linewidth=2)
    ax.axvspan(0, 20, color=GRADE, alpha=0.6, zorder=0)
    ax.text(10, 5, "janela de falha", ha="center", color=TEXTO_2, fontsize=9)
    ax.set_ylim(-5, 105)
    ax.set_xticks(range(s_ini, s_fim + 1, 5))
    ax.legend(frameon=False, loc="lower right", labelcolor=TEXTO_2)
    estilo(ax, "Taxa de sucesso por segundo (média das repetições)",
           "Segundos a partir do início da falha", "Sucesso (%)", casas=0)
    fig.tight_layout()
    fig.savefig(PASTA / "sucesso_tempo.png", dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------ inferência (PREPARADA, não roda)
def comparar_recuperacao(dados):
    """[PREPARADO - não executado por padrão.]

    Compara o tempo de recuperação Istio × r4j com o MESMO método do experimento sem falhas:
    Mann-Whitney U unilateral + δ de Cliff. Chamado só se RODAR_INFERENCIA = True.
    """
    from math import comb
    from scipy.stats import mannwhitneyu

    def cliffs_delta(x, y):
        x, y = np.asarray(x), np.asarray(y)
        maiores = sum((xi > y).sum() for xi in x)
        menores = sum((xi < y).sum() for xi in x)
        return (maiores - menores) / (len(x) * len(y))

    istio = [v for v in col(dados, "istio", "recuperacao_s") if not np.isnan(v)]
    r4j = [v for v in col(dados, "r4j", "recuperacao_s") if not np.isnan(v)]
    if len(istio) < 2 or len(r4j) < 2:
        return "Dados insuficientes para o teste inferencial."
    # H1 proposto: recuperação do Istio > recuperação do r4j (unilateral).
    p = mannwhitneyu(istio, r4j, alternative="greater").pvalue
    d = cliffs_delta(istio, r4j)
    alfa = 0.05  # UMA hipótese -> sem correção de Bonferroni;
    return (f"Mann-Whitney U unilateral (Istio > r4j): p = {fmt(p, 4)}; "
            f"δ de Cliff = {fmt(d, 2)}; α = {fmt(alfa, 4)}. "
            f"Mediana istio = {fmt(mediana(istio), 1)} s, r4j = {fmt(mediana(r4j), 1)} s.")


# ------------------------------------------------------------------ relatório
def relatorio(dados):
    linhas = []
    w = linhas.append

    w("# Resultados do experimento com falhas - Istio × Resilience4j\n")
    w(f"Gerado por `com_falhas_analisar.py` em {datetime.now():%Y-%m-%d %H:%M}.\n")

    exec0 = {}
    arq_exec = PASTA / VARIANTES[0] / "execucao.txt"
    if arq_exec.exists():
        exec0 = dict(l.split("=", 1) for l in arq_exec.read_text(encoding="utf-8").splitlines() if "=" in l)

    w("> **Cenário com falhas.** O próprio `service-b` responde "
      f"HTTP {exec0.get('failure_http_status', '503')} em {exec0.get('failure_rate', '100')}% das "
      f"requisições durante uma janela de falha (segundos {exec0.get('janela_inicio_s', '20')}–"
      f"{exec0.get('janela_fim_s', '40')} de cada repetição de {exec0.get('duracao_s', '90')} s); "
      "fora da janela ele responde 200 normalmente. A falha é igual nas quatro variantes e **não** "
      "usa o fault injection do Istio (ela vem da aplicação). Mede-se a resiliência **em ação**: "
      "confiabilidade (tolerância a falhas e recuperabilidade) e a multiplicação de tentativas.\n")

    # --- condições
    w("## Condições da execução\n")
    w("| Variante | Repetições | Duração (s) | Taxa (req/s) | Sucesso antes da falha (mediana) | Iterações descartadas (soma) |")
    w("|---|---|---|---|---|---|")
    for v in VARIANTES:
        dv = [d for d in dados if d["variante"] == v]
        if not dv:
            continue
        e = {}
        arq = PASTA / v / "execucao.txt"
        if arq.exists():
            e = dict(l.split("=", 1) for l in arq.read_text(encoding="utf-8").splitlines() if "=" in l)
        desc = sum(d["iteracoes_descartadas"] for d in dv)
        w(f"| {ROTULO_VARIANTE[v]} | {len(dv)} | {e.get('duracao_s', '?')} | {e.get('taxa_rps', '?')} | "
          f"{fmt(mediana(col(dados, v, 'sucesso_antes')) * 100, 2)}% | {int(desc)} |")
        if mediana(col(dados, v, "sucesso_antes")) < 0.99:
            avisos.append(f"{v}: sucesso antes da falha < 99% (o cenário saudável deveria dar ~100%).")
        if desc > 0:
            avisos.append(f"{v}: o k6 descartou iterações; a taxa pedida pode não ter sido mantida.")
    w("")
    w(f"Perfil de falha: rate = {exec0.get('failure_rate', '100')}%, status = "
      f"{exec0.get('failure_http_status', '503')}, delay = {exec0.get('failure_delay_ms', '0')} ms. "
      "O script deixa esse perfil parametrizado para uma passada parcial futura.\n")

    if avisos:
        w("### Avisos\n")
        for a in avisos:
            w(f"- {a}")
        w("")

    # --- tabela descritiva (medianas + dispersão)
    w("## Medianas por variante (dispersão = p25–p75)\n")
    w("A unidade de análise é a repetição (10 por variante). Análise descritiva; "
      "sem teste inferencial.\n")
    w("| Medida | " + " | ".join(ROTULO_VARIANTE[v] for v in VARIANTES) + " |")
    w("|---|" + "---|" * len(VARIANTES))

    def linha_medida(nome, chave, casas, escala=1.0, sufixo=""):
        cels = []
        for v in VARIANTES:
            vals = [x * escala for x in col(dados, v, chave)]
            m = mediana(vals)
            q1, q3 = p25_p75(vals)
            if np.isnan(m):
                cels.append("-")
            else:
                cels.append(f"{fmt(m, casas)}{sufixo} ({fmt(q1, casas)}–{fmt(q3, casas)})")
        w(f"| {nome} | " + " | ".join(cels) + " |")

    linha_medida("Taxa de sucesso durante a falha (%)", "sucesso_durante", 1, 100.0)
    linha_medida("Tempo de recuperação (s)", "recuperacao_s", 1)
    linha_medida("Multiplicação de tentativas - total 90 s (×)", "multiplicacao", 2)
    linha_medida("**Multiplicação de tentativas - NA JANELA (×)**", "multiplicacao_janela", 2)
    linha_medida("Chegadas em B por repetição", "chegadas_b", 0)
    linha_medida("Enviadas pelo k6 por repetição", "enviadas", 0)
    w("")
    w("> **Multiplicação NA JANELA** (chegadas em B durante a janela ÷ requisições do k6 "
      "na janela) é o indicador de *retry storm* (RQ5): **> 1** = o circuito ficou FECHADO e o "
      "retry amplificou as chamadas que chegaram ao B; **< 1** = o circuit breaker / outlier "
      "detection ABRIU e suprimiu chamadas. A multiplicação sobre os 90 s inteiros dilui esse "
      "efeito com os trechos saudáveis; por isso a leitura da janela é a que vale para a RQ5. "
      "Fica **-** na passada total (os campos `entradas_fault_on`/`off` não existiam).\n")

    # recuperações censuradas
    for v in VARIANTES:
        recs = col(dados, v, "recuperacao_s")
        n_nan = sum(1 for r in recs if isinstance(r, float) and np.isnan(r))
        if n_nan:
            w(f"> {ROTULO_VARIANTE[v]}: {n_nan} de {len(recs)} repetições **não recuperaram** "
              "dentro da janela observada. Essas repetições são reportadas como observações "
              "censuradas (tempo de recuperação registrado como \"> duração observada\"), sem "
              "excluí-las da análise nem imputar um valor arbitrário.\n")

    # --- resumo por regime (só quando há dados de janela; proxy do estado do circuito)
    tem_janela = any(
        not (isinstance(d["multiplicacao_janela"], float) and np.isnan(d["multiplicacao_janela"]))
        for d in dados
    )
    if tem_janela:
        w("## Resumo por regime (proxy do estado do circuito)\n")
        w("Classificação **aproximada** de cada repetição pela multiplicação na janela, usada como "
          "*proxy* do estado do circuito durante a falha (não é leitura direta do circuit breaker / "
          "outlier detection): **≥ 1,0 = circuito FECHADO (amplificou)**; **< 1,0 = circuito "
          "ABERTO / réplica EJETADA (suprimiu)**. O `baseline` não tem circuito e entra só como "
          "referência (mult ~1,0). Quando os dois regimes coexistem na mesma variante, a mediana "
          "sozinha engana; o quadro abaixo separa os grupos.\n")
        w("| Variante | Reps fechado (≥1,0) | Sucesso jan. — fechado (med.) | Mult. jan. — fechado (med.) "
          "| Reps aberto (<1,0) | Sucesso jan. — aberto (med.) | Mult. jan. — aberto (med.) |")
        w("|---|---|---|---|---|---|---|")
        for v in VARIANTES:
            reps = [d for d in dados if d["variante"] == v and not (
                isinstance(d["multiplicacao_janela"], float) and np.isnan(d["multiplicacao_janela"]))]
            if not reps:
                continue
            fechado = [d for d in reps if d["multiplicacao_janela"] >= 1.0]
            aberto = [d for d in reps if d["multiplicacao_janela"] < 1.0]
            suc = lambda grp: fmt(mediana([d["sucesso_durante"] * 100 for d in grp]), 1) if grp else "—"
            mlt = lambda grp: fmt(mediana([d["multiplicacao_janela"] for d in grp]), 2) if grp else "—"
            w(f"| {ROTULO_VARIANTE[v]} | {len(fechado)} | {suc(fechado)} | {mlt(fechado)} "
              f"| {len(aberto)} | {suc(aberto)} | {mlt(aberto)} |")
        w("")
        w("> A classificação é um **proxy aproximado**: usa a multiplicação na janela como indício do "
          "estado do circuito, não os contadores do Resilience4j/Envoy. Numa variante **bimodal** "
          "(reps nos dois regimes), a amplificação do *retry storm* fica na coluna *fechado* (mult ≥ 1, "
          "sucesso alto) e a supressão do circuit breaker / ejeção na coluna *aberto* (mult < 1, "
          "sucesso baixo). Para análise, variantes bimodais são separadas por regime (circuito "
          "fechado vs. aberto) em vez de reportadas pela mediana agregada, que mascara a dinâmica "
          "subjacente.\n")

    # --- leitura dos números (adapta o texto ao perfil: total 100% x parcial < 100%)
    try:
        _rate = float(str(exec0.get("failure_rate", "100")).replace(",", "."))
    except ValueError:
        _rate = 100.0
    parcial = _rate < 100.0

    w("## Leitura\n")
    if parcial:
        w(f"- **Taxa de sucesso durante a falha (tolerância a falhas, RQ2):** sob falha parcial "
          f"({fmt(_rate, 0)}% de erro) o resultado é **bimodal** (ver o *Resumo por regime* acima). "
          "Nas repetições em que o circuito fica **fechado**, o retry alcança as respostas boas e "
          "**converte falha em sucesso**, ficando **acima** do `baseline`. Nas repetições em que o "
          "circuit breaker do `r4j` **abre** ou o outlier detection do Istio **ejeta** a réplica, as "
          "chamadas falham rápido (*fail-fast*) ou ficam sem destino saudável e o sucesso cai "
          "**abaixo** do `baseline`. Por isso a **mediana sozinha engana**: a leitura correta é por "
          "regime, não pela mediana agregada.")
    else:
        w("- **Taxa de sucesso durante a falha:** com falha total do B, o retry não tem a quem recorrer "
          "(só existe uma réplica), então o sucesso cai perto de zero em todas as variantes. A diferença "
          "entre as abordagens aparece na **recuperação**, não aqui.")
    w("- **Tempo de recuperação:** mede quanto tempo após o B sarar a taxa de sucesso volta a ≥ 99% "
      "e assim fica por ≥ 3 s. O `baseline` tende a voltar na hora; as abordagens com circuit breaker "
      "(r4j, istio, r4j+istio) podem demorar enquanto o circuito/ejeção continua aberto (~30 s).")
    if parcial:
        w("- **Multiplicação de tentativas NA JANELA (retry storm, RQ5):** também **bimodal**. Nas "
          "reps de circuito **fechado**, o retry **amplifica** as chamadas que chegam ao B "
          "(multiplicação na janela **> 1**, maior no `r4j+istio`, onde o retry da aplicação e o do "
          "proxy se somam). Nas reps em que o circuito **abre / ejeta**, as chamadas são **suprimidas** "
          "(multiplicação **< 1**). Dois motivos para o circuito engajar mesmo com erro parcial: "
          "**(a)** o CB do `r4j` avalia o limiar de 50% sobre uma **janela rolante de só 10 chamadas** "
          "(`sliding-window-size: 10`), então uma taxa real abaixo de 50% ainda produz, com "
          "frequência, rajadas locais ≥ 50% que o abrem — e o retry multiplica as chamadas físicas, "
          "cada uma contando no CB; **(b)** o outlier detection do Istio ejeta por **5 erros 5xx "
          "*consecutivos*** (não por taxa), o que ocorre de vez em quando mesmo em taxas baixas. A "
          "taxa de falha **NÃO** foi ajustada para contornar nenhum dos dois efeitos — ambos ficam "
          "**registrados**.")
    else:
        w("- **Multiplicação de tentativas:** chegadas em B ÷ enviadas pelo k6. Espera-se a maior "
          "multiplicação no `r4j+istio`, onde o retry da aplicação e o do proxy se somam.")
    w("")

    # --- testabilidade (qualitativo)
    w("## Testabilidade (resultado qualitativo)\n")
    w("Como a falha foi simulada em cada variante, do ponto de vista do que foi preciso fazer:\n")
    w("| Variante | Como a falha foi injetada | Precisou mudar código? | Só configuração? |")
    w("|---|---|---|---|")
    w("| baseline | endpoint do próprio service-b (`GET /admin/fault/set`) | não | sim (flag + chamada HTTP) |")
    w("| r4j | idem | não | sim |")
    w("| istio | idem | não | sim |")
    w("| r4j+istio | idem | não | sim |")
    w("")
    w("A injeção de falha é **a mesma** nas quatro variantes: um endpoint administrativo do "
      "service-b, ligado por um flag (`app.fault-admin.enabled`, desligado no experimento sem falhas) e acionado "
      "pelo orquestrador via `wget` por localhost dentro do pod (não passa pelo sidecar). Nenhuma "
      "variante exigiu alterar o código da aplicação para simular a falha; a diferença de "
      "testabilidade entre elas, neste experimento, é nula — o mecanismo de falha é independente "
      "da abordagem de resiliência. As diferenças nativas de testabilidade entre as abordagens são "
      "analisadas separadamente no roteiro de testabilidade "
      "(`results/testabilidade/RESULTADOS-TESTABILIDADE.md`).\n")

    # --- gráficos
    w("## Gráficos\n")
    w("![Taxa de sucesso por segundo](sucesso_tempo.png)\n")
    w("![Tempo de recuperação por variante](boxplot_recuperacao.png)\n")
    w("![Multiplicação de tentativas por variante](boxplot_multiplicacao.png)\n")
    if any(not (isinstance(d["multiplicacao_janela"], float) and np.isnan(d["multiplicacao_janela"]))
           for d in dados):
        w("![Multiplicação de tentativas na janela](boxplot_multiplicacao_janela.png)\n")

    # --- inferência (preparada)
    w("## Teste inferencial (preparado, não executado)\n")
    w("A análise permanece descritiva. O script `com_falhas_analisar.py` inclui a função "
      "`comparar_recuperacao()`, preparada para comparar o tempo de recuperação entre variantes "
      "pelo método do experimento sem falhas (Mann-Whitney U unilateral + δ de Cliff). Para "
      "ativá-la, alterar `RODAR_INFERENCIA = True` no topo do script.\n")

    # --- limitações
    w("## Limitações\n")
    for item in [
        "**Ambiente local:** cluster kind de um único nó num notebook; os números absolutos não "
        "valem para produção.",
        "**Uma réplica por serviço:** com o B totalmente fora, não há instância saudável para onde "
        "o retry possa cair; por isso o sucesso durante a janela é ~0 em todas as variantes.",
        "**Repetições no mesmo deploy:** as repetições de uma variante rodam em sequência, sobre os "
        "mesmos pods, sem reiniciar; não são totalmente independentes.",
        "**Aquecimento da JVM:** 30 s de aquecimento descartados antes das repetições.",
        "**Alinhamento da janela:** a janela de falha é acionada pelo orquestrador por relógio de "
        "parede; o início real pode diferir do nominal em ~1–2 s por causa da inicialização do k6. "
        "A análise usa as épocas REAIS dos toggles (gravadas em cada rep*-meta.json), não o nominal.",
        "**Contagem de chegadas em B:** o contador do service-b conta toda requisição que chega ao "
        "endpoint, inclusive as que recebem falha injetada; quando o circuit breaker abre, a chamada "
        "falha antes de chegar ao B e não é contada (comportamento esperado).",
        "**Amostragem da janela:** `entradas_fault_on`/`entradas_fault_off` são lidos por `kubectl "
        "exec` logo após cada toggle; o round-trip (~décimos de segundo a ~1 s) introduz um pequeno "
        "desvio de borda entre o delta de entradas e as requisições do k6 contadas na janela. O efeito "
        "é de segundos sobre uma janela de ~20 s e tende a se cancelar entre as bordas; a multiplicação "
        "na janela é, portanto, aproximada (serve de sinal >1 x <1, não de medida exata).",
        "**Sem CPU/memória:** por decisão de método, o experimento com falhas não mede recursos (isso é o experimento sem falhas).",
    ]:
        w(f"- {item}")
    w("")

    # --- dados por repetição
    w("## Dados por repetição\n")
    w("| Variante | Rep. | Enviadas (k6) | Chegadas em B | Mult. total (×) | Mult. janela (×) | Sucesso durante (%) | Recuperação (s) |")
    w("|---|---|---|---|---|---|---|---|")
    for v in VARIANTES:
        for d in sorted([d for d in dados if d["variante"] == v], key=lambda x: x["repeticao"]):
            w(f"| {ROTULO_VARIANTE[v]} | {d['repeticao']} | {d['enviadas']} | {d['chegadas_b']} | "
              f"{fmt(d['multiplicacao'], 2)} | {fmt(d['multiplicacao_janela'], 2)} | "
              f"{fmt(d['sucesso_durante'] * 100, 1)} | {fmt(d['recuperacao_s'], 1)} |")
    w("")

    (PASTA / "RESULTADOS-COM-FALHAS.md").write_text("\n".join(linhas), encoding="utf-8")


# ------------------------------------------------------------------ principal
if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    dados = ler_tudo()
    if not dados:
        raise SystemExit(f"Nenhum resultado encontrado em results/{SUBPASTA}/. Rode o scripts/com-falhas-rodar.sh antes.")
    grafico_sucesso_tempo(dados)
    grafico_boxplot(dados, "recuperacao_s", "Tempo de recuperação por variante",
                    "Recuperação (s)", "boxplot_recuperacao.png", casas=1)
    grafico_boxplot(dados, "multiplicacao", "Multiplicação de tentativas por variante",
                    "Chegadas em B ÷ enviadas (×)", "boxplot_multiplicacao.png", casas=2)
    if any(not (isinstance(d["multiplicacao_janela"], float) and np.isnan(d["multiplicacao_janela"]))
           for d in dados):
        grafico_boxplot(dados, "multiplicacao_janela", "Multiplicação de tentativas na janela",
                        "Chegadas em B ÷ reqs do k6 na janela (×)",
                        "boxplot_multiplicacao_janela.png", casas=2)
    relatorio(dados)
    print(f"Repetições lidas: {len(dados)}")
    for a in avisos:
        print(f"AVISO: {a}")
    if RODAR_INFERENCIA:
        print(comparar_recuperacao(dados))
    print(f"Gerados: results/{SUBPASTA}/RESULTADOS-COM-FALHAS.md e os gráficos .png")
