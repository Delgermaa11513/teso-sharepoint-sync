-- ВАЖНО: размерность вектора зависит от модели embeddings.
--   text-embedding-3-small  -> 1536
--   text-embedding-3-large  -> 3072
-- Если меняете модель — поменяйте число в vector(1536) ниже.

-- Один файл из SharePoint = одна запись documents.
create table rag.documents (
  id              bigint generated always as identity primary key,
  source          text not null default 'sharepoint',
  site_path       text,                         -- /sites/QualityControl
  library         text,                         -- ITPPlans, HP file, NCR ...
  drive_item_id   text not null,                -- ID файла в Graph (для дельты)
  file_name       text not null,
  file_path       text,                         -- путь внутри library
  web_url         text,                         -- ссылка обратно в SharePoint
  s3_key          text,                         -- где лежит файл в MinIO
  mime_type       text,
  size_bytes      bigint,
  data_class      public.data_class not null default 'C',
  etag            text,                         -- для определения изменений
  modified_at     timestamptz,
  ingested_at     timestamptz not null default now(),
  unique (drive_item_id)
);

-- Чанки текста + их embeddings.
create table rag.chunks (
  id            bigint generated always as identity primary key,
  document_id   bigint not null references rag.documents(id) on delete cascade,
  chunk_index   int not null,
  content       text not null,
  embedding     vector(1536),
  created_at    timestamptz not null default now(),
  unique (document_id, chunk_index)
);

-- ANN-индекс для семантического поиска (cosine). lists подбирается под объём.
create index chunks_embedding_idx on rag.chunks
  using ivfflat (embedding vector_cosine_ops) with (lists = 100);

-- Индекс для keyword-части гибридного поиска.
create index chunks_content_trgm_idx on rag.chunks
  using gin (content gin_trgm_ops);

create index documents_library_idx on rag.documents (library);
create index documents_modified_idx on rag.documents (modified_at);
