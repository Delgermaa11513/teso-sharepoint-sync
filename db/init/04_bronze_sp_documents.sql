-- Целевая таблица для Power Automate (простой путь, без Entra).
-- Один поток (flow) на library кладёт сюда метаданные файлов из SharePoint.
-- Это bronze: append-only «как есть», дедуп делаем во view ниже.

create table if not exists bronze.sp_documents (
  id            bigint generated always as identity primary key,
  sp_item_id    text,          -- Identifier / ID элемента в SharePoint
  library       text,          -- имя библиотеки (ITPPlans, HP file, NCR ...)
  file_name     text,          -- FilenameWithExtension
  file_path     text,          -- Path / FullPath
  web_url       text,          -- Link (ссылка обратно в SharePoint)
  content_type  text,
  size_bytes    bigint,        -- Size
  created_at    timestamptz,   -- Created
  created_by    text,          -- Author email/имя
  modified_at   timestamptz,   -- Modified
  modified_by   text,          -- Editor email/имя
  synced_at     timestamptz not null default now()
);

create index if not exists sp_documents_item_idx on bronze.sp_documents (library, sp_item_id);
create index if not exists sp_documents_modified_idx on bronze.sp_documents (modified_at);

-- «Последняя версия» каждого файла (если flow добавляет строку на каждое изменение).
create or replace view silver.sp_documents_latest as
select distinct on (library, sp_item_id) *
from bronze.sp_documents
order by library, sp_item_id, synced_at desc;
