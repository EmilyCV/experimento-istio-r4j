"""
sem_falhas_sensibilidade.py - análise de sensibilidade: repete H1, H2 e H3 sem a repetição 1.

Uso (na raiz do projeto):
    python scripts/sem_falhas_sensibilidade.py

Reaproveita a leitura dos dados e as funções estatísticas do sem_falhas_analisar.py, repete os
mesmos testes (Mann-Whitney unilateral Istio > Resilience4j, Bonferroni com α = 0,05 / 3 e δ
de Cliff) descartando a repetição 1 de cada variante (9 repetições por variante) e gera
results/sem-falhas/SENSIBILIDADE.md, comparando com os valores com 10 repetições do RESULTADOS.md.

Não altera o RESULTADOS.md nem nenhum arquivo de dados.
"""

import re
import sys

import numpy as np
from scipy.stats import mannwhitneyu

import sem_falhas_analisar as analise
from sem_falhas_analisar import ALFA_AJUSTADO, HIPOTESES, PASTA, cliffs_delta, fmt, interpretar_delta

REPETICAO_DESCARTADA = 1


def ler_resultados_10():
    """Lê p-valor, δ e significância de H1–H3 da tabela do RESULTADOS.md (10 repetições)."""
    texto = (PASTA / "RESULTADOS.md").read_text(encoding="utf-8")
    valores = {}
    for linha in texto.splitlines():
        if not re.match(r"\| H[123] \|", linha):
            continue
        celulas = [c.strip() for c in linha.strip("|").split("|")]
        valores[celulas[0]] = {
            "p": float(celulas[6].replace(",", ".")),
            "delta": float(celulas[7].replace(",", ".")),
            "signif": celulas[9] == "sim",
        }
    return valores


def testar(dados, coluna):
    """Mesmo teste do sem_falhas_analisar.py: Mann-Whitney unilateral (Istio > r4j) e δ de Cliff."""
    istio = dados.loc[dados.variante == "istio", coluna].values
    r4j = dados.loc[dados.variante == "r4j", coluna].values
    p = mannwhitneyu(istio, r4j, alternative="greater").pvalue
    return p, cliffs_delta(istio, r4j), len(istio), len(r4j)


def main():
    dados = analise.ler_tudo()
    if dados.empty:
        raise SystemExit("Nenhum resultado encontrado em results/sem-falhas/.")
    completos = dados
    reduzidos = dados[dados.repeticao != REPETICAO_DESCARTADA]
    publicados = ler_resultados_10()

    linhas = []
    w = linhas.append
    w("# Análise de sensibilidade: sem a repetição 1\n")
    w("Gerado por `sem_falhas_sensibilidade.py`. Repete H1, H2 e H3 do `RESULTADOS.md` "
      "descartando a repetição 1 de cada variante (9 repetições por variante em vez de 10), "
      "para ver se a conclusão depende dela. Os valores com 10 repetições vêm do "
      "`RESULTADOS.md`.\n")
    w("Mesmos testes: Mann-Whitney U unilateral (Istio > Resilience4j), "
      f"α ajustado por Bonferroni = 0,05 / 3 ≈ {fmt(ALFA_AJUSTADO, 4)} e δ de Cliff.\n")

    w("| Hipótese | Medida | p (10 rep.) | δ de Cliff (10 rep.) | Significativa (10 rep.) "
      "| p (9 rep.) | δ de Cliff (9 rep.) | Significativa (9 rep.) | Conclusão mudou? |")
    w("|---|---|---|---|---|---|---|---|---|")

    resumo = []
    avisos = []
    for codigo, nome, coluna, unidade in HIPOTESES:
        p10 = publicados[codigo]
        p9, d9, n_i, n_r = testar(reduzidos, coluna)
        assert n_i == n_r == 9, f"esperava 9 repetições por variante, obtive {n_i} e {n_r}"
        signif9 = p9 < ALFA_AJUSTADO
        mudou = signif9 != p10["signif"]
        w(f"| {codigo} | {nome} ({unidade}) | {fmt(p10['p'], 4)} | {fmt(p10['delta'], 2)} | "
          f"{'sim' if p10['signif'] else 'não'} | {fmt(p9, 4)} | {fmt(d9, 2)} | "
          f"{'sim' if signif9 else 'não'} | {'**sim**' if mudou else 'não'} |")
        resumo.append((codigo, mudou))

        # Confere se recalcular com os 10 pontos reproduz o RESULTADOS.md.
        p_rec, d_rec, _, _ = testar(completos, coluna)
        if round(p_rec, 4) != p10["p"] or round(d_rec, 2) != p10["delta"]:
            avisos.append(f"{codigo}: o recálculo com 10 repetições (p = {fmt(p_rec, 4)}, "
                          f"δ = {fmt(d_rec, 2)}) não bate com o RESULTADOS.md.")
    w("")

    mudadas = [c for c, m in resumo if m]
    if mudadas:
        w(f"**Conclusão:** a conclusão mudou em {', '.join(mudadas)}.")
    else:
        w("**Conclusão:** nenhuma conclusão mudou; H1, H2 e H3 continuam com o mesmo "
          "resultado (significativo ou não) sem a repetição 1.")
    w("")
    if avisos:
        w("### Avisos\n")
        for a in avisos:
            w(f"- {a}")
        w("")

    (PASTA / "SENSIBILIDADE.md").write_text("\n".join(linhas), encoding="utf-8")
    print("Gerado: results/sem-falhas/SENSIBILIDADE.md")
    for a in avisos:
        print(f"AVISO: {a}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
