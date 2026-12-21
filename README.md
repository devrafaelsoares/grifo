<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/brand/grifo-horizontal-negativo.svg">
    <img src="assets/brand/grifo-horizontal.svg" alt="Grifo" width="204">
  </picture>
</h1>

<p align="center">
  Coleta e indexa o Diário Oficial da União para busca por interesse, construído com Python 3.12 e Postgres 19 (ParadeDB).
</p>

<p align="center">
  <a href="https://github.com/devrafaelsoares/grifo/actions/workflows/ci.yml"><img src="https://github.com/devrafaelsoares/grifo/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/PostgreSQL-19-4169E1?logo=postgresql&logoColor=white" alt="PostgreSQL 19">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="Licença MIT"></a>
</p>

<p align="center">
  <a href="#início-rápido">Início rápido</a> ·
  <a href="#comandos">Comandos</a> ·
  <a href="docs/indexing.md">Indexação</a> ·
  <a href="docs/search.md">Busca e juiz</a> ·
  <a href="docs/architecture.md">Arquitetura</a> ·
  <a href="docs/brand/README.md">Marca</a> ·
  <a href="CONTRIBUTING.md">Contribuir</a>
</p>

---

## Visão geral

O Grifo baixa todo dia o Diário Oficial da União do INLABS, guarda cada ato num Postgres e
fatia os atos em trechos com índice textual (BM25) e vetorial (embeddings gerados localmente).
Para cada interesse cadastrado, busca os atos do dia e pede a um LLM (Gemini) que decida quais
servem e explique cada um em português simples. Falta o canal de entrega dos alertas.

O objetivo é avisar a pessoa quando sair um ato que bate com um interesse escrito em linguagem
natural, como "licitações de software em universidades federais" ou "portarias da ANEEL sobre
geração distribuída", sem depender de palavras-chave exatas e sem raspar o site in.gov.br.

## Destaques

- **Cada trecho carrega o contexto do ato.** Tipo, órgão, seção, data, título e ementa entram no
  índice BM25 e no embedding de todos os trechos. Veja [Indexação dos atos](docs/indexing.md).
- **Fatiamento nos limites do DOU.** Trechos de até 1500 caracteres, fechados em `Art.`,
  capítulos, seções e anexos, sem cortar linhas de tabela.
- **Carga repetível.** O hash do XML detecta retificações: rodar de novo atualiza o que mudou e não
  duplica nada. Cada ZIP entra com um `COPY` e um único upsert.
- **Busca textual em português.** Índice `pg_search` com stemmer português, mais filtros por dia,
  seção, órgão e tipo dentro do mesmo índice.
- **Embeddings locais, um índice por modelo.** Vetores `halfvec` com índice HNSW parcial por
  modelo, então dois modelos convivem para comparação.
- **Busca híbrida.** BM25 e vetores combinados por Reciprocal Rank Fusion, com filtro de data
  dentro dos dois índices. Veja [Busca, juiz e interesses](docs/search.md).
- **Juiz por LLM.** O Gemini lê o ato inteiro, descarta o que só cita o assunto de passagem e
  resume em até 3 frases o que muda para a pessoa. Saída em JSON Schema, temperatura 0.
- **Teto diário de gasto.** Toda chamada ao LLM fica registrada com os tokens que o Gemini
  informa; atingido o teto do dia, o juiz para antes de chamar a API.
- **Interesses com memória.** Cada veredito fica gravado, relevante ou não: rodar de novo não paga
  o LLM duas vezes, e os vereditos viram dados de avaliação.
- **Coleta tolerante a falhas.** Cada requisição ao INLABS tenta 4 vezes; uma seção com erro não
  impede as outras.
- **Ports & Adapters.** Domínio e casos de uso não conhecem INLABS, Postgres nem o modelo de
  embeddings.

## Início rápido

Requisitos: Docker, [uv](https://docs.astral.sh/uv/) e uma conta gratuita no
[INLABS](https://inlabs.in.gov.br).

```bash
git clone https://github.com/devrafaelsoares/grifo.git
cd grifo
docker compose up -d   # Postgres 19 + pg_search + pgvector (ParadeDB) em 127.0.0.1:5440
uv sync                # Python 3.12 e dependências, com PyTorch só para CPU
cp .env.example .env   # preencha INLABS_EMAIL e INLABS_PASSWORD
```

Baixe e carregue o DOU de ontem. O comando mostra uma linha por seção e o total de atos novos:

```bash
uv run grifo collect --day yesterday
```

Fatie e gere os embeddings dos 1000 trechos mais recentes. Na primeira vez, o modelo
(cerca de 470 MB) é baixado do Hugging Face:

```bash
uv run grifo index --max-chunks 1000
```

Busque, com ou sem o juiz (o juiz pede `GEMINI_API_KEY` no `.env`):

```bash
uv run grifo search "reajuste de tarifa de energia" --since yesterday
uv run grifo search "concursos para professor de universidade federal" --judge
```

Cadastre um interesse e julgue os atos do dia:

```bash
uv run grifo interest add "licitações para compra de computadores e equipamentos de TI"
uv run grifo match --day yesterday
```

Confira o resultado no banco:

```bash
docker compose exec db psql -U grifo -d grifo -c "SELECT section, count(*) FROM acts GROUP BY section"
docker compose exec db psql -U grifo -d grifo -c "SELECT model, count(*) FROM chunk_embeddings GROUP BY model"
```

> [!NOTE]
> Em dezembro de 2026, o firewall do INLABS recusava toda requisição da edição extra da seção 3
> (`DO3E`). Como `collect` baixa todas as seções por padrão, ele termina com código 1 mesmo depois
> de salvar as outras. Para evitar, escolha as seções: `--section DO1 --section DO2 --section DO3`.

> [!WARNING]
> Baixar muitos dias seguidos pode fazer o firewall do INLABS bloquear o IP da máquina: toda
> página responde HTTP 403 "Attack blocked" e `collect` avisa "INLABS firewall blocked this
> machine". Espalhe coletas grandes por vários dias. Se o bloqueio não passar, peça a liberação ao
> atendimento do INLABS informando o Incident Id da página de bloqueio. Não contorne o bloqueio.

## Como funciona

```mermaid
flowchart LR
    I[INLABS<br/>ZIPs do dia] -->|grifo collect| Z[(data/zips)]
    Z -->|parser XML| A[(acts)]
    A -->|grifo index| F[Fatiador estrutural]
    F --> CM[Cabeçalho de metadados]
    CM --> E[Embedding local<br/>multilingual-e5-small]
    CM --> B[Índice BM25 pg_search<br/>stemmer português]
    E --> DB[(chunks +<br/>chunk_embeddings)]
    B --> DB
    DB -->|grifo search / match| H[Busca híbrida<br/>BM25 + vetor, RRF]
    H --> J[Juiz LLM<br/>Gemini]
    J --> V[(judgments)]
```

1. **Coleta** (`grifo collect`): entra no INLABS com a sua conta, baixa os ZIPs de cada seção para
   `data/zips/AAAA-MM-DD/` e já carrega os atos no banco.
2. **Carga** (`grifo load`): lê os XML dos ZIPs já baixados e grava cada ato em `acts`.
3. **Indexação** (`grifo index`): fatia os atos novos ou alterados, prefixa cada trecho com o
   cabeçalho de metadados e gera os embeddings, dos dias mais recentes para os mais antigos.
4. **Busca** (`grifo search`): combina os 50 melhores trechos por palavras e os 50 mais próximos
   por significado e devolve um trecho por ato. Com `--judge`, o Gemini filtra e resume.
5. **Matcher** (`grifo match`): para cada interesse ativo, julga os 20 melhores atos do dia ainda
   sem veredito e grava todos os vereditos em `judgments`.

O passo a passo do fatiamento e dos índices está em [Indexação dos atos](docs/indexing.md); a
busca, o juiz e os interesses, em [Busca, juiz e interesses](docs/search.md).

## Comandos

| Comando | O que faz | Opções |
| --- | --- | --- |
| `grifo collect` | Baixa os ZIPs do dia no INLABS e carrega os atos | `--day` (`today`, `yesterday` ou `AAAA-MM-DD`; padrão `today`), `--section` (repetível: `DO1`, `DO2`, `DO3`, `DO1E`, `DO2E`, `DO3E`; padrão todas) |
| `grifo load` | Carrega no banco os atos dos ZIPs já baixados | `--day` (padrão: todos os dias em `data/zips/`) |
| `grifo index` | Fatia os atos pendentes e gera os embeddings | `--max-chunks` (para depois de N trechos; padrão todos) |
| `grifo contextualize` | Pede ao LLM um contexto para cada trecho dos atos longos do dia; rode `grifo index` depois | `--day` (padrão `today`), `--max-acts` |
| `grifo search CONSULTA` | Busca híbrida nos trechos indexados | `--limit` (padrão 10), `--since` (dia inicial), `--judge` (filtra e resume com o LLM) |
| `grifo interest add FRASE` | Cadastra um interesse | |
| `grifo interest list` | Lista os interesses ativos, com o id | |
| `grifo interest remove ID` | Desativa um interesse; os vereditos ficam | |
| `grifo match` | Julga os atos do dia para cada interesse ativo | `--day` (padrão `today`), `--limit` (candidatos por interesse; padrão 20) |
| `grifo usage` | Chamadas e tokens do LLM por dia, e o teto diário | `--days` (padrão 7) |

As datas seguem o horário de Brasília. Todos os comandos podem rodar de novo sem duplicar dados, e
`uv run grifo --help` lista as opções.

### Rotina diária

`scripts/daily.sh` coleta ontem e hoje, indexa e roda o matcher para os dois dias. Uma seção com
erro não para as outras, duas execuções nunca rodam juntas e o log vai para `data/daily.log`.
Ontem entra de novo para pegar edições extras publicadas depois da execução anterior; os atos já
julgados não voltam ao LLM.

```bash
crontab -e
# 12:00 no fuso da máquina (aqui, CET = 08:00 em Brasília), depois da publicação no INLABS
0 12 * * * /caminho/para/grifo/scripts/daily.sh
```

Para recuperar dias perdidos: `scripts/daily.sh 2026-12-12 2026-12-13`.

### Indexação em segundo plano

A primeira indexação de um acervo grande leva horas. Para rodar desacoplada do terminal:

```bash
scripts/index-background.sh   # inicia; retoma sozinho após erro ou reinício
tail -f data/index.log        # acompanha
kill "$(cat data/index.pid)"  # para
```

## Configuração

Variáveis lidas do `.env` ou do ambiente; o ambiente tem precedência.

| Variável | Padrão | Para que serve |
| --- | --- | --- |
| `INLABS_EMAIL` / `INLABS_PASSWORD` | vazio | Conta do INLABS (obrigatória para `collect`) |
| `DATABASE_URL` | `postgresql://grifo:grifo@127.0.0.1:5440/grifo` | Conexão com o Postgres |
| `POSTGRES_PASSWORD` / `POSTGRES_PORT` | `grifo` / `5440` | Usadas só pelo `docker-compose.yml` |
| `DATA_DIR` | `data` | Onde ficam os ZIPs baixados |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-small` | Modelo do sentence-transformers |
| `EMBEDDING_DEVICE` | `auto` | `auto` usa CUDA se houver GPU; ou `cpu`, `cuda` |
| `EMBEDDING_THREADS` | `8` | Threads do PyTorch (`0` = todos os núcleos) |
| `EMBEDDING_BATCH` | `16` | Trechos por lote de embedding |
| `GEMINI_API_KEY` | vazio | Chave da API do Gemini (obrigatória para `search --judge` e `match`) |
| `JUDGE_MODEL` | `gemini-3.5-flash-lite` | Modelo do juiz |
| `CONTEXTUALIZER_MODEL` | `gemini-3.5-flash-lite` | Modelo que escreve o contexto dos trechos (`grifo contextualize`) |
| `LLM_DAILY_TOKEN_LIMIT` | `2000000` | Teto de tokens (entrada + saída) do LLM por dia, no horário de Brasília; `0` desliga |

`TELEGRAM_TOKEN` já aparece no `.env.example`, mas só será usada numa fase seguinte.

> [!NOTE]
> O `uv sync` instala o PyTorch só para CPU (fixado no `pyproject.toml` para não baixar vários GB
> de bibliotecas CUDA). Com ele, `EMBEDDING_DEVICE=auto` sempre cai na CPU. Para usar GPU e um
> modelo maior como `BAAI/bge-m3`, instale um PyTorch com CUDA.

> [!WARNING]
> A senha `grifo` do banco é só para desenvolvimento. O Compose expõe o Postgres apenas em
> `127.0.0.1`; fora da sua máquina, troque `POSTGRES_PASSWORD` e `DATABASE_URL`.

## Arquitetura

| Pacote | Responsabilidade |
| --- | --- |
| `grifo.domain` | `Act`, `Section` e o fatiamento dos atos, sem dependências externas |
| `grifo.ports` | Interfaces: fonte do DOU, repositórios, indexação, busca, juiz, interesses |
| `grifo.use_cases` | `collect_day`, `store_zips`, `index_pending`, `search`, `search_and_judge`, `match_day` |
| `grifo.adapters.inlabs` | Cliente HTTP e parser do XML |
| `grifo.adapters.postgres` | Repositórios, busca híbrida e migrações SQL |
| `grifo.adapters.embeddings` | sentence-transformers local |
| `grifo.adapters.gemini` | Juiz por LLM na API REST do Gemini |
| `grifo.cli` | Comando `grifo` (Typer) |

Os ZIPs ficam em disco e são a fonte da carga: se o banco for perdido, `grifo load` reconstrói a
tabela `acts`. Componentes, modelo de dados e o que acontece quando cada parte cai estão em
[Arquitetura](docs/architecture.md).

## Desenvolvimento

```bash
docker compose exec db psql -U grifo -d grifo -c "CREATE DATABASE grifo_test"  # uma vez
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q                  # suíte completa
uv run pytest -q -m "not model"   # sem baixar o modelo de embeddings (~470 MB), como no CI
```

Os testes de banco usam `TEST_DATABASE_URL` (padrão
`postgresql://grifo:grifo@127.0.0.1:5440/grifo_test`) e são pulados quando o Postgres não está no
ar. O CI roda lint, mypy e testes em todo push na `main` e em todo pull request.

## Roadmap

- [x] Coleta no INLABS, parser do XML e carga repetível
- [x] Fatiamento estrutural e embeddings locais com índices BM25 e HNSW
- [x] Busca híbrida com fusão RRF
- [x] Juiz por LLM com resumo em português simples (no lugar do reranker)
- [x] Interesses em linguagem natural julgados todo dia
- [x] Contexto gerado por LLM para atos longos (Contextual Retrieval), ainda fora da rotina diária
- [ ] Canal de entrega dos alertas e servidor MCP
- [ ] Avaliação com pares rotulados e juiz mais barato por ajuste fino

Detalhes, decisões e riscos em [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md).

## Fonte dos dados

Os dados vêm do [INLABS](https://inlabs.in.gov.br), o canal oficial da Imprensa Nacional para
download do DOU em XML, que exige cadastro gratuito. O site in.gov.br não é raspado.

## Contribuindo

Veja o [guia de contribuição](CONTRIBUTING.md) para preparar o ambiente, rodar os testes e
abrir um pull request.

## Segurança

Não abra issue pública para vulnerabilidades. Siga a [política de segurança](SECURITY.md).

## Licença

[MIT](LICENSE).
