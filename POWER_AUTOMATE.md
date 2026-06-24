# Простая интеграция: SharePoint → PostgreSQL через Power Automate

Без Entra app registration и admin consent. Power Automate ходит в SharePoint
под вашим обычным логином. Подходит, чтобы быстро увидеть данные в Postgres.

```
SharePoint (library)  ──[flow: создан/изменён]──▶  PostgreSQL: bronze.sp_documents
```

## Шаг 0. Создать таблицу в Postgres

Если БД уже запущена (том создан раньше) — файл `db/init/04_*.sql` сам не применится.
Примените вручную:

```bash
# если Postgres в docker-compose из этого repo:
docker compose exec -T db psql -U postgres -d teso < db/init/04_bronze_sp_documents.sql

# или к своему серверу:
psql "postgres://USER:PASS@HOST:5432/teso" -f db/init/04_bronze_sp_documents.sql
```

## Шаг 1. On-premises data gateway (один раз)

Так как Postgres self-hosted, облачному Power Automate нужен мост:

1. Скачайте «On-premises data gateway» (standard mode), установите на машину, которая видит ваш Postgres.
2. Войдите рабочим аккаунтом, дайте gateway имя.
3. В Power Platform этот gateway появится при создании подключения к PostgreSQL.

(Если Postgres доступен по публичному TLS-адресу — gateway можно не ставить.)

## Шаг 2. Создать flow

1. **Power Automate → Create → Automated cloud flow.**
2. Триггер: **When a file is created or modified (properties only)** (SharePoint).
3. Site Address: сайт **QualityControl**; Library Name: напр. **ITPPlans** (начните с одной).

## Шаг 3. Действие записи в Postgres

Добавьте действие **PostgreSQL → Insert row**:
- Connection: ваш сервер через установленный gateway (host/db/user/pass).
- Table: **bronze.sp_documents**.
- Заполните поля из Dynamic content триггера:

| Колонка таблицы | Dynamic content (примерно) |
|---|---|
| `sp_item_id` | Identifier / ID |
| `library` | впишите текст, напр. `ITPPlans` |
| `file_name` | Name / FilenameWithExtension |
| `file_path` | Path / FullPath |
| `web_url` | Link to item |
| `content_type` | Content Type |
| `size_bytes` | Size |
| `created_at` | Created |
| `created_by` | Created By Email |
| `modified_at` | Modified |
| `modified_by` | Modified By Email |

`id` и `synced_at` не трогайте — заполнятся сами.

4. **Save.** Готово — при добавлении/изменении файла строка появится в Postgres.

## Шаг 4. Проверка

```sql
select library, file_name, modified_at, synced_at
from bronze.sp_documents
order by synced_at desc
limit 20;

-- последняя версия каждого файла (без дублей от правок):
select * from silver.sp_documents_latest;
```

## Дальше

- Чтобы покрыть все библиотеки — **скопируйте flow** и поменяйте Library Name (по flow на library).
- Когда понадобится массовая заливка тысяч старых файлов и RAG (поиск по содержимому) —
  переходите на Airbyte + `ingestor` (см. `README.md`); тогда уже нужен Entra.

## Заметки

- Триггер ловит **новые/изменённые** файлы вперёд по времени. Старые файлы так не зальются —
  для бэкфилла используйте Airbyte или разовый экспорт.
- Дубли при правках — это норма для bronze; «чистую» версию берите из `silver.sp_documents_latest`.
- Точные имена Dynamic content зависят от версии коннектора — берите из подсказок Power Automate.
