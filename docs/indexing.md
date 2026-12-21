# Indexação dos atos

Um ato do DOU pode ter uma linha ou dezenas de páginas com tabelas, e os modelos de embedding
leem no máximo 512 tokens. Cortar o ato em pedaços resolve o tamanho, mas cria outro problema: um
trecho como "Art. 3º Fica revogada a Portaria nº 12" não diz de que órgão, de que ato nem de que
dia ele veio, e a busca deixa de achá-lo por esses termos.

**Cada trecho carrega o contexto do seu ato.** Antes de indexar, o Grifo prefixa todo trecho com
um cabeçalho montado a partir dos campos do XML. O cabeçalho entra tanto no índice BM25 quanto no
texto que vira vetor. É o primeiro passo da técnica de Contextual Retrieval. O segundo,
`grifo contextualize`, acrescenta aos trechos de atos longos um contexto escrito por LLM (seção
[Contexto gerado por LLM](#contexto-gerado-por-llm)).

## Fluxo

`grifo index` executa `index_pending`, que tem duas fases.

1. **Seleção.** Busca, em lotes de 500, os atos sem trechos ou cujos trechos foram feitos a partir
   de outra versão (`chunks.act_hash` diferente de `acts.content_hash`). Os dias mais recentes vêm
   primeiro.
2. **Texto.** O parser já gravou em `acts.body` o texto do ato com um parágrafo ou linha de tabela
   por linha, e as células separadas por ` | `.
3. **Fatiamento.** `split_act` junta linhas inteiras até 1500 caracteres (cerca de 400 tokens).
   Regras na seção [Fatiamento](#fatiamento).
4. **Cabeçalho.** `metadata_header` monta o contexto, igual para todos os trechos do ato.
5. **Gravação.** Para cada lote de 500 atos, os trechos antigos são apagados e os novos inseridos
   numa única transação: cada commit cria um segmento no índice `pg_search`, então um commit por
   ato era o gargalo. Os vetores dos trechos antigos somem junto (`ON DELETE CASCADE`).
6. **Embeddings.** Em lotes de `EMBEDDING_BATCH`, busca os trechos sem vetor do modelo atual, mais
   recentes primeiro, e grava um `halfvec` normalizado por trecho. `--max-chunks` interrompe esta
   fase, que é a lenta.

## Fatiamento

| Regra | Por quê |
| --- | --- |
| Junta linhas inteiras até 1500 caracteres | 1500 caracteres mais o cabeçalho cabem nos 512 tokens dos modelos e5. |
| Fecha o trecho mais cedo, depois de meio cheio, quando a linha começa com `Art. `, `CAPÍTULO`, `Seção`, `SEÇÃO`, `TÍTULO` ou `ANEXO` | Mantém artigos e anexos inteiros sempre que possível. |
| Repete a última linha do trecho anterior no seguinte quando ela tem até 300 caracteres | Um inciso não fica separado da frase que o introduz. |
| Corta entre palavras uma linha maior que 1500 caracteres | Tabelas e parágrafos gigantes ainda cabem no modelo. |
| Ato sem corpo vira um trecho só com o título | Todo ato fica buscável. |

### Cabeçalho

Formato, de `metadata_header` em `src/grifo/domain/chunking.py`:

```text
<tipo> — <órgão> — DOU <seção> de <dd/mm/aaaa>. <título>. Ementa: <ementa>
```

`Ementa:` só aparece quando o ato tem ementa; a maioria dos atos de pessoal não tem.

### Cenários de referência

| Cenário | Resultado | Teste |
| --- | --- | --- |
| Ato curto | Um trecho com o corpo inteiro | `test_short_act_is_one_chunk_with_the_whole_body` |
| Ato longo | Vários trechos, sem perder nenhuma linha | `test_long_act_is_split_on_lines_without_losing_any` |
| `Art.` com o trecho meio cheio | Novo trecho começa no artigo | `test_new_article_starts_a_new_chunk_once_the_current_one_is_half_full` |
| Última linha curta | Repetida no início do trecho seguinte | `test_next_chunk_repeats_the_last_short_line_as_overlap` |
| Retificação (XML mudou) | Ato volta para a fila e os trechos são refeitos | `test_act_whose_content_changed_is_pending_again` |

Os testes ficam em `tests/test_chunking.py` e `tests/test_postgres_chunks.py`.

## Índices

| Índice | Sobre | Detalhe |
| --- | --- | --- |
| `chunks_bm25` (`pg_search`) | `context` e `text`, com `stemmer=portuguese` e `ascii_folding=true`; `day`; `section`, `root_organ` e `act_type` como literais | Busca textual e filtros no mesmo índice. |
| `chunk_embeddings_hnsw_<hash>` | `embedding::halfvec(N)` com `halfvec_cosine_ops`, parcial em `model = '<modelo>'` | Um por modelo, criado por `grifo index` com a dimensão do modelo. |
| `chunks_day`, `chunks_newest` | `day` e `(day DESC, id)` | Ordem de processamento e filtros por data. |

O texto que vira vetor é `context`, uma linha em branco e `text`. Para modelos
`intfloat/multilingual-e5*`, o trecho recebe o prefixo `passage: ` e a consulta `query: `, como o
modelo foi treinado.

## Modelo de embeddings

| Configuração | Padrão | Efeito |
| --- | --- | --- |
| `EMBEDDING_MODEL` | `intfloat/multilingual-e5-small` | Modelo do sentence-transformers. Trocar o modelo não apaga os vetores do anterior. |
| `EMBEDDING_DEVICE` | `auto` | `auto` usa CUDA se o PyTorch enxergar uma GPU. Em GPU, o modelo roda em meia precisão. |
| `EMBEDDING_THREADS` | `8` | Threads do PyTorch. Num servidor compartilhado, 8 rende mais que todos os núcleos. |
| `EMBEDDING_BATCH` | `16` | Trechos por lote. |

Medidas num servidor compartilhado de 18 vCPUs, só CPU: o `multilingual-e5-small` gera cerca de 2
trechos por segundo; o `BAAI/bge-m3` fez 0,13 por segundo, lento demais para o acervo.

O fatiamento, antes dos embeddings, gravava um ato por transação. Com os lotes de 500 por
transação, 2.000 atos reais (4.570 trechos) passaram de 9 s para 1,1 s (223 para 1.847 atos por
segundo), num banco de teste vazio. No acervo real (índice com 534 mil trechos), o fatiamento
antigo rodava a cerca de 20 atos por segundo; o novo ainda não foi medido nele.

## Operação

1. Rode `grifo index --max-chunks 1000` para indexar os dias recentes primeiro.
2. Para o acervo inteiro, use `scripts/index-background.sh`, que retoma sozinho depois de erro ou
   reinício.
3. Para trocar de modelo, mude `EMBEDDING_MODEL` e rode `grifo index` de novo: todos os trechos
   ficam pendentes para o novo modelo, e os vetores do anterior continuam na tabela.

## Contexto gerado por LLM

O cabeçalho diz de que ato o trecho veio, mas não o que aquela parte do ato cobre. Num edital de 40
trechos, o trecho com a tabela de vagas não diz que é a tabela de vagas. `grifo contextualize --day
D` pede ao Gemini (`CONTEXTUALIZER_MODEL`) uma ou duas frases por trecho que situem o trecho dentro
do ato. Depois rode `grifo index` para refazer os vetores desses trechos.

1. **Seleção.** Só atos do dia com 2 trechos ou mais e com algum trecho ainda em
   `context_source = 'metadata'`. Atos de um trecho só já são cobertos pelo cabeçalho.
2. **Uma chamada por ato.** O prompt leva o cabeçalho e todos os trechos numerados
   (`<trecho n="1">`), e a resposta é um JSON com um contexto por trecho. O artigo original faz uma
   chamada por trecho com o ato inteiro em cache; medido em 11/12/2026, isso daria cerca de 10
   milhões de tokens por dia, contra 2,6 milhões assim. Atos com mais de 30 trechos vão em janelas
   de 30.
3. **Contagem errada.** Em listas longas de itens quase iguais (registros de agrotóxicos, por
   exemplo), o modelo às vezes devolve um contexto a menos. A janela é então pedida de novo em
   duas metades, até chegar a um trecho; só um trecho sem contexto válido é erro.
4. **Gravação.** Cada ato é gravado assim que chega: o contexto vai depois do cabeçalho
   (`context || '\n' || contexto`), `context_source` vira `'llm'` e os vetores do trecho são
   apagados. Uma falha (orçamento, Gemini fora) guarda o que já foi feito, e rodar de novo continua
   de onde parou.

Custo medido em 11/12/2026: 1.040 atos e 4.171 trechos, cerca de 2,56 milhões de tokens, 2.450
por ato em média. Isso passa do `LLM_DAILY_TOKEN_LIMIT` padrão (2 milhões), que também cobre o
juiz. Para um dia inteiro, suba o limite ou rode em dois dias.

Ganho medido em 11/12/2026, com 10 consultas e o juiz contando quantos dos 10 primeiros atos são
relevantes: precisão@10 de 0,40 para 0,44. Quase todo o ganho veio de uma consulta ("nomeação de
servidores aprovados em concurso", de 4 para 8); as outras nove mudaram em um ato ou nada. Com 10
consultas, a diferença está dentro do ruído do juiz, e não justifica sozinha 2,5 milhões de tokens
por dia. Uma avaliação com pares rotulados (roteiro do README) deve decidir.

## Limitações conhecidas

- A busca que usa estes índices está em [Busca, juiz e interesses](search.md).
- O `pg_search` aplica o stemmer antes de remover acentos: "licitações" e "licitação" viram
  `licit`, mas "licitacoes" vira `licitaco`. Consultas sem acento não acham no BM25 e dependem da
  busca vetorial.
- O ganho do contexto gerado por LLM foi pequeno na única medição (0,40 para 0,44, 10 consultas).
  Só 11/12/2026 tem esse contexto; os outros dias continuam com o cabeçalho
  (`context_source = 'metadata'`).
- `grifo contextualize` ainda não está no `scripts/daily.sh`: um dia custa mais que o orçamento
  diário padrão.
- O PyTorch instalado por `uv sync` é só CPU. Para usar GPU, instale um PyTorch com CUDA.
- Trocar de modelo exige reindexar todos os trechos, o que leva horas num acervo grande.
