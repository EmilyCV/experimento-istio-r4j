# Análise de sensibilidade: sem a repetição 1

Gerado por `sem_falhas_sensibilidade.py`. Repete H1, H2 e H3 do `RESULTADOS.md` descartando a repetição 1 de cada variante (9 repetições por variante em vez de 10), para ver se a conclusão depende dela. Os valores com 10 repetições vêm do `RESULTADOS.md`.

Mesmos testes: Mann-Whitney U unilateral (Istio > Resilience4j), α ajustado por Bonferroni = 0,05 / 3 ≈ 0,0167 e δ de Cliff.

| Hipótese | Medida | p (10 rep.) | δ de Cliff (10 rep.) | Significativa (10 rep.) | p (9 rep.) | δ de Cliff (9 rep.) | Significativa (9 rep.) | Conclusão mudou? |
|---|---|---|---|---|---|---|---|---|
| H1 | latência p95 (ms) | 0,0009 | 0,84 | sim | 0,0002 | 1,00 | sim | não |
| H2 | CPU total (milicores) | 0,0128 | 0,60 | sim | 0,0052 | 0,73 | sim | não |
| H3 | memória total (MiB) | 0,9997 | -0,91 | não | 0,9999 | -1,00 | não | não |

**Conclusão:** nenhuma conclusão mudou; H1, H2 e H3 continuam com o mesmo resultado (significativo ou não) sem a repetição 1.
