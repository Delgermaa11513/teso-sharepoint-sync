-- Поиск по содержимому QC-документов для Custom GPT.
-- Embeddings выключены -> ищем по тексту (ILIKE + pg_trgm). Когда включите
-- embeddings, добавим семантический вариант (embedding <=> query).
create or replace function gold.search_qc(q text, max_results int default 10)
returns table(library text, file_name text, web_url text, snippet text)
language sql stable
security definer
set search_path = gold, rag, public
as $$
  select d.library, d.file_name, d.web_url,
         left(c.content, 300) as snippet
  from rag.chunks c
  join rag.documents d on d.id = c.document_id
  where c.content ilike '%' || q || '%'
  order by d.modified_at desc nulls last
  limit greatest(1, least(coalesce(max_results, 10), 50));
$$;

grant execute on function gold.search_qc(text, int) to web_anon, app_user;
