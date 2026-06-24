-- Медальон-слои (см. §2.3 архитектурного документа).
--   bronze — сырьё «как есть». Таблицы сюда создаёт Airbyte автоматически
--            (по таблице на каждую SharePoint library/list: cvcfile, ficfile, hp_file...).
--   silver — очищенные/типизированные/связанные по ключам (MDM: проекты, WBS, контрагенты).
--   gold   — витрины под потребление (QC-витрина, реестр гэрээ) -> отдаются через PostgREST.
--   rag    — документы и их векторные представления для AI-поиска.
create schema if not exists bronze;
create schema if not exists silver;
create schema if not exists gold;
create schema if not exists rag;

-- Классификация данных TESO: A (маш нууц) … D (нийтэд нээлттэй).
create type public.data_class as enum ('A', 'B', 'C', 'D');

-- PostgREST публикует только gold. Доступ к строкам ограничивает RLS на витринах.
grant usage on schema gold to web_anon, app_user;
alter default privileges in schema gold grant select on tables to app_user;

-- Airbyte подключается под postgres (или выделите ему отдельную роль с правами на bronze).
