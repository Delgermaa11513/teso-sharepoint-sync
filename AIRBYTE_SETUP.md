# Настройка Airbyte + Entra: SharePoint → PostgreSQL

Полный путь для массовой заливки данных из SharePoint (QC App) в Postgres.
Здесь нужен Entra app registration (Airbyte работает без пользователя, в фоне).

> Примечание: это **Airbyte** (data-коннектор). Apache **Airflow** — другой инструмент
> (планировщик задач), для этой задачи он не нужен.

---

## Что понадобится (соберите заранее)

| Значение | Где взять | Пример |
|---|---|---|
| SharePoint host (домен) | адресная строка сайта | `tesocorpration.sharepoint.com` |
| Site URL | адресная строка сайта целиком | `https://tesocorpration.sharepoint.com/sites/QualityControl` |
| Tenant ID | Entra → app → Overview | `0000...-...` |
| Client ID | Entra → app → Overview | `0000...-...` |
| Client secret | Entra → Certificates & secrets | (значение, видно 1 раз) |

### Как точно узнать домен/URL
Откройте сайт QualityControl в браузере. В адресной строке:
`https://`**`<host>`**`/sites/QualityControl` — выделенная часть это host (домен),
а весь адрес до `QualityControl` включительно — это Site URL.

---

## Шаг 1. Entra app registration (один раз)

1. **Entra ID → App registrations → New registration** → имя `teso-sharepoint-sync`,
   тип *Single tenant*. Redirect URI не нужен.
2. На странице Overview скопируйте **Application (client) ID** и **Directory (tenant) ID**.
3. **Certificates & secrets → New client secret** → скопируйте **Value**.
4. **API permissions → Add → Microsoft Graph → Application permissions**:
   - `Sites.Read.All` (обязательно)
   - `Files.Read.All` (рекомендуется)
   затем нажмите **Grant admin consent** (нужен Global/Application Administrator) — статус ✅.

> Безопаснее (least-privilege): вместо `Sites.Read.All` выдать `Sites.Selected`
> и дать приложению доступ только к сайту QualityControl. Если нужно — попросите,
> дам PowerShell-скрипт.

---

## Шаг 2. Установить Airbyte (self-host)

На сервере/машине с Docker:

```bash
curl -LsfS https://get.airbyte.com | bash -
abctl local install
abctl local credentials      # покажет логин/пароль для UI
```

UI откроется на `http://localhost:8000`.

---

## Шаг 3. Source — Microsoft SharePoint

В Airbyte UI: **Sources → New source → Microsoft SharePoint**. Заполните:

| Поле | Значение |
|---|---|
| Authentication | **Service / Client credentials** (не OAuth-пользователь) |
| Tenant ID | из Entra |
| Client ID | из Entra |
| Client secret | из Entra |
| Site URL | `https://tesocorpration.sharepoint.com/sites/QualityControl` |
| Streams / Format | выберите тип файлов (Document file type для PDF/DOCX, CSV/Excel для таблиц) |
| Globs (фильтр путей) | напр. `ITPPlans/**` чтобы начать с одной библиотеки |

Нажмите **Set up source** — Airbyte проверит подключение.

---

## Шаг 4. Destination — Postgres

**Destinations → New destination → Postgres**:

| Поле | Значение |
|---|---|
| Host | адрес вашего Postgres (если Airbyte и БД на одной машине — host.docker.internal) |
| Port | 5432 |
| DB Name | `teso` |
| User / Password | postgres / ваш пароль |
| Default Schema | `bronze` |

---

## Шаг 5. Connection (сам синк)

1. **Connections → New connection** → выберите созданные Source и Destination.
2. Выберите потоки (streams) для синка.
3. Sync mode: **Incremental | Append + Dedup** (где есть курсор) либо Full refresh.
4. Schedule: напр. каждый час.
5. **Set up connection → Sync now.**

Airbyte создаст таблицы в схеме `bronze` и зальёт данные. Дальше из `bronze`
строите `silver`/`gold` своим SQL (см. `README.md`).

---

## Частые вопросы

- **«Connection failed» на source** → проверьте, что выдан **admin consent** и право `Sites.Read.All`.
- **Не тот сайт/пусто** → перепроверьте Site URL (host + `/sites/QualityControl`).
- **Postgres host** → из контейнера Airbyte `localhost` указывает на сам контейнер;
  для БД на том же хосте используйте `host.docker.internal` или IP сервера.
- **Класс A (финансы/чертежи)** → такие библиотеки в Airbyte не подключайте к внешним
  парсерам/моделям; держите в изолированном контуре (см. governance в `README.md`).
```
