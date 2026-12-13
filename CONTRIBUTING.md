# Contribuindo

Obrigado pelo interesse em contribuir. Este guia explica como preparar o ambiente, o que se espera
de um pull request e como o código é organizado.

## Antes de começar

- Mudanças grandes ou de comportamento: abra uma issue antes, com o problema e a proposta.
- Vulnerabilidades: não abra issue; siga a [política de segurança](SECURITY.md).

## Ambiente

Requisitos: Docker e [uv](https://docs.astral.sh/uv/). Uma conta no
[INLABS](https://inlabs.in.gov.br) só é necessária para `radar collect`.

```bash
git clone https://github.com/devrafaelsoares/radar-dou.git
cd radar-dou
docker compose up -d
uv sync
cp .env.example .env
```

O Compose sobe só o Postgres (ParadeDB) em `127.0.0.1:5440`. O `uv sync` instala Python 3.12, as
dependências e o PyTorch só para CPU.

## Testes

Crie uma vez o banco de testes e rode as mesmas verificações do CI:

```bash
docker compose exec db psql -U radar -d radar -c "CREATE DATABASE radar_test"
uv run ruff check . && uv run ruff format --check .
uv run mypy
uv run pytest -q -m "not model"
```

- Os testes de banco usam `TEST_DATABASE_URL` (padrão
  `postgresql://radar:radar@127.0.0.1:5440/radar_test`), apagam o schema `public` a cada teste e
  são pulados quando o Postgres não está no ar.
- Os testes marcados com `model` baixam o modelo de embeddings (cerca de 470 MB). Rode
  `uv run pytest -q` para incluí-los.
- O CI roda em todo push na `main` e em todo pull request, com o mesmo Postgres como serviço, e
  pula os testes `model`.
- Toda mudança de comportamento vem com teste, sem rede: o parser roda sobre XML reais em
  `tests/fixtures/inlabs/`, e o cliente do INLABS usa um `httpx.MockTransport` (veja
  `tests/test_inlabs_client.py`).

## Fluxo de trabalho

1. Branch a partir da `main`.
2. Commits pequenos e coesos.
3. Ruff, mypy e pytest passando.
4. Pull request preenchendo o modelo: o que muda e como foi verificado.

## Mensagens de commit

O projeto segue [Conventional Commits](https://www.conventionalcommits.org/pt-br/), em inglês, com
o módulo como escopo quando couber.

| Tipo | Uso |
| --- | --- |
| `feat` | Comportamento novo |
| `fix` | Correção de bug |
| `docs` | Só documentação |
| `ci` | Workflows e Dependabot |
| `chore` | Ferramentas e estrutura do projeto |

Exemplo do histórico: `feat(indexing): split acts into chunks with BM25 and local embeddings`.

## Convenções de código

- **Ports & Adapters.** `domain/` e `use_cases/` não importam httpx, psycopg nem torch. Uma
  dependência externa nova entra como protocolo em `ports/` e implementação em `adapters/<tecnologia>/`.
- **SQL direto, sem ORM.** Mudança de schema é um arquivo novo numerado em
  `src/radar/adapters/postgres/migrations/` (`003_...sql`). Nunca edite uma migração já aplicada.
- **Comandos repetíveis.** `collect`, `load` e `index` podem rodar de novo sem duplicar nada. Uma
  mudança na carga precisa manter isso (o `content_hash` detecta retificações).
- **Configuração em `Settings`.** Valor que muda entre máquinas vira campo em
  `src/radar/config.py` e linha na tabela de configuração do README; o resto é constante no
  código.
- **Nomes em inglês, textos em português.** Pastas, arquivos e identificadores ficam em inglês; a
  documentação fica em português.
- **mypy estrito.** `strict = true` vale para todo `src/`.
- **INLABS sem atalhos.** Não contorne o firewall do INLABS trocando cabeçalhos; uma seção recusada
  é registrada como falha e as outras seguem.
