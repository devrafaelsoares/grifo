# Arquitetura

O Grifo é um único processo de linha de comando (`grifo`) que conversa com quatro coisas: o
INLABS, de onde baixa os ZIPs do dia; o disco, onde guarda esses ZIPs; um Postgres com
`pg_search` e `pgvector`, onde ficam os atos, os trechos, os vetores, os interesses e os
vereditos; e a API do Gemini, que julga os candidatos da busca. O modelo de embeddings roda dentro
do próprio processo, na CPU da máquina (ou na GPU, com um PyTorch com CUDA). Não há servidor HTTP
nem fila; o cron chama `scripts/daily.sh` uma vez por dia.

## Componentes

```mermaid
flowchart LR
    I[INLABS<br/>inlabs.in.gov.br] -->|ZIPs por seção, HTTPS| C
    subgraph host[Máquina local]
        C[CLI grifo<br/>Python 3.12] -->|ZIPs| Z[(data/zips/AAAA-MM-DD)]
        Z -->|XML| C
        C <-->|embeddings| M[sentence-transformers<br/>multilingual-e5-small]
    end
    subgraph compose[docker compose]
        DB[(ParadeDB 0.28<br/>Postgres 19 + pg_search + pgvector)]
    end
    C -->|acts, chunks, chunk_embeddings,<br/>interests, judgments| DB
    HF[Hugging Face] -.->|download do modelo<br/>na primeira indexação| M
    C -->|interesse + ato, HTTPS| G[Gemini API<br/>juiz]
    CR[cron] -->|scripts/daily.sh| C
```

| Componente | Responsabilidade | O que acontece se cair |
| --- | --- | --- |
| INLABS | Fonte oficial dos XML do DOU, com login | Cada requisição tenta 4 vezes, com espera de 1, 2 e 4 s. Se uma seção falhar, as outras continuam e `grifo collect` sai com código 1. Falha de login para o dia inteiro. |
| `data/zips/` | Cópia local dos ZIPs, um por seção e dia | É a fonte da carga: `grifo load` reconstrói a tabela `acts` a partir dela. |
| Postgres (ParadeDB) | Atos, trechos, índice BM25 e índices HNSW | `collect` baixa os ZIPs mas não carrega; `load` e `index` falham. Rode `grifo load` depois para recuperar. |
| Modelo de embeddings | Gera um vetor por trecho e por consulta | Sem rede e sem cache local do modelo, `grifo index` e `grifo search` falham antes de começar. |
| Gemini API | Julga os candidatos e escreve os resumos | Atingido o teto diário de tokens, nenhuma chamada sai até o dia seguinte. 429 e 5xx têm 4 tentativas. Depois disso, `search --judge` e `match` saem com código 1 e mensagem; os interesses já julgados no `match` ficam gravados, e rodar de novo continua de onde parou. |

`scripts/daily.sh` é a rotina do cron: `collect` de ontem e hoje, `index` e `match` dos dois
dias, com `flock` para nunca rodar duas vezes ao mesmo tempo e log em `data/daily.log`. Uma
coleta que falha (firewall do INLABS, seção não publicada) não impede a indexação nem o matcher.

`scripts/index-background.sh` roda `grifo index` desacoplado do terminal, com `nice -n 10`, e
repete a cada 60 s depois de um erro. Como a indexação só pega o que falta, recomeçar não refaz
trabalho.

## Organização do código

O código segue Ports & Adapters. Os casos de uso só importam interfaces de `ports/`; httpx, SQL e
o modelo de embeddings ficam só em `adapters/`.

| Pacote | Responsabilidade |
| --- | --- |
| `grifo.domain` | `Act`, `Section` e o fatiamento (`split_act`, `metadata_header`). Sem dependências externas. |
| `grifo.ports` | Protocolos `DouSource`, `ActRepository`, `ChunkRepository`, `Embedder`, `ActSearch`, `Judge` e `InterestRepository`, mais os tipos `Hit`, `Verdict`, `Interest` e `Match`. |
| `grifo.use_cases` | `collect_day` (baixa e grava ZIPs), `store_zips` (carrega atos), `index_pending` (fatia e gera embeddings), `search` e `search_and_judge` (busca, com ou sem juiz), `match_day` (julga o dia para cada interesse). |
| `grifo.adapters.inlabs` | `InlabsClient` (login, download, novas tentativas) e `parse_zip` (XML para `Act`). |
| `grifo.adapters.postgres` | `PostgresActs`, `PostgresChunks`, `PostgresSearch` (busca híbrida), `PostgresInterests`, conexão e migrações SQL numeradas. |
| `grifo.adapters.embeddings` | `LocalEmbedder` sobre sentence-transformers. |
| `grifo.adapters.gemini` | `GeminiJudge`: prompt, JSON Schema, novas tentativas. REST com httpx, sem o SDK. |
| `grifo.cli` | Comandos `collect`, `load`, `index`, `search`, `interest` e `match` (Typer). Monta os adaptadores e chama os casos de uso. |
| `grifo.config` | `Settings` (pydantic-settings), lido do `.env` ou do ambiente. |

O acesso ao banco é psycopg 3 direto, sem ORM. Todo SQL aqui é específico do Postgres (BM25,
`halfvec`, `COPY`, `ON CONFLICT`), então um ORM só acrescentaria uma dependência.

## Modelo de dados

Derivado de `src/grifo/adapters/postgres/migrations/`:

```mermaid
erDiagram
    acts ||--o{ chunks : "fatiado em"
    chunks ||--o{ chunk_embeddings : "um vetor por modelo"
    interests ||--o{ judgments : "julgado em"
    llm_calls {
        bigint id PK
        timestamptz at
        text model
        text purpose "judge ou context"
        int input_tokens
        int output_tokens
        int cached_tokens
    }
    acts ||--o{ judgments : "recebe"

    acts {
        bigint id PK
        text inlabs_id UK "chave de idempotência"
        text materia_id
        date day
        text section "DO1, DO2, DO3, DO1E..."
        text organ
        text root_organ
        text act_type
        text title
        text abstract "ementa"
        text body
        text body_html
        int page
        text url
        text content_hash "sha256 do XML"
        timestamptz collected_at
    }
    chunks {
        bigint id PK
        bigint act_id FK
        text act_hash "content_hash no momento do fatiamento"
        int ordinal
        text text
        text context "cabeçalho de metadados"
        text context_source "metadata ou llm"
        date day
        text section
        text root_organ
        text act_type
    }
    chunk_embeddings {
        bigint chunk_id PK, FK
        text model PK
        halfvec embedding
    }
    interests {
        bigint id PK
        text description "a frase da pessoa"
        boolean active
        timestamptz created_at
    }
    judgments {
        bigint interest_id PK, FK
        bigint act_id PK, FK
        date day "dia do ato no DOU"
        int rank "posição na busca"
        real score "nota da fusão RRF"
        boolean relevant
        text reason
        text summary
        text model "modelo do juiz"
        timestamptz judged_at
    }
```

- `chunks` copia `day`, `section`, `root_organ` e `act_type` de `acts` para que os filtros rodem
  dentro dos índices, sem `JOIN`.
- `chunk_embeddings` fica separada porque o modelo é uma configuração: dois modelos podem
  conviver para comparação, cada um com seu índice HNSW parcial.
- Apagar um ato apaga seus trechos, vetores e vereditos (`ON DELETE CASCADE`).
- `judgments` guarda um veredito por par (interesse, ato), relevante ou não. A chave primária é
  o que impede o matcher de pagar o LLM duas vezes pelo mesmo ato.
- `llm_calls` registra cada chamada ao LLM e é a base do teto diário de tokens
  (`LLM_DAILY_TOKEN_LIMIT`) e do relatório `grifo usage`.
- Interesses são desativados, nunca apagados, para os vereditos continuarem como dados de
  avaliação.
- `schema_migrations` registra quais arquivos de migração já rodaram. Todo comando que usa o
  banco chama `migrate()` antes.

Os ZIPs originais ficam em disco, fora do banco. Como funciona o fatiamento e os índices está em
[Indexação dos atos](indexing.md).
