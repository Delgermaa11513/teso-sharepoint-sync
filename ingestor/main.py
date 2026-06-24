"""
Worker синхронизации файлов SharePoint -> MinIO -> текст -> embeddings -> pgvector.

Метаданные/колонки списков синкает Airbyte (отдельно). Этот worker отвечает
ТОЛЬКО за сами файлы и их содержимое для RAG.

Поток на каждый файл:
  Graph: список drive items -> сравнить etag с rag.documents
  -> скачать -> залить в MinIO -> извлечь текст -> чанки -> embeddings -> upsert.
"""
from __future__ import annotations

import io
import os
import re
import time
import logging
from dataclasses import dataclass

import boto3
import msal
import psycopg
import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ingestor")

GRAPH = "https://graph.microsoft.com/v1.0"
CHUNK_SIZE = 1200          # символов в чанке
CHUNK_OVERLAP = 150
EMBED_BATCH = 64


# ── Конфиг из окружения ───────────────────────────────────────────────
@dataclass
class Config:
    db_dsn: str = os.environ["DB_DSN"]
    tenant_id: str = os.environ["GRAPH_TENANT_ID"]
    client_id: str = os.environ["GRAPH_CLIENT_ID"]
    client_secret: str = os.environ["GRAPH_CLIENT_SECRET"]
    sp_hostname: str = os.environ["SHAREPOINT_HOSTNAME"]
    sp_site_path: str = os.environ["SHAREPOINT_SITE_PATH"]
    s3_endpoint: str = os.environ["S3_ENDPOINT"]
    s3_access_key: str = os.environ["S3_ACCESS_KEY"]
    s3_secret_key: str = os.environ["S3_SECRET_KEY"]
    s3_bucket: str = os.environ["S3_BUCKET"]
    embed_base: str = os.environ["EMBEDDINGS_BASE_URL"]
    embed_key: str = os.environ["EMBEDDINGS_API_KEY"]
    embed_model: str = os.environ["EMBEDDINGS_MODEL"]
    interval: int = int(os.environ.get("SYNC_INTERVAL_SECONDS", "900"))
    # Пилот: ограничить синк списком библиотек (через запятую). Пусто = все.
    library_filter: str = os.environ.get("LIBRARY_FILTER", "")
    # Заливать ли бинарь файла в MinIO. Для тяжёлых фото можно выключить
    # (STORE_BINARY=false) — тогда в Postgres попадёт только OCR-текст, диск не растёт.
    store_binary_raw: str = os.environ.get("STORE_BINARY", "true")

    @property
    def store_binary(self) -> bool:
        return self.store_binary_raw.strip().lower() not in ("false", "0", "no", "off")

    @property
    def embeddings_enabled(self) -> bool:
        key = (self.embed_key or "").strip()
        return bool(key) and "PASTE" not in key.upper() and "change_me" not in key

    @property
    def libraries(self) -> set[str]:
        return {s.strip() for s in self.library_filter.split(",") if s.strip()}


# ── Microsoft Graph ───────────────────────────────────────────────────
class Graph:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self._app = msal.ConfidentialClientApplication(
            cfg.client_id,
            authority=f"https://login.microsoftonline.com/{cfg.tenant_id}",
            client_credential=cfg.client_secret,
        )
        self._token: str | None = None

    def _headers(self) -> dict:
        if not self._token:
            res = self._app.acquire_token_for_client(
                scopes=["https://graph.microsoft.com/.default"]
            )
            if "access_token" not in res:
                raise RuntimeError(f"Graph auth failed: {res.get('error_description')}")
            self._token = res["access_token"]
        return {"Authorization": f"Bearer {self._token}"}

    def get(self, url: str) -> dict:
        r = requests.get(url, headers=self._headers(), timeout=60)
        if r.status_code == 401:        # токен протух — сбросим и повторим
            self._token = None
            r = requests.get(url, headers=self._headers(), timeout=60)
        r.raise_for_status()
        return r.json()

    def site_id(self) -> str:
        data = self.get(f"{GRAPH}/sites/{self.cfg.sp_hostname}:{self.cfg.sp_site_path}")
        return data["id"]

    def drives(self, site_id: str) -> list[dict]:
        return self.get(f"{GRAPH}/sites/{site_id}/drives").get("value", [])

    def walk_files(self, drive_id: str, item_id: str = "root"):
        """Рекурсивный обход document library, отдаёт только файлы."""
        url = f"{GRAPH}/drives/{drive_id}/items/{item_id}/children"
        while url:
            data = self.get(url)
            for item in data.get("value", []):
                if item.get("folder"):
                    yield from self.walk_files(drive_id, item["id"])
                elif item.get("file"):
                    yield item
            url = data.get("@odata.nextLink")

    def download(self, drive_id: str, item_id: str) -> bytes:
        r = requests.get(
            f"{GRAPH}/drives/{drive_id}/items/{item_id}/content",
            headers=self._headers(), timeout=300,
        )
        r.raise_for_status()
        return r.content


# ── Извлечение текста ─────────────────────────────────────────────────
def extract_text(name: str, mime: str, blob: bytes) -> str:
    ext = name.lower().rsplit(".", 1)[-1] if "." in name else ""
    try:
        if ext == "pdf":
            from pypdf import PdfReader
            reader = PdfReader(io.BytesIO(blob))
            return "\n".join((p.extract_text() or "") for p in reader.pages)
        if ext in ("docx",):
            import docx
            d = docx.Document(io.BytesIO(blob))
            return "\n".join(p.text for p in d.paragraphs)
        if ext in ("xlsx", "xlsm"):
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(blob), read_only=True, data_only=True)
            out = []
            for ws in wb.worksheets:
                for row in ws.iter_rows(values_only=True):
                    out.append("\t".join("" if c is None else str(c) for c in row))
            return "\n".join(out)
        if ext in ("png", "jpg", "jpeg", "tiff", "bmp"):
            from PIL import Image
            import pytesseract
            try:
                return pytesseract.image_to_string(
                    Image.open(io.BytesIO(blob)), lang="mon+rus+eng"
                )
            except pytesseract.TesseractError:
                # языковой пакет отсутствует — откат на eng
                return pytesseract.image_to_string(Image.open(io.BytesIO(blob)), lang="eng")
        if ext in ("txt", "csv", "md", "json", "xml"):
            return blob.decode("utf-8", errors="ignore")
    except Exception as e:  # noqa: BLE001
        log.warning("extract failed for %s: %s", name, e)
    return ""


def clean_text(text: str) -> str:
    """Убрать NUL (0x00) и прочие C0 control-символы — Postgres text их не принимает.
    Сохраняем перевод строки/таб/возврат каретки."""
    if not text:
        return ""
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)


def chunk_text(text: str) -> list[str]:
    text = " ".join(clean_text(text).split())
    if not text:
        return []
    chunks, start = [], 0
    while start < len(text):
        end = start + CHUNK_SIZE
        chunks.append(text[start:end])
        start = end - CHUNK_OVERLAP
    return chunks


# ── Embeddings (OpenAI-совместимый endpoint) ──────────────────────────
def embed(cfg: Config, texts: list[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for i in range(0, len(texts), EMBED_BATCH):
        batch = texts[i:i + EMBED_BATCH]
        r = requests.post(
            f"{cfg.embed_base}/embeddings",
            headers={"Authorization": f"Bearer {cfg.embed_key}"},
            json={"model": cfg.embed_model, "input": batch},
            timeout=120,
        )
        r.raise_for_status()
        vectors.extend(d["embedding"] for d in r.json()["data"])
    return vectors


def vec_literal(v: list[float]) -> str:
    return "[" + ",".join(f"{x:.6f}" for x in v) + "]"


# ── Основной проход ───────────────────────────────────────────────────
def sync_once(cfg: Config, graph: Graph, s3, conn) -> None:
    site_id = graph.site_id()
    log.info("site_id=%s", site_id)

    wanted = cfg.libraries
    for drive in graph.drives(site_id):
        library = drive.get("name")
        drive_id = drive["id"]
        if wanted and library not in wanted:
            continue
        log.info("library: %s", library)

        for item in graph.walk_files(drive_id):
            # Один сбойный файл не должен валить весь проход/библиотеку.
            try:
                _ingest_file(cfg, graph, s3, conn, library, drive_id, item)
            except Exception as e:  # noqa: BLE001
                conn.rollback()
                log.warning("skip %s/%s: %s", library, item.get("name"), e)


def _ingest_file(cfg: Config, graph: Graph, s3, conn, library: str, drive_id: str, item: dict) -> None:
    item_id = item["id"]
    etag = item.get("eTag")

    with conn.cursor() as cur:
        cur.execute(
            "select etag from rag.documents where drive_item_id = %s", (item_id,)
        )
        row = cur.fetchone()
    if row and row[0] == etag:
        return  # не изменился

    name = item["name"]
    mime = item.get("file", {}).get("mimeType")
    blob = graph.download(drive_id, item_id)

    s3_key = f"{library}/{name}"
    if cfg.store_binary:
        s3.put_object(Bucket=cfg.s3_bucket, Key=s3_key, Body=blob, ContentType=mime or "application/octet-stream")
    else:
        s3_key = None  # бинарь не храним — только текст в Postgres

    text = extract_text(name, mime or "", blob)
    chunks = chunk_text(text)

    with conn.cursor() as cur:
        cur.execute(
            """
            insert into rag.documents
              (source, site_path, library, drive_item_id, file_name, web_url,
               s3_key, mime_type, size_bytes, etag, modified_at)
            values ('sharepoint', %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            on conflict (drive_item_id) do update set
              etag = excluded.etag,
              modified_at = excluded.modified_at,
              s3_key = excluded.s3_key,
              size_bytes = excluded.size_bytes,
              ingested_at = now()
            returning id
            """,
            (cfg.sp_site_path, library, item_id, name, item.get("webUrl"),
             s3_key, mime, item.get("size"), etag, item.get("lastModifiedDateTime")),
        )
        doc_id = cur.fetchone()[0]
        cur.execute("delete from rag.chunks where document_id = %s", (doc_id,))

        if chunks and cfg.embeddings_enabled:
            vectors = embed(cfg, chunks)
            cur.executemany(
                "insert into rag.chunks (document_id, chunk_index, content, embedding) "
                "values (%s, %s, %s, %s::vector)",
                [(doc_id, i, c, vec_literal(v)) for i, (c, v) in enumerate(zip(chunks, vectors))],
            )
        elif chunks:
            # Без ключа embeddings: сохраняем текст, векторы досчитаем позже.
            cur.executemany(
                "insert into rag.chunks (document_id, chunk_index, content) "
                "values (%s, %s, %s)",
                [(doc_id, i, c) for i, c in enumerate(chunks)],
            )
        conn.commit()
    log.info("ingested %s/%s (%d chunks)", library, name, len(chunks))


def main() -> None:
    cfg = Config()
    graph = Graph(cfg)
    s3 = boto3.client(
        "s3", endpoint_url=cfg.s3_endpoint,
        aws_access_key_id=cfg.s3_access_key, aws_secret_access_key=cfg.s3_secret_key,
    )
    log.info("embeddings: %s", "ON" if cfg.embeddings_enabled else "OFF (текст сохраняется без векторов)")
    while True:
        try:
            with psycopg.connect(cfg.db_dsn) as conn:
                sync_once(cfg, graph, s3, conn)
            log.info("sync pass complete")
        except Exception:  # noqa: BLE001
            log.exception("sync pass failed")
        if cfg.interval <= 0:
            break
        time.sleep(cfg.interval)


if __name__ == "__main__":
    main()
