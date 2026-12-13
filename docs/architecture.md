# Arquitetura

O Radar DOU é um único processo de linha de comando (`radar`) que conversa com três coisas: o
INLABS, de onde baixa os ZIPs do dia; o disco, onde guarda esses ZIPs; e um Postgres com
`pg_search` e `pgvector`, onde ficam os atos, os trechos e os vetores. O modelo de embeddings roda
dentro do próprio processo, na CPU da máquina (ou na GPU, com um PyTorch com CUDA). Não há
servidor HTTP nem fila.

## Componentes

```mermaid
flowchart LR
    I[INLABS<br/>inlabs.in.gov.br] -->|ZIPs por seção, HTTPS| C
    subgraph host[Máquina local]
        C[CLI radar<br/>Python 3.12] -->|ZIPs| Z[(data/zips/AAAA-MM-DD)]
        Z -->|XML| C
        C <-->|embeddings| M[sentence-transformers<br/>multilingual-e5-small]
    end
    subgraph compose[docker compose]
        DB[(ParadeDB 0.28<br/>Postgres 19 + pg_search + pgvector)]
    end
    C -->|acts, chunks,<br/>chunk_embeddings| DB
    HF[Hugging Face] -.->|download do modelo<br/>na primeira indexação| M
```

| Componente | Responsabilidade | O que acontece se cair |
| --- | --- | --- |
| INLABS | Fonte oficial dos XML do DOU, com login | Cada requisição tenta 4 vezes, com espera de 1, 2 e 4 s. Se uma seção falhar, as outras continuam e `radar collect` sai com código 1. Falha de login para o dia inteiro. |
| `data/zips/` | Cópia local dos ZIPs, um por seção e dia | É a fonte da carga: `radar load` reconstrói a tabela `acts` a partir dela. |
| Postgres (ParadeDB) | Atos, trechos, índice BM25 e índices HNSW | `collect` baixa os ZIPs mas não carrega; `load` e `index` falham. Rode `radar load` depois para recuperar. |
| Modelo de embeddings | Gera um vetor por trecho | Sem rede e sem cache local do modelo, `radar index` falha antes de começar. |

`scripts/index-background.sh` roda `radar index` desacoplado do terminal, com `nice -n 10`, e
repete a cada 60 s depois de um erro. Como a indexação só pega o que falta, recomeçar não refaz
trabalho.

## Organização do código

O código segue Ports & Adapters. Os casos de uso só importam interfaces de `ports/`; httpx, SQL e
o modelo de embeddings ficam só em `adapters/`.

| Pacote | Responsabilidade |
| --- | --- |
| `radar.domain` | `Act`, `Section` e o fatiamento (`split_act`, `metadata_header`). Sem dependências externas. |
| `radar.ports` | Protocolos `DouSource`, `ActRepository`, `ChunkRepository` e `Embedder`. |
| `radar.use_cases` | `collect_day` (baixa e grava ZIPs), `store_zips` (carrega atos), `index_pending` (fatia e gera embeddings). |
| `radar.adapters.inlabs` | `InlabsClient` (login, download, novas tentativas) e `parse_zip` (XML para `Act`). |
| `radar.adapters.postgres` | `PostgresActs`, `PostgresChunks`, conexão e migrações SQL numeradas. |
| `radar.adapters.embeddings` | `LocalEmbedder` sobre sentence-transformers. |
| `radar.cli` | Comandos `collect`, `load` e `index` (Typer). Monta os adaptadores e chama os casos de uso. |
| `radar.config` | `Settings` (pydantic-settings), lido do `.env` ou do ambiente. |

O acesso ao banco é psycopg 3 direto, sem ORM. Todo SQL aqui é específico do Postgres (BM25,
`halfvec`, `COPY`, `ON CONFLICT`), então um ORM só acrescentaria uma dependência.

## Modelo de dados

Derivado de `src/radar/adapters/postgres/migrations/`:

```mermaid
erDiagram
    acts ||--o{ chunks : "fatiado em"
    chunks ||--o{ chunk_embeddings : "um vetor por modelo"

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
        text context_source "metadata"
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
```

- `chunks` copia `day`, `section`, `root_organ` e `act_type` de `acts` para que os filtros rodem
  dentro dos índices, sem `JOIN`.
- `chunk_embeddings` fica separada porque o modelo é uma configuração: dois modelos podem
  conviver para comparação, cada um com seu índice HNSW parcial.
- Apagar um ato apaga seus trechos e vetores (`ON DELETE CASCADE`).
- `schema_migrations` registra quais arquivos de migração já rodaram. Todo comando que usa o
  banco chama `migrate()` antes.

Os ZIPs originais ficam em disco, fora do banco. Como funciona o fatiamento e os índices está em
[Indexação dos atos](indexing.md).
