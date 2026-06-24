# START HERE — интеграция SharePoint (QC App) → PostgreSQL

Всё подготовлено. Осталось вставить **3 значения из Entra** и запустить.

## Статус готовности

| Компонент | Статус |
|---|---|
| PostgreSQL (pgvector) + схемы bronze/silver/gold/rag | ✅ готово |
| MinIO (хранилище файлов) | ✅ готово |
| ingestor (файлы → текст → pgvector) | ✅ готово |
| PostgREST (read-API над gold) | ✅ готово |
| `.env` (пароли, домен, путь сайта) | ✅ заполнено |
| Tenant ID / Client ID / Client secret | ⏳ ждём от админа Entra |
| Embeddings API key | ⏳ опционально (можно позже) |

## Что сделать, когда придут данные Entra (3 шага)

### 1. Вставить 3 значения в `.env`
```
GRAPH_TENANT_ID=...
GRAPH_CLIENT_ID=...
GRAPH_CLIENT_SECRET=...
```

### 2. Проверить доступ
```bash
cd integration
./verify.sh
```
Ожидаемо: `✅ Всё готово` + список ваших библиотек (CVCFile, ITPPlans, HP file ...).
Если `403` — админ ещё не выдал read на сайт (см. `ENTRA_SETUP.md`, Part 3).

### 3. Запустить
```bash
docker compose up -d --build
docker compose logs -f ingestor
```
Файлы поедут в MinIO, текст — в Postgres (`rag.documents`, `rag.chunks`).

## Куда что положить (карта файлов)

| Файл | Назначение |
|---|---|
| `ENTRA_SETUP.md` | **Отправить ИТ-админу** — read-only доступ к одному сайту |
| `AIRBYTE_SETUP.md` | Настройка Airbyte (метаданные/колонки списков) |
| `POWER_AUTOMATE.md` | Альтернатива без Entra (простой путь) |
| `README.md` | Полное описание архитектуры |
| `verify.sh` | Проверка доступа к SharePoint |
| `.env` | Все настройки (секреты, не коммитить) |

## Два уровня интеграции

1. **Файлы + содержимое (RAG)** — делает `ingestor` автоматически через `docker compose`.
2. **Метаданные/колонки списков** — делает Airbyte (ставится отдельно, UI). См. `AIRBYTE_SETUP.md`.

Оба используют одни и те же 3 значения Entra. Можно начать только с п.1.

## Заметки
- Без ключа embeddings ingestor всё равно работает: сохраняет файлы и текст, векторы досчитаете позже (впишите `EMBEDDINGS_API_KEY` и перезапустите).
- Данные класса A (финансы/чертежи): для них embeddings считайте на приватной модели (см. governance в `README.md`).
- Для прода поменяйте все пароли в `.env` и в `db/init/01_roles.sql`.
