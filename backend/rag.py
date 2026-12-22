"""Local SQLite-backed document ingestion and retrieval.

Embeddings are supplied by the caller; this module never downloads models or
creates substitute vectors. Document text and embeddings remain local.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Callable, Iterable


MAX_FILE_BYTES = 100 * 1024 * 1024
SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md", ".py", ".js", ".ts", ".jsx", ".tsx", ".html", ".css", ".json", ".yaml", ".yml", ".toml", ".sh", ".c", ".h", ".cpp", ".java", ".rs", ".go", ".rb", ".sql", ".xml", ".ini", ".cfg", ".log", ".lua", ".luau", ".cs"}


class RAGError(ValueError):
    """An input cannot safely be ingested or queried."""


def _normalise(text: str) -> str:
    text = text.replace("\x00", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(re.sub(r"[\t\f\v ]+", " ", line).strip() for line in text.split("\n")).strip()


def _chunks(text: str, size: int = 350, overlap: int = 50) -> list[str]:
    words = text.split()
    if not words:
        return []
    result = []
    step = size - overlap
    for start in range(0, len(words), step):
        chunk = " ".join(words[start:start + size])
        if chunk:
            result.append(chunk)
        if start + size >= len(words):
            break
    return result


class LocalRAG:
    def __init__(self, store, embedder: Callable[[list[str]], list[list[float]]], embedding_model: str = ''):
        if not callable(embedder):
            raise TypeError("embedder must be a callable local embedding function")
        self.store = store
        self.embedder = embedder
        self.embedding_model = embedding_model

    @staticmethod
    def _read(path: Path) -> list[tuple[int | None, str]]:
        suffix = path.suffix.lower()
        if suffix not in SUPPORTED_SUFFIXES:
            raise RAGError(f"Unsupported file type: {suffix or '(no extension)'}")
        try:
            size = path.stat().st_size
        except OSError as exc:
            raise RAGError("Could not access input file") from exc
        if size > MAX_FILE_BYTES:
            raise RAGError("Input exceeds the 100 MB size limit")
        try:
            raw = path.read_bytes()
        except OSError as exc:
            raise RAGError("Could not read input file") from exc
        if len(raw) > MAX_FILE_BYTES:
            raise RAGError("Input exceeds the 100 MB size limit")
        if suffix == ".pdf":
            try:
                from pypdf import PdfReader
            except ImportError as exc:
                raise RAGError("PDF support requires the optional pypdf package") from exc
            import io
            try:
                reader = PdfReader(io.BytesIO(raw), strict=True)
                if reader.is_encrypted:
                    raise RAGError("Encrypted PDFs are not supported")
                pages = []
                for index, page in enumerate(reader.pages, start=1):
                    text = _normalise(page.extract_text() or "")
                    if text:
                        pages.append((index, text))
                if not pages:
                    raise RAGError("PDF contains no extractable text")
                return pages
            except RAGError:
                raise
            except Exception as exc:
                raise RAGError("Could not parse PDF") from exc
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise RAGError("Text files must be UTF-8 encoded") from exc
        text = _normalise(text)
        if not text:
            raise RAGError("Input contains no text")
        return [(None, text)]

    def ingest_file(self, path, project: str = "", force: bool = False) -> dict:
        file_path = Path(path).expanduser().resolve()
        project = str(project or "")
        if not file_path.is_file():
            raise RAGError("Input path is not a file")
        try:
            if file_path.stat().st_size > MAX_FILE_BYTES:
                raise RAGError("Input exceeds the 100 MB size limit")
            raw_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()
        except OSError as exc:
            raise RAGError("Could not read input file") from exc
        with self.store.connect() as db:
            old = db.execute("SELECT id,content_hash,embedding_model FROM documents WHERE source_path=? AND project=?", (str(file_path), project)).fetchone()
            if old and old["content_hash"] == raw_hash and old['embedding_model']==self.embedding_model and not force:
                return {"doc_id": old["id"], "skipped": True, "chunks": db.execute("SELECT count(*) FROM document_chunks WHERE document_id=?", (old["id"],)).fetchone()[0]}
        pages = self._read(file_path)
        indexed: list[tuple[int | None, int, str]] = []
        chunk_index = 0
        for page, text in pages:
            for piece in _chunks(text):
                indexed.append((page, chunk_index, piece))
                chunk_index += 1
        if not indexed:
            raise RAGError("Input contains no text")
        vectors = self.embedder([item[2] for item in indexed])
        if not isinstance(vectors, (list, tuple)) or len(vectors) != len(indexed):
            raise RAGError("Embedder must return one vector per text chunk")
        encoded = []
        for vector in vectors:
            if not isinstance(vector, (list, tuple)) or not vector:
                raise RAGError("Embedder returned an empty or invalid vector")
            try:
                values = [float(value) for value in vector]
            except (TypeError, ValueError, OverflowError) as exc:
                raise RAGError("Embedder returned an invalid vector") from exc
            if any(not math.isfinite(value) for value in values):
                raise RAGError("Embedder vectors must contain finite numbers")
            encoded.append(json.dumps(values, separators=(",", ":"), allow_nan=False))
        with self.store.connect() as db:
            # Re-check under the write transaction to handle concurrent importers.
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT id,content_hash,embedding_model FROM documents WHERE source_path=? AND project=?", (str(file_path), project)).fetchone()
            if existing and existing["content_hash"] == raw_hash and existing['embedding_model']==self.embedding_model and not force:
                return {"doc_id": existing["id"], "skipped": True, "chunks": db.execute("SELECT count(*) FROM document_chunks WHERE document_id=?", (existing["id"],)).fetchone()[0]}
            if existing:
                doc_id = existing["id"]
                db.execute("DELETE FROM document_chunks WHERE document_id=?", (doc_id,))
                db.execute("UPDATE documents SET source_name=?,content_hash=?,embedding_model=? WHERE id=?", (file_path.name, raw_hash, self.embedding_model, doc_id))
            else:
                cur = db.execute("INSERT INTO documents(source_path,source_name,content_hash,project,embedding_model) VALUES(?,?,?,?,?)", (str(file_path), file_path.name, raw_hash, project, self.embedding_model))
                doc_id = cur.lastrowid
            db.executemany("INSERT INTO document_chunks(document_id,chunk_index,page,text,embedding_json) VALUES(?,?,?,?,?)", [(doc_id, index, page, text, vector) for (page, index, text), vector in zip(indexed, encoded)])
            return {"doc_id": doc_id, "skipped": False, "chunks": len(indexed)}

    def documents(self, project: str | None = None) -> list[dict]:
        with self.store.connect() as db:
            if project is None:
                rows = db.execute("SELECT * FROM documents ORDER BY added_at DESC,id DESC")
            else:
                rows = db.execute("SELECT * FROM documents WHERE project=? ORDER BY added_at DESC,id DESC", (str(project),))
            return [dict(row) for row in rows]

    def remove_document(self, doc_id: int) -> bool:
        with self.store.connect() as db:
            cur = db.execute("DELETE FROM documents WHERE id=?", (int(doc_id),))
            return cur.rowcount > 0

    def remove_file(self, path, project: str = "") -> bool:
        resolved = str(Path(path).expanduser().resolve())
        with self.store.connect() as db:
            cur = db.execute("DELETE FROM documents WHERE source_path=? AND project=?", (resolved, str(project or "")))
            return cur.rowcount > 0

    def projects(self) -> list[str]:
        with self.store.connect() as db:
            return [row[0] for row in db.execute("SELECT DISTINCT project FROM documents ORDER BY project")]

    def reindex_all(self) -> dict:
        with self.store.connect() as db:
            paths = [(row["source_path"], row["project"]) for row in db.execute("SELECT source_path,project FROM documents ORDER BY id")]
        outcomes = []
        for path, project in paths:
            try:
                outcomes.append(self.ingest_file(path, project, force=True))
            except (RAGError, OSError):
                outcomes.append({"path": path, "project": project, "error": "reindex failed"})
        return {"processed": len(outcomes), "results": outcomes}

    def search(self, query: str, project: str | None = None, top_k: int = 5) -> list[dict]:
        if not isinstance(query, str) or not query.strip():
            return []
        top_k = max(0, int(top_k))
        if top_k == 0:
            return []
        with self.store.connect() as db:
            count_sql = "SELECT count(*) FROM document_chunks c JOIN documents d ON d.id=c.document_id"
            count_params: tuple = ()
            if project is not None:
                count_sql += " WHERE d.project=?"
                count_params = (str(project),)
            if db.execute(count_sql, count_params).fetchone()[0] == 0:
                return []
        vector_result = self.embedder([_normalise(query)])
        if not isinstance(vector_result, (list, tuple)) or len(vector_result) != 1:
            raise RAGError("Embedder must return one query vector")
        try:
            query_vector = [float(value) for value in vector_result[0]]
        except (TypeError, ValueError, OverflowError, IndexError) as exc:
            raise RAGError("Embedder returned an invalid query vector") from exc
        if not query_vector or any(not math.isfinite(value) for value in query_vector):
            raise RAGError("Embedder returned an invalid query vector")
        qnorm = math.sqrt(sum(value * value for value in query_vector))
        if qnorm == 0:
            return []
        with self.store.connect() as db:
            sql = ("SELECT c.document_id AS doc_id,c.chunk_index,c.page,c.text,c.embedding_json,"
                   "d.source_name,d.source_path,d.project FROM document_chunks c JOIN documents d ON d.id=c.document_id")
            params: tuple = ()
            if project is not None:
                sql += " WHERE d.project=?"
                params = (str(project),)
            if self.embedding_model:
                legacy=self.store.get_setting('rag_embedding_model','')==self.embedding_model
                sql += (' AND ' if project is not None else ' WHERE ')+("(d.embedding_model=? OR d.embedding_model='')" if legacy else 'd.embedding_model=?')
                params += (self.embedding_model,)
            rows = list(db.execute(sql, params))
        if not rows:
            return []
        results = []
        for row in rows:
            try:
                vector = json.loads(row["embedding_json"])
                if not isinstance(vector, list) or len(vector) != len(query_vector):
                    continue
                vals = [float(value) for value in vector]
                if any(not math.isfinite(value) for value in vals):
                    continue
                norm = math.sqrt(sum(value * value for value in vals))
                if norm == 0:
                    continue
                score = sum(a * b for a, b in zip(query_vector, vals)) / (qnorm * norm)
                if not math.isfinite(score) or score <= 0.05:
                    continue
            except (ValueError, TypeError, json.JSONDecodeError, OverflowError):
                continue
            results.append({"source_name": row["source_name"], "source_path": row["source_path"], "page": row["page"], "project": row["project"], "text": row["text"], "score": score, "doc_id": row["doc_id"], "chunk_index": row["chunk_index"]})
        results.sort(key=lambda item: (-item["score"], item["doc_id"], item["chunk_index"]))
        return results[:top_k]
