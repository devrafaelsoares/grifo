# Radar DOU

[![CI](https://github.com/devrafaelsoares/radar-dou/actions/workflows/ci.yml/badge.svg)](https://github.com/devrafaelsoares/radar-dou/actions/workflows/ci.yml)

O Radar DOU coleta todo dia o Diário Oficial da União, guarda cada ato num Postgres com busca
textual (BM25) e vetorial, e prepara o terreno para avisar a pessoa quando sair algo que bate com
um interesse escrito em linguagem natural ("licitações de software em universidades federais",
"portarias da ANEEL sobre geração distribuída"). Hoje o projeto já baixa as edições do INLABS,
extrai os atos do XML, salva no banco e fatia cada ato em trechos com embeddings gerados
localmente; busca, alertas e integrações estão no roteiro.

## Como funciona

```mermaid
flowchart LR
    I[INLABS<br/>ZIPs do dia] -->|radar collect| Z[(data/zips)]
    Z -->|parser XML| A[(acts)]
    A -->|radar index| F[Fatiador estrutural]
    F --> CM[Cabeçalho de metadados]
    CM --> E[Embedding local<br/>multilingual-e5-small]
    CM --> B[Índice BM25 pg_search<br/>stemmer português]
    E --> DB[(chunks +<br/>chunk_embeddings)]
    B --> DB
```

1. **Coleta** (`radar collect`): entra no INLABS com a sua conta e baixa os ZIPs de cada seção
   (DO1, DO2, DO3 e edições extras) para `data/zips/AAAA-MM-DD/`. Já em seguida carrega os atos
   no banco.
2. **Carga** (`radar load`): lê os XML dos ZIPs já baixados e grava cada ato em `acts`. É
   idempotente: o hash do XML detecta retificações, e reprocessar um dia não duplica nada.
3. **Indexação** (`radar index`): fatia os atos novos ou alterados nos limites naturais do DOU
   (`Art.`, capítulos, seções, anexos, linhas de tabela), prefixa cada trecho com um cabeçalho
   de metadados (tipo, órgão, seção, data, ementa) e gera o embedding na CPU ou GPU. Os trechos
   ficam num índice BM25 do `pg_search` e os vetores (`halfvec`) num índice HNSW por modelo.

O código segue Ports & Adapters: o domínio e os casos de uso não conhecem INLABS, Postgres ou o
modelo de embeddings, que entram como adaptadores.

## Começando

Requisitos: Docker, [uv](https://docs.astral.sh/uv/) e uma conta gratuita no
[INLABS](https://inlabs.in.gov.br).

```bash
docker compose up -d          # Postgres 19 + pg_search + pgvector (ParadeDB) na porta 5440
uv sync                       # Python 3.12 e dependências (PyTorch só CPU)
cp .env.example .env          # preencha INLABS_EMAIL e INLABS_PASSWORD

uv run radar collect --day yesterday   # baixa e carrega o DOU de ontem
uv run radar load                      # (re)carrega todos os ZIPs já baixados
uv run radar index                     # fatia e gera embeddings dos atos pendentes
```

Opções úteis: `radar collect --day 2026-12-01 --section DO1 --section DO3`,
`radar load --day today`, `radar index --max-chunks 1000`. Veja `uv run radar --help`.

A primeira indexação de um acervo grande leva horas. Para rodar desacoplada do terminal:

```bash
scripts/index-background.sh          # inicia; retoma sozinho após erro ou reinício
tail -f data/index.log               # acompanha
kill "$(cat data/index.pid)"         # para
```

## Configuração

Variáveis lidas do `.env` (ou do ambiente):

| Variável | Padrão | Para quê |
| --- | --- | --- |
| `INLABS_EMAIL` / `INLABS_PASSWORD` | vazio | Conta do INLABS (obrigatória para `collect`) |
| `DATABASE_URL` | `postgresql://radar:radar@127.0.0.1:5440/radar` | Conexão com o Postgres |
| `POSTGRES_PASSWORD` / `POSTGRES_PORT` | `radar` / `5440` | Usadas pelo `docker-compose.yml` |
| `DATA_DIR` | `data` | Onde ficam os ZIPs baixados |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-small` | Modelo do sentence-transformers (em GPU, `BAAI/bge-m3`) |
| `EMBEDDING_DEVICE` | `auto` | `auto` usa CUDA se houver GPU; ou `cpu`, `cuda` |
| `EMBEDDING_THREADS` | `8` | Threads do PyTorch (`0` = todos os núcleos) |
| `EMBEDDING_BATCH` | `16` | Trechos por lote de embedding |

`GEMINI_API_KEY`, `CONTEXTUALIZER_MODEL` e `TELEGRAM_TOKEN` já aparecem no `.env.example`, mas
só serão usadas nas fases seguintes.

## Estrutura

```
src/radar/
├── domain/        # Act, Section, fatiamento de atos (sem dependências externas)
├── ports/         # interfaces: fonte do DOU, repositório de atos, indexação
├── use_cases/     # collect_day, store_zips, index_pending
├── adapters/
│   ├── inlabs/        # cliente HTTP e parser do XML
│   ├── postgres/      # repositórios e migrações SQL
│   └── embeddings/    # sentence-transformers local
├── config.py      # Settings (pydantic-settings)
└── cli.py         # comando `radar` (Typer)
tests/             # pytest, com XML reais do INLABS em fixtures/
scripts/           # index-background.sh
docs/              # plano de implementação
```

## Desenvolvimento

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q                  # suíte completa
uv run pytest -q -m "not model"   # sem baixar o modelo de embeddings (~470 MB), como no CI
```

Os testes de banco usam `TEST_DATABASE_URL` (padrão
`postgresql://radar:radar@127.0.0.1:5440/radar_test`; crie o banco `radar_test` uma vez) e são
pulados quando o Postgres não está no ar.

## Status e roteiro

Pronto: coleta no INLABS, parser do XML, armazenamento idempotente, fatiamento estrutural e
embeddings locais com índices BM25 e HNSW.

Planejado: busca híbrida com fusão RRF e reranker, contexto gerado por LLM para atos longos
(Contextual Retrieval), alertas por interesse, bot do Telegram e servidor MCP. Detalhes, decisões
e riscos em [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md).

## Fonte dos dados

Os dados vêm do [INLABS](https://inlabs.in.gov.br), o canal oficial da Imprensa Nacional para
download do DOU em XML, que exige cadastro gratuito. O site in.gov.br não é raspado.

## Licença

[MIT](LICENSE).
