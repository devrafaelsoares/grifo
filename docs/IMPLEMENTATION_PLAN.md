# Grifo — plano de implementação

Base: `plano técnico` (validado em 12/12/2026). Este documento diz **o que codar, em que ordem e como saber que terminou**.

**Revisão 13/12/2026:** embeddings e reranker multilíngues, e recuperação segundo o *Contextual Retrieval* da Anthropic (ver seção 2). BM25 de verdade com **ParadeDB** (`pg_search`) e contextualizador com **Gemini**.

**Revisão 21/12/2026** (o que mudou em relação ao texto abaixo, que fica como registro):

| Tema | Plano original | Como ficou | Por quê |
|---|---|---|---|
| Embeddings | `bge-m3` (1024 dims) | `intfloat/multilingual-e5-small` (384 dims) por padrão, modelo configurável (`EMBEDDING_MODEL`) e vetores numa tabela por modelo (`chunk_embeddings`) | `bge-m3` levava ~8 s por trecho na CPU compartilhada; o e5-small indexou os 534 mil trechos em ~3 dias. Em GPU, o `bge-m3` entra sem migração |
| Tamanho dos trechos | ~800 tokens | até 1500 caracteres (~400 tokens) | cabe nos 512 tokens dos modelos e5 com o cabeçalho |
| Reranker | `bge-reranker-v2-m3` | **juiz por LLM** (Gemini Flash-Lite) sobre os candidatos da busca | o juiz também descarta o que não serve e escreve o resumo; o reranker só reordenaria |
| SDK do Gemini | `google-genai` | REST com `httpx` | uma chamada só; evita uma dependência |
| Interesse | frase + filtro estruturado gerado por LLM | só a frase, usada como consulta | resultados já limpos com o juiz; o filtro volta se a avaliação mostrar perda de recall |
| Telegram | dia 10 | adiado | o matcher grava os vereditos; o canal de entrega fica para depois |

Andamento: fase 1 completa (coleta, carga, indexação, busca híbrida, CLI, cron diário); da fase 2,
o juiz, os interesses e o matcher (dias 6–8) estão prontos, com resumo junto do veredito (dia 9).
O teto diário de gasto (dia 6) existe em tokens, com registro de cada chamada em `llm_calls`.
O contextualizador (dia 5) existe como `grifo contextualize`, com uma chamada por ato em vez de
uma por trecho, e ainda fora da rotina diária ([indexing.md](indexing.md)). Falta o canal de
entrega. Detalhes de como a busca
e o juiz funcionam em [search.md](search.md).

## 0. Decisões de partida

| Tema | Decisão | Motivo |
|---|---|---|
| Python | 3.12 via `uv` (a máquina tem 3.10; `uv` ainda não está instalado) | `uv` cuida da versão e do lock |
| Banco | **ParadeDB** (`paradedb/paradedb`, tag fixada, Postgres 19) no `docker compose`: Postgres + `pg_search` 0.28 (BM25) + pgvector na mesma imagem | BM25 real dentro do Postgres, sem um segundo serviço (Elasticsearch/OpenSearch) para manter sincronizado |
| Acesso ao banco | `psycopg` 3 direto + migrações em arquivos `.sql` numerados (`adapters/postgres/migrations/`), aplicadas por `migrate()` | todo o SQL é específico do Postgres (`pg_search`, pgvector, `ON CONFLICT`): um ORM não acrescenta nada. Decidido em 13/12/2026, no lugar de SQLAlchemy + Alembic |
| CLI | `typer` | `grifo collect ...`, `grifo search ...` |
| Config | `pydantic-settings` lendo `.env` | credenciais nunca no código |
| **Embeddings** | **`BAAI/bge-m3`** (multilíngue, 1024 dims, até 8192 tokens, local) | forte em português, custo zero; aceita trechos longos sem truncar |
| **Reranker** | **`BAAI/bge-reranker-v2-m3`** (multilíngue, local, cross-encoder) | é o passo que dá o maior ganho no artigo; roda em CPU sobre ~150 candidatos |
| Contextualizador | **Gemini Flash-Lite** (`gemini-3.5-flash-lite`; alternativa mais barata `gemini-3.1-flash-lite`) via SDK `google-genai`, atrás da porta `Contextualizador`. Modelo no `.env` | modelo rápido e barato para uma tarefa curta e repetitiva; cache implícito sem custo de armazenamento |
| LLM do juiz e do resumo | interface `JuizLLM` / `Resumidor` (Ports & Adapters); adaptador escolhido no `.env` | decisão de fornecedor fica para o item 6.2 do plano técnico |
| Testes | `pytest` + fixtures com XMLs reais do INLABS | parser testado contra dado real |
| Qualidade | `ruff` + `mypy --strict` no `src/` | |

Plano B do embedding, se o `bge-m3` ficar lento demais em CPU: `intfloat/multilingual-e5-large` (1024 dims, mesmo esquema) ou `multilingual-e5-small` (384 dims, exige migração da coluna).

**Nome:** o produto é "Grifo"; `grifo` é o nome do pacote e da CLI.

## 1. Estrutura do repositório

```
farol-dou/
├── pyproject.toml
├── docker-compose.yml          # postgres+pgvector
├── .env.example                # INLABS_EMAIL, INLABS_SENHA, DATABASE_URL, GEMINI_API_KEY, CONTEXTUALIZADOR_MODELO, LLM_*, TELEGRAM_TOKEN
├── alembic/                    # migrações
├── src/grifo/
│   ├── config.py
│   ├── domain/                 # modelos Pydantic: Ato, Trecho, Interesse, Filtro, Julgamento, Alerta
│   ├── ports/                  # interfaces: FonteDOU, RepositorioAtos, Fatiador, Contextualizador,
│   │                           #   Embedder, Reranker, JuizLLM, Resumidor, Canal
│   ├── adapters/
│   │   ├── inlabs/             # cliente HTTP + parser XML
│   │   ├── postgres/           # repositórios + busca híbrida
│   │   ├── chunking/           # divisão estrutural de atos em trechos
│   │   ├── embeddings/         # bge-m3
│   │   ├── rerank/             # bge-reranker-v2-m3
│   │   ├── llm/                # um arquivo por fornecedor (contextualizador, juiz, resumo)
│   │   └── telegram/
│   ├── use_cases/              # collect_day, index_day, search, create_interest, run_matcher, send_alerts
│   ├── cli.py
│   ├── api/                    # FastAPI (fase 3)
│   └── mcp/                    # servidor MCP (fase 3)
├── tests/
│   ├── fixtures/inlabs/        # XMLs reais (o DOU é público)
│   └── ...
├── evaluation/                 # conjunto rotulado + scripts de métrica (fase 3)
└── docs/
```

Regra: `use_cases` só conhece `ports`. Nada de `httpx`, SQL, `sentence-transformers` ou SDK de LLM fora de `adapters`.

## 2. Como a recuperação funciona (Contextual Retrieval)

Referência: [anthropic.com/research/contextual-retrieval](https://www.anthropic.com/research/contextual-retrieval). No teste do artigo, a falha de recuperação (1 − recall@20) caiu 35% com embeddings contextuais, 49% somando BM25 contextual e 67% somando reranking. Esses números valem para os dados de lá; o nosso ganho precisa ser medido (seção 5, fase 3).

### 2.1 Pipeline de indexação (por ato)

```mermaid
flowchart LR
    A[Ato parseado] --> F[Fatiador estrutural]
    F -->|1 trecho| CM[Cabeçalho de metadados]
    F -->|2+ trechos| CL[Contexto gerado pelo LLM<br/>ato inteiro em cache]
    CL --> CM
    CM --> E[Embedding bge-m3<br/>de contexto + trecho]
    CM --> B[Índice BM25 pg_search<br/>contexto + trecho]
    E --> DB[(trechos)]
    B --> DB
```

1. **Fatiamento estrutural.** Trechos de ~400 a 600 tokens com ~50 de sobreposição, cortando nos limites naturais do DOU: `Art.`, `§`, incisos, itens e anexos de edital, linhas de tabela. Limite, tamanho e sobreposição mexem no resultado, então ficam configuráveis e entram na avaliação.
2. **Cabeçalho de metadados (todo trecho, custo zero).** Texto montado a partir do XML: `"{tipo} nº {número} — {órgão completo} — DOU {seção} de {data}. Ementa: {ementa}"`. A maior parte dos atos do DOU é curta e cabe num trecho só: para eles, esse cabeçalho já é o contexto.
3. **Contexto gerado pelo LLM (só atos com 2 ou mais trechos).** Editais, portarias longas e anexos são onde um trecho isolado perde o sentido ("o prazo é de 30 dias" sem dizer de quê). Para cada trecho, o contextualizador recebe o ato inteiro e o trecho, e devolve 50 a 100 tokens situando o trecho.
   - **Prompt adaptado ao DOU**, em português (o artigo recomenda prompts do domínio): pedir órgão, tipo do ato, objeto, número do edital/processo, quem é afetado e a qual seção do ato o trecho pertence, nada além disso.
   - **Cache do Gemini:** usar o **cache implícito** (ligado por padrão do Gemini 2.5 em diante, sem taxa de armazenamento). Para ele funcionar, a requisição começa sempre com o que não muda (instrução do sistema + ato inteiro) e termina com o trecho. As chamadas de um mesmo ato saem em sequência, uma logo após a outra. Conferir o acerto em `response.usage_metadata.cached_content_token_count`.
     - O cache implícito só vale acima de um mínimo de tokens (4.096 nos modelos Flash e Gemini 4; **para Flash-Lite a documentação não diz, medir**). Atos entre ~600 e ~4.000 tokens pagam a entrada cheia em toda chamada; ainda é barato, mas entra na conta.
     - Cache explícito (`client.caches.create` com TTL) fica como opção se a medição mostrar que o implícito falha muito. Ele cobra armazenamento por hora e não existe nos modelos Gemini 4.
   - **Ato muito longo:** se passar do limite configurado (ex.: 80 mil tokens), envia cabeçalho + ementa + uma janela ao redor do trecho, em vez do ato inteiro.
   - **Idempotência:** contexto guardado por `(hash do ato, hash do trecho, versão do prompt)`. Reprocessar o dia não chama o LLM de novo.
   - **Custo:** gravar por chamada, em `chamadas_llm`, tokens de entrada, tokens que vieram do cache e tokens de saída. Avaliar o **Batch mode** (metade do preço, entrega em até 24 h) porque a indexação roda de madrugada; no batch o cache precisa ser o explícito, via `cached_content` em cada pedido.
   - **Preços de referência** (página de preços do Gemini, consultada em 13/12/2026, US$ por milhão de tokens, entrada / entrada em cache / saída): `gemini-3.5-flash-lite` 0,30 / 0,03 / 2,50; `gemini-3.1-flash-lite` 0,25 / 0,025 / 1,50. Conferir na hora de ativar: a tabela muda com frequência.
4. **Embedding contextual:** `bge-m3` sobre `contexto + "\n\n" + trecho`.
5. **BM25 contextual:** índice BM25 do `pg_search` sobre `contexto` e `texto`, com tokenizador em português (`pdb.simple('stemmer=portuguese', 'ascii_folding=true')`, sintaxe validada no banco em 13/12/2026). O radical é extraído **antes** de tirar o acento: "licitações" e "licitação" viram `licit`, mas uma consulta sem acento ("licitacoes") vira `licitaco` e não casa. O DOU é escrito com acento, então o índice fica bom; consultas sem acento dependem da busca vetorial. Os dois campos ficam separados no índice: a consulta soma os dois e o peso de cada um é ajustável (`pdb.boost`), o que também permite desligar o contexto na avaliação sem reindexar.

### 2.2 Pipeline de consulta

1. Top 150 trechos por BM25 (`contexto ||| q OR texto ||| q`, ordenados por `pdb.score(id)`) e top 150 por vetor, com os filtros (data, seção, órgão, tipo). Os campos de filtro também entram no índice BM25, para filtrar dentro dele.
2. Fusão por **RRF** (`peso/(60+rank)`), numa CTE em SQL, como no exemplo de busca híbrida da documentação do ParadeDB. Pesos de cada ramo configuráveis (começar com 1,0 e 1,0).
3. **Reranking:** `bge-reranker-v2-m3` pontua os ~150 trechos fundidos contra a consulta; ficam os 20 melhores.
4. **Agregação por ato:** a nota do ato é a do seu melhor trecho; o trecho vencedor vai junto, para o juiz e para a explicação.
5. Daí em diante (fase 2), o LLM juiz recebe só esses candidatos.

Cada etapa liga e desliga por opção (`--modo texto|vetor|hibrida`, `--contexto nenhum|metadados|llm`, `--rerank/--sem-rerank`). É isso que permite a comparação honesta da avaliação.

## 3. Fase 1 — Coleta e busca (dias 1–4)

### Dia 1 — esqueleto e coletor

1. `uv init`, `pyproject.toml`, `ruff`, `mypy`, `pytest`, `docker-compose.yml`, `.env.example`, `.gitignore` (com `.env` e `data/`).
2. **Cliente INLABS** (`adapters/inlabs/client.py`), seguindo o script oficial `Imprensa-Nacional/inlabs`:
   - login por POST com e-mail e senha → cookie de sessão;
   - download de `AAAA-MM-DD-{DO1,DO2,DO3,DO1E,DO2E,DO3E}.zip` do dia;
   - seção que não existe no dia (edições extras) = resultado vazio, não erro;
   - retry com backoff, timeout, `User-Agent` genérico;
   - ZIPs salvos em `data/zips/AAAA-MM-DD/` para reprocessar sem baixar de novo.
3. **Baixar 2 ou 3 dias reais** e guardar alguns XMLs em `tests/fixtures/`. Conferir os nomes dos campos no XML real antes de escrever o parser (o esperado é um `<article>` com atributos como `id`, `idMateria`, `pubName`, `pubDate`, `artType`, `artCategory`, `pdfPage` e um `<body>` com `Identifica`, `Ementa`, `Titulo`, `Texto` em HTML — **validar**).
4. **Medir o volume:** atos por dia e por seção, e a distribuição de tamanho em tokens. Isso define quantos atos passam do limite de um trecho, ou seja, o custo do contextualizador e o tempo do `bge-m3`.

**Pronto quando:** `grifo collect --day 2026-12-11` baixa os ZIPs e os deixa em disco.

### Dia 2 — parser e banco

5. **Parser** (`adapters/inlabs/parser.py`) com `lxml`: XML → `Ato`
   - campos: `id_inlabs`, `id_materia`, `data`, `secao`, `edicao_extra`, `orgao` (hierarquia completa de `artCategory` + órgão raiz), `tipo` (`artType`), `numero`, `titulo`, `ementa`, `texto` (HTML → texto limpo, preservando quebras de artigo e item para o fatiador), `pagina`, `url`;
   - testes com as fixtures: atos sem ementa, texto com tabelas, edição extra, retificação.
6. **Esquema** (migração Alembic 001):

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_search;

CREATE TABLE atos (
  id            bigserial PRIMARY KEY,
  id_inlabs     text UNIQUE NOT NULL,      -- chave de idempotência
  id_materia    text,
  data          date NOT NULL,
  secao         text NOT NULL,             -- DO1, DO2, DO3
  edicao_extra  boolean NOT NULL DEFAULT false,
  orgao         text NOT NULL,
  orgao_raiz    text NOT NULL,
  tipo          text NOT NULL,
  numero        text,
  titulo        text,
  ementa        text,
  texto         text NOT NULL,
  url           text NOT NULL,
  hash_conteudo text NOT NULL,             -- detecta mudança ao reprocessar
  coletado_em   timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ON atos (data);
CREATE INDEX ON atos (orgao_raiz, tipo);

CREATE TABLE trechos (
  id              bigserial PRIMARY KEY,
  ato_id          bigint NOT NULL REFERENCES atos(id) ON DELETE CASCADE,
  ordem           int NOT NULL,
  texto           text NOT NULL,
  hash_texto      text NOT NULL,
  contexto        text NOT NULL,           -- cabeçalho de metadados (+ contexto do LLM, se houver)
  contexto_fonte  text NOT NULL,           -- 'metadados' | 'llm'
  contexto_modelo text,                    -- modelo + versão do prompt, para reindexar quando mudar
  embedding       vector(1024),
  -- desnormalizado para filtrar sem JOIN na busca
  data            date NOT NULL,
  secao           text NOT NULL,
  orgao_raiz      text NOT NULL,
  tipo            text NOT NULL,
  UNIQUE (ato_id, ordem)
);
CREATE INDEX ON trechos (data);
CREATE INDEX ON trechos USING hnsw (embedding vector_cosine_ops);

-- BM25 (pg_search 0.28: "USING paradedb", sem key_field; a chave é a 1ª coluna)
CREATE INDEX trechos_bm25 ON trechos USING paradedb (
  id,
  (contexto::pdb.simple('stemmer=portuguese', 'ascii_folding=true')),
  (texto::pdb.simple('stemmer=portuguese', 'ascii_folding=true')),
  data, secao, orgao_raiz, tipo
);

CREATE TABLE coletas (            -- log de execução: métricas de tempo do README saem daqui
  id bigserial PRIMARY KEY, data date, secao text, etapa text,   -- 'coleta' | 'indexacao'
  iniciada_em timestamptz, terminada_em timestamptz,
  atos_novos int, atos_atualizados int, trechos int, erro text
);
```

   **Validar no dia 2, contra a versão fixada da imagem:** a combinação de `stemmer` e `ascii_folding` na mesma chamada foi deduzida da documentação (que mostra cada opção sozinha); se a imagem já cria a extensão `vector` sozinha; e o tokenizador que dá melhor resultado em português (`pdb.simple` × `pdb.unicode_words` × `pdb.icu`). Um teste em `tests/` confirma que "licitações" encontra "licitacao".
7. **Gravação idempotente:** `INSERT ... ON CONFLICT (id_inlabs) DO UPDATE ... WHERE atos.hash_conteudo <> EXCLUDED.hash_conteudo`. Ato alterado → trechos apagados e refeitos. Rodar a coleta duas vezes no mesmo dia não duplica nada.

**Pronto quando:** `grifo collect --day yesterday` grava os atos; rodar de novo dá `0 novos`.

### Dia 3 — fatiamento, embeddings e busca híbrida

8. **Fatiador estrutural** + testes com atos reais (portaria curta, edital longo, ato com tabela).
9. **Cabeçalho de metadados** como contexto de todos os trechos (contexto do LLM fica para o dia 5).
10. **Indexação:** `grifo indexar --data ontem` → fatia, monta contexto, gera embeddings com `bge-m3` em lote (só trechos com `embedding IS NULL`). Medir trechos/segundo na CPU desta máquina e registrar em `coletas`.
11. **Busca híbrida** (`adapters/postgres/search.py`): top 150 + top 150, RRF, filtros, agregação por ato.

### Dia 4 — reranker, CLI e validação

12. **Reranker** `bge-reranker-v2-m3` sobre os candidatos fundidos → top 20. Medir latência por consulta.
13. `grifo buscar "concursos de TI" --data ontem [--orgao ...] [--tipo ...] [--modo hibrida] [--contexto metadados] [--sem-rerank] [-n 10]` → tabela com tipo, órgão, título, trecho vencedor e link.
14. Agendamento simples: `cron` (ou timer do systemd) rodando `grifo collect` + `grifo indexar` de manhã e de novo à tarde/noite (edições extras).
15. Teste manual com ~10 consultas variadas; anotar onde a busca erra. Isso já é o embrião do conjunto rotulado.

**Pronto quando:** a CLI devolve atos reais e relevantes de ontem, com metadados como contexto e rerank ligado. **Corte de escopo:** se não estiver pronto no dia 5, nada além disso.

## 4. Fase 2 — Contexto do LLM e alertas (dias 5–10)

| Dia | Entrega |
|---|---|
| 5 | **Contextualizador** (seção 2.1, passo 3): porta + adaptador Gemini (`google-genai`, cache implícito, prompt em português) + adaptador falso para testes. Tabela `chamadas_llm` (modelo, tokens de entrada, de cache e de saída, custo). Medir a taxa de acerto do cache e o custo de um dia inteiro antes de ligar no agendamento. `grifo indexar --contexto llm` reindexa só os atos com 2+ trechos. Comparar à mão 10 consultas com e sem contexto do LLM |
| 6 | Portas `JuizLLM` e `Resumidor` + primeiro adaptador. Teto diário de gasto aplicado a todas as chamadas |
| 7 | **Interesses:** `grifo interesse criar "editais de fomento à pesquisa em IA no Nordeste"` → LLM gera `Filtro` (órgãos, tipos, termos, região, consulta semântica) validado por Pydantic; salvo e editável (`grifo interesse editar`) |
| 8 | **Matcher:** para cada interesse e dia → busca híbrida + rerank com os filtros → top 20 atos → juiz devolve `{relevante: bool, confianca, motivo}` em saída estruturada, recebendo o trecho vencedor **com o contexto marcado como contexto** (o artigo indica que separar contexto e trecho ajuda o modelo). Grava em `julgamentos`; esses registros viram os dados de treino da fase 4 |
| 9 | **Resumo:** 2–3 linhas (o que é, quem é afetado, prazo) + link sempre. Cache por ato: o mesmo ato para dois interesses é resumido uma vez |
| 10 | **Bot do Telegram:** `/start`, `/interesse <frase>`, `/meus`, `/parar`. Tabela `alertas_enviados` com UNIQUE (interesse, ato) para nunca mandar duplicado. Job diário: coletar → indexar → matcher → enviar |

Tabelas novas (migração 002): `usuarios`, `interesses` (frase, filtro JSONB, embedding), `julgamentos`, `resumos`, `alertas_enviados`, `chamadas_llm`, `contextos_cache` (`hash_ato`, `hash_trecho`, `versao_prompt`, `contexto`).

**Pronto quando:** você recebe no Telegram o primeiro alerta real.

## 5. Fase 3 — Vitrine (dias 11–15)

| Dia | Entrega |
|---|---|
| 11 | **Servidor MCP** (SDK oficial em Python): `buscar_atos`, `resumir_ato`, `atos_de_hoje`, reaproveitando os casos de uso |
| 12 | **API + página demo:** `POST /demo {interesse}` → roda o matcher sobre o dia anterior (filtro gerado na hora, sem gravar). Página estática simples. Limite por IP e teto diário de gasto, porque é público e chama LLM |
| 13–14 | **Avaliação:** ferramenta mínima de rotulagem → ~200 pares (interesse, ato) de dias separados dos usados nos ajustes. `evaluation/run.py` mede, para cada configuração abaixo, **1 − recall@20** (mesma métrica do artigo, para comparar), precisão@5, e para o matcher completo precisão, recall, custo/dia e tempo de coleta + indexação |
| 15 | README: o que é, GIF, vídeo de 30 s, tabela de métricas, arquitetura, como rodar com `docker compose up` |

Tabela de ablação do README (uma linha por configuração):

| # | Busca | Contexto | Rerank | Juiz |
|---|---|---|---|---|
| 1 | só texto | nenhum | não | não |
| 2 | só vetor | nenhum | não | não |
| 3 | híbrida | nenhum | não | não |
| 4 | híbrida | metadados | não | não |
| 5 | híbrida | metadados + LLM | não | não |
| 6 | híbrida | metadados + LLM | sim | não |
| 7 | híbrida | metadados + LLM | sim | sim |

A linha 4 × 5 responde se o contexto do LLM paga o próprio custo no DOU. Se não pagar, fica só o cabeçalho de metadados e o README diz isso.

**Pronto quando:** um desconhecido testa em 1 minuto.

## 6. Fase 4 — Fine-tuning (depois)

1. Baixar o histórico dos Dados Abertos (meses que **não** entram no conjunto de teste), indexar com o mesmo pipeline e rodar o juiz para gerar rótulos.
2. Treinar o classificador: começar pelo mais simples (pontuação do reranker + embeddings do `bge-m3` de interesse e trecho → regressão logística) antes de ajustar o próprio `bge-reranker-v2-m3` com os julgamentos.
3. Avaliar **só** no conjunto rotulado à mão. Publicar "X% da qualidade do LLM, Y% menos custo".
4. Adaptador novo `JuizClassificador` atrás da mesma porta; o LLM fica para os casos de baixa confiança.

## 7. Riscos e como tratar

| Risco | Mitigação |
|---|---|
| Formato do XML diferente do esperado | Dia 1 começa baixando dado real; parser escrito contra fixtures |
| INLABS fora do ar ou mudança no login | Retry + alerta para você no Telegram se a coleta falhar; ZIPs em disco para reprocessar |
| `bge-m3` lento na CPU | Medir no dia 3; plano B `multilingual-e5-large`; indexar de madrugada; só trechos novos |
| Custo do contextualizador | Só atos com 2+ trechos; cache implícito do Gemini; cache por hash; Batch mode; teto diário; ablação 4 × 5 decide se fica |
| Modelo do Gemini descontinuado ou com preço novo | Modelo no `.env`; versão do prompt e modelo gravados em cada trecho, para reindexar só o que mudou |
| Sintaxe do `pg_search` muda entre versões | Tag da imagem fixada; SQL do BM25 concentrado em um só módulo do adaptador |
| Licença AGPL-3.0 do `pg_search` | Sem problema para usar como banco num projeto open source; só pesa se um dia alterar o próprio `pg_search` e oferecê-lo como serviço |
| Ato gigante (edital com anexos) | Janela ao redor do trecho em vez do ato inteiro acima do limite de tokens |
| Custo do juiz disparar | Rerank corta para 20 candidatos; teto diário em `chamadas_llm` |
| Página demo abusada | Rate limit, cache do resultado por interesse/dia, teto de gasto |
| Avaliação circular | Conjunto de teste em dias separados, rotulado à mão, versionado e nunca usado em treino ou ajuste |

## 8. O que depende de você antes de começar

1. Conta no INLABS e credenciais no `.env`.
2. Chave da API do Gemini (Google AI Studio) para o contextualizador (dia 5), em `GEMINI_API_KEY` no `.env`. Limite de gasto mensal.
3. Fornecedor do juiz e do resumo (dia 6), se não for o mesmo.
4. ~~Nome final: Radar ou Farol.~~ Decidido: Grifo (o nome Radar DOU já era usado por um produto comercial).
5. Bot no @BotFather (dia 10).
