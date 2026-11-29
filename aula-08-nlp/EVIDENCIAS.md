# Evidências da Aula 08

`python -m pytest -q` passou nos 15 testes.

Executei o pipeline nas quatro linhas de `data/sample_tweets.txt`. Usei `a`, `o`, `e`, `foi` e `de` como stopwords. O léxico positivo tem `otimo`, `adorei`, `rapido` e `bom`. O negativo tem `pessimo` e `chata`. A pontuação usa os tokens antes do stemming.

| Trecho da amostra | Exemplo de token ou radical | Pontuação |
| --- | --- | ---: |
| Este filme foi otimo | `otimo` | 2 |
| Que produto pessimo | `recomendo` → `recom` | -1 |
| O atendimento foi rapido | `rapido` | 2 |
| Chuva chata cancelando | `cancelando` → `cancel` | -1 |
