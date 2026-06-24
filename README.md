# TESO — Интеграция SharePoint (QC App) → PostgreSQL

Слой данных под AI/агентов из `TESO_AI_Architecture_Analysis.md`.
PowerApps (QC App) продолжает писать в **SharePoint** как сейчас — мы ничего не ломаем,
а добавляем **авто-синк в PostgreSQL** (медальон bronze→silver→gold + RAG на pgvector).

## Архитектура

```
PowerApps (QC App)
      │ пишет (как сейчас)
      ▼
SharePoint  ── document libraries: CVCFile, FICFile, HP file, ITPPlans, NCR... ──┐
      │                                                                          │
      │ 1) метаданные/колонки                          2) сами файлы (PDF/фото)  │
      ▼                                                          ▼               │
   Airbyte  ──────────────▶ PostgreSQL                     ingestor (этот repo)  │
 (отдельный деплой)          ├── bronze.*  (авто-таблицы)        │               │
                             ├── silver.*  (чистые, MDM)         ├─▶ MinIO (файлы)│
                             ├── gold.*    (витрины) ──▶ PostgREST API ──▶ агенты/BI/PowerApps
                             └── rag.*     (chunks + pgvector) ◀─┘ текст+embeddings
```

- **Airbyte** — синкает структурированные данные (колонки списков/библиотек). Сам создаёт таблицы в `bronze`.
- **ingestor** (этот репозиторий) — синкает **сами файлы**: кладёт в MinIO, извлекает текст, считает embeddings, пишет в `rag` (pgvector).
- **PostgREST** — read-API над `gold` для агентов/BI/PowerApps.

## Что входит в этот repo

```
integration/
├── docker-compose.yml      # db(pgvector) + minio + postgrest + ingestor
├── .env.example            # скопировать в .env
├── db/init/                # выполняется при первом старте Postgres
│   ├── 00_extensions.sql   # vector, pg_trgm
│   ├── 01_roles.sql        # роли PostgREST
│   ├── 02_schemas.sql      # bronze/silver/gold/rag + enum data_class
│   └── 03_rag.sql          # rag.documents, rag.chunks(vector) + индексы
└── ingestor/               # worker: Graph API → MinIO → текст → pgvector
```

## Запуск (локально / на вашем сервере)

```bash
cd integration
cp .env.example .env
# отредактируйте .env: пароли, Graph (tenant/client/secret), SHAREPOINT_*, EMBEDDINGS_*
docker compose up -d --build
```

Проверка:
- PostgREST API: http://localhost:3000
- MinIO консоль: http://localhost:9001
- Логи синка: `docker compose logs -f ingestor`

> Важно: `AUTHENTICATOR_PASSWORD` в `.env` должен совпадать с паролем в `db/init/01_roles.sql`.

## Настройка доступа к SharePoint (Microsoft Graph)

1. Entra ID → App registrations → New registration.
2. API permissions → Microsoft Graph → **Application** → `Sites.Read.All` (+ `Files.Read.All`) → Grant admin consent.
3. Certificates & secrets → New client secret.
4. Впишите в `.env`: `GRAPH_TENANT_ID`, `GRAPH_CLIENT_ID`, `GRAPH_CLIENT_SECRET`,
   `SHAREPOINT_HOSTNAME` (`tesocorpration.sharepoint.com`), `SHAREPOINT_SITE_PATH` (`/sites/QualityControl`).

## Развёртывание Airbyte (метаданные/колонки)

Airbyte ставится отдельно (он тяжёлый), затем настраивается через UI:

```bash
# официальный установщик
curl -LsfS https://get.airbyte.com | bash -
abctl local install
# UI: http://localhost:8000
```

В UI Airbyte:
- **Source:** «Microsoft SharePoint» → укажите сайт QualityControl и те же Graph-креды.
- **Destination:** «Postgres» → ваш сервер, схема назначения `bronze`.
- **Connection:** выберите library/list, режим **Incremental | Append + Dedup**, расписание.

Airbyte сам создаст таблицы `bronze.<library>` под колонки каждой библиотеки.

## Дальше: silver / gold (ваш SQL)

`bronze` — сырьё. Из него вы строите:
- **silver** — чистые, типизированные, связанные по ключам (единые справочники: проекты, WBS, контрагенты).
- **gold** — витрины под потребителя (напр. `gold.qc_weekly`, `gold.contracts_due`). Их и отдаёт PostgREST.

Это обычные `CREATE VIEW`/`CREATE TABLE` + (опционально) dbt. Добавляются по мере кейсов из реестра.

## RAG-поиск (для AI-агентов)

После синка файлов спросить базу можно так (гибридный поиск):

```sql
-- top-5 чанков по смыслу к вектору запроса :q (1536-dim)
select d.library, d.file_name, c.content
from rag.chunks c
join rag.documents d on d.id = c.document_id
order by c.embedding <=> :q::vector
limit 5;
```

## Governance (классы A/B/C/D)

- Поле `data_class` есть в `rag.documents`; проставляйте по library (напр. финансы/чертежи = A).
- Для **класса A** замените `EMBEDDINGS_BASE_URL` на локальный/приватный endpoint (no-training), не отправляйте такой текст во внешние модели.
- RLS вешайте на витрины `gold` (по `data_class` + роль/допуск из JWT) перед публикацией через PostgREST.

## Сеть и порты

Забор данных из SharePoint — это **исходящие** запросы сервера к Microsoft.
Входящий публичный порт для этого НЕ нужен.

| Что | Порт | Наружу? |
|---|---|---|
| Сервер → login.microsoftonline.com / graph.microsoft.com | исходящий 443 | да (outbound) |
| Сервер → api.openai.com (embeddings, опционально) | исходящий 443 | да (outbound) |
| PostgreSQL | 5432 | нет (привязан к 127.0.0.1) |
| MinIO | 9000/9001 | нет (127.0.0.1) |
| PostgREST API | 3000 | нет; для внешних — через gateway/reverse-proxy TLS |
| Airbyte UI | 8000 | нет (localhost) |

Итог фаервола: открыть только **исходящий 443**; входящие порты не требуются.
Публичный доступ к API (3000) — лишь когда облачный PowerApps/агенты читают витрины,
и тогда через on-premises data gateway или reverse proxy с TLS, а не открытием порта.

## Прод-замечания

- Поменяйте ВСЕ пароли/секреты; `.env` не коммитить (см. `.gitignore` ниже).
- `ingestor` сейчас обходит библиотеки рекурсивно; для тысяч файлов включите Graph **delta**-запросы (точка расширения в `walk_files`).
- Размерность `vector(1536)` в `03_rag.sql` зависит от модели embeddings — синхронизируйте при смене модели.
- Для self-host без публичного API подключайте PowerApps custom connector через **on-premises data gateway**.
```
