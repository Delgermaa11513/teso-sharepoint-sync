-- Витрина для потребления через API (PostgREST публикует схему gold).
-- Реестр документов из SharePoint: метаданные + ссылка обратно в SharePoint.
create view gold.documents as
select
  id,
  library,
  file_name,
  web_url,
  mime_type,
  size_bytes,
  data_class,
  modified_at,
  ingested_at
from rag.documents;

grant select on gold.documents to web_anon, app_user;
