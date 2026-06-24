-- Векторное расширение для RAG-поиска по содержимому файлов.
create extension if not exists vector;
-- Триграммы — для гибридного (keyword + vector) поиска по тексту.
create extension if not exists pg_trgm;
