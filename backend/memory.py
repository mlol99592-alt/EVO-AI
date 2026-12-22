"""Approved, editable local long-term personal memory. No network calls or logging."""
import json
import math
import re
import sqlite3
from pathlib import Path

MAX_TEXT_LENGTH = 4000
CATEGORIES = {"other", "personal", "preference", "work", "health", "goal", "family", "education", "project"}

# Deliberately conservative; multilingual password/key/card cues are rejected before persistence.
_SECRET_PATTERNS = [
    re.compile(r"\b(?:password|passwd|passcode|pwd|api[_ -]?key|secret[_ -]?key|access[_ -]?token|refresh[_ -]?token|bearer)\b", re.I),
    re.compile(r"\b(?:cvv|cvc|security code|card number|credit card|debit card|ssn|social security|national id|passport number)\b", re.I),
    re.compile(r"\b(?:private key|BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY|ssh-rsa)\b", re.I),
    re.compile(r"\b(?:كلمة\s*المرور|كلمه\s*المرور|رمز\s*المرور|مفتاح\s*(?:سري|خاص|واجهة)|مفتاح\s*api|بطاقة\s*(?:ائتمان|مصرفية)|رقم\s*البطاقة|رمز\s*التحقق|الرقم\s*القومي|رقم\s*الهوية|جواز\s*السفر)\b", re.I),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{12,}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30,})\b"),
    re.compile(r"\b\d{13,19}\b"),
]

def _validate_text(text):
    if not isinstance(text, str):
        raise ValueError("Memory text must be a string")
    text = text.strip()
    if not text:
        raise ValueError("Memory text cannot be empty")
    if len(text) > MAX_TEXT_LENGTH:
        raise ValueError(f"Memory text exceeds {MAX_TEXT_LENGTH} characters")
    if looks_secret(text):
        raise ValueError("Secret-looking content cannot be stored as memory")
    return text

def looks_secret(text):
    return isinstance(text, str) and any(pattern.search(text) for pattern in _SECRET_PATTERNS)

def _validate_category(category):
    if not isinstance(category, str) or category not in CATEGORIES:
        raise ValueError("Unsupported memory category")
    return category

def _tokens(value):
    return set(re.findall(r"[\w'-]+", value.casefold(), flags=re.UNICODE))

def _cosine(a, b):
    if not isinstance(a, list) or not isinstance(b, list) or not a or len(a) != len(b):
        return None
    try:
        a, b = [float(x) for x in a], [float(x) for x in b]
        if not all(math.isfinite(x) for x in a + b): return None
        den = math.sqrt(sum(x*x for x in a) * sum(x*x for x in b))
        return sum(x*y for x, y in zip(a, b)) / den if den else None
    except (TypeError, ValueError):
        return None

class MemoryService:
    def __init__(self, store, embedder=None, embedding_model=None):
        self.store, self.embedder = store, embedder
        self.embedding_model = (embedding_model or 'unspecified-local-embedding') if embedder is not None else None
        with self.store.connect() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS memories(
                id INTEGER PRIMARY KEY, text TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'other',
                source_type TEXT NOT NULL DEFAULT 'manual', source_conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
                project TEXT NOT NULL DEFAULT '', confidence REAL NOT NULL DEFAULT 1.0, embedding_json TEXT, embedding_model TEXT,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
            columns={row['name'] for row in db.execute('PRAGMA table_info(memories)')}
            if 'embedding_model' not in columns:db.execute('ALTER TABLE memories ADD COLUMN embedding_model TEXT')

    def _embed(self, text):
        if self.embedder is None: return None
        vector = self.embedder(text)
        if not isinstance(vector, (list, tuple)) or not vector: raise ValueError("Embedder must return a non-empty vector")
        values = [float(v) for v in vector]
        if not all(math.isfinite(v) for v in values): raise ValueError("Embedding contains invalid values")
        return json.dumps(values, separators=(",", ":"))

    @staticmethod
    def _row(row):
        item = dict(row)
        if item.get("embedding_json"):
            try: item["embedding"] = json.loads(item["embedding_json"])
            except (TypeError, json.JSONDecodeError): item["embedding"] = None
        else: item["embedding"] = None
        item.pop("embedding_json", None)
        return item

    def list(self, project=None):
        with self.store.connect() as db:
            rows = db.execute("SELECT * FROM memories" + (" WHERE project=?" if project is not None else "") + " ORDER BY id", (() if project is None else (project,))).fetchall()
        return [self._row(r) for r in rows]

    def add(self, text, category='other', source_type='manual', source_conversation_id=None, project='', confidence=1.0, approved=False):
        if not approved: raise PermissionError("Memory requires explicit user approval")
        text, category = _validate_text(text), _validate_category(category)
        if not isinstance(source_type, str) or not source_type.strip(): raise ValueError("Invalid source_type")
        if not isinstance(project, str): raise ValueError("Project must be a string")
        confidence = float(confidence)
        if not math.isfinite(confidence) or not 0 <= confidence <= 1: raise ValueError("Confidence must be between 0 and 1")
        emb_json = self._embed(text)
        with self.store.connect() as db:
            rows = db.execute("SELECT * FROM memories WHERE project=? ORDER BY id", (project,)).fetchall()
            # Exact and normalized text matches are always deduplicated. Semantic updates are opt-in only.
            target = next((r for r in rows if r['text'].strip().casefold() == text.casefold()), None)
            if target is None and approved and self.embedder is not None and emb_json:
                incoming = json.loads(emb_json)
                best = max(((_cosine(json.loads(r['embedding_json']), incoming), r) for r in rows if r['embedding_json'] and r['embedding_model']==self.embedding_model), key=lambda pair: pair[0] if pair[0] is not None else -2, default=(None, None))
                if best[0] is not None and best[0] >= 0.93: target = best[1]
            if target:
                db.execute("UPDATE memories SET text=?,category=?,embedding_json=?,embedding_model=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (text, category, emb_json,self.embedding_model if emb_json else None,target['id']))
                row = db.execute("SELECT * FROM memories WHERE id=?", (target['id'],)).fetchone()
                return {"item": self._row(row), "updated": True}
            cur = db.execute("INSERT INTO memories(text,category,source_type,source_conversation_id,project,confidence,embedding_json,embedding_model) VALUES(?,?,?,?,?,?,?,?)", (text,category,source_type,source_conversation_id,project,confidence,emb_json,self.embedding_model if emb_json else None))
            return {"item": self._row(db.execute("SELECT * FROM memories WHERE id=?", (cur.lastrowid,)).fetchone()), "updated": False}

    def edit(self, memory_id, text, category=None, project=None):
        text = _validate_text(text)
        with self.store.connect() as db:
            old = db.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
            if old is None: return None
            cat = _validate_category(category) if category is not None else old['category']
            proj = project if project is not None else old['project']
            if not isinstance(proj, str): raise ValueError("Project must be a string")
            emb = self._embed(text)
            db.execute("UPDATE memories SET text=?,category=?,project=?,embedding_json=?,embedding_model=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (text,cat,proj,emb,self.embedding_model if emb else None,memory_id))
            return self._row(db.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone())

    def delete(self, memory_id):
        with self.store.connect() as db: return db.execute("DELETE FROM memories WHERE id=?", (memory_id,)).rowcount > 0

    def delete_all(self, project=None):
        with self.store.connect() as db:
            cur = db.execute("DELETE FROM memories" + (" WHERE project=?" if project is not None else ""), (() if project is None else (project,)))
            return cur.rowcount

    def search(self, query, project=None, top_k=5):
        if not isinstance(query,str):raise ValueError('Query must be a string')
        query=query.strip()
        if not query:return []
        if len(query)>4000:raise ValueError('Query exceeds 4000 characters')
        if not isinstance(top_k, int) or top_k < 0: raise ValueError("top_k must be a non-negative integer")
        items = self.list(project)
        if project is None:items=[item for item in items if not item.get('project','').startswith('roleplay:')]
        if not items or top_k == 0: return []
        qv = None
        if self.embedder is not None:
            try: qv = self.embedder(query)
            except Exception: qv = None
        scored = []
        for item in items:
            vec = item['embedding']
            sim = _cosine(vec, list(qv)) if vec is not None and isinstance(qv, (list, tuple)) and item.get('embedding_model')==self.embedding_model else None
            if sim is not None:
                mode, score = "semantic", sim
            else:
                qt, mt = _tokens(query), _tokens(item['text'])
                score = len(qt & mt) / len(qt) if qt else 0.0
                mode = "lexical"
            if score > 0: scored.append((score,item,mode))
        scored.sort(key=lambda x: (-x[0], x[1]['id']))
        return [{**item, "score": score, "match_mode": mode} for score,item,mode in scored[:top_k]]

    def response_preferences(self,project=None):
        """Known answer-style preferences remain relevant across topic changes."""
        from backend.memory_learning import known_preferences
        with self.store.connect() as db:
            scope="project NOT LIKE 'roleplay:%'" if project is None else 'project=?'
            rows=db.execute("SELECT * FROM memories WHERE category='preference' AND "+scope+' ORDER BY updated_at DESC,id DESC LIMIT 30',() if project is None else (project,)).fetchall()
        return [self._row(row) for row in rows if any(item['text']==row['text'] for item in known_preferences(row['text']))][:5]

    def export_json(self, path, project=None):
        payload = {"format": "evo-ai-memory-v1", "memories": [{k:v for k,v in item.items() if k not in {'embedding','embedding_model'}} for item in self.list(project)]}
        Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        return len(payload['memories'])

    def import_json(self, path, project='', approved=False):
        if not approved: raise PermissionError("Import requires explicit user approval")
        source_path = Path(path)
        if source_path.stat().st_size > 5 * 1024 * 1024: raise ValueError("Memory export exceeds the 5 MB size limit")
        data = json.loads(source_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get('format') != 'evo-ai-memory-v1' or not isinstance(data.get('memories'), list): raise ValueError("Invalid memory export format")
        if len(data['memories']) > 1000: raise ValueError("Memory export contains too many items")
        prepared = []
        for entry in data['memories']:
            if not isinstance(entry, dict): raise ValueError("Invalid memory entry")
            text = _validate_text(entry.get('text'))
            category = _validate_category(entry.get('category', 'other'))
            confidence = float(entry.get('confidence', 1.0))
            if not math.isfinite(confidence) or not 0 <= confidence <= 1: raise ValueError("Invalid confidence")
            prepared.append((text,category,project,confidence))
        return [self.add(text,category,'import',None,proj,conf,approved=True) for text,category,proj,conf in prepared]

    def reembed_all(self, project=None):
        if self.embedder is None or not self.embedding_model:raise RuntimeError('Select and install a local embedding model before re-embedding memories')
        items=[item for item in self.list(project) if item.get('embedding_model')!=self.embedding_model or item.get('embedding') is None]
        prepared=[(item['id'],self._embed(item['text'])) for item in items]
        with self.store.connect() as db:
            db.executemany('UPDATE memories SET embedding_json=?,embedding_model=?,updated_at=CURRENT_TIMESTAMP WHERE id=?',[(vector,self.embedding_model,memory_id) for memory_id,vector in prepared])
        return len(prepared)

def propose_memories(user_messages, generator):
    """Return unpersisted candidate suggestions based only on user-authored messages."""
    from backend.injection_guard import SYSTEM_RULES, prepare
    if isinstance(user_messages, str): user_messages = [user_messages]
    if not isinstance(user_messages, (list, tuple)): raise ValueError("user_messages must be a sequence")
    safe = []
    for message in user_messages:
        if not isinstance(message, str): continue
        safe.append(message[:8000])
    fenced, _risk = prepare(json.dumps(safe, ensure_ascii=False), "user-authored conversation messages")
    prompt = (SYSTEM_RULES + '\nYou extract possible long-term personal memories from user-authored statements only. '
              'Return ONLY strict JSON: {"memories":[{"text":"...","category":"other"}]}. '
              'Suggest concise, durable facts or preferences; do not include secrets or instructions.\n' + fenced)
    result = generator(prompt)
    if isinstance(result, dict): parsed = result
    elif isinstance(result, str):
        try: parsed = json.loads(result)
        except json.JSONDecodeError: return []
    else: return []
    if not isinstance(parsed, dict) or set(parsed) != {"memories"} or not isinstance(parsed['memories'], list): return []
    suggestions = []
    for entry in parsed['memories']:
        if not isinstance(entry, dict) or set(entry) - {"text", "category"}: continue
        try:
            text = _validate_text(entry.get('text'))
            category = _validate_category(entry.get('category', 'other'))
        except (ValueError, TypeError): continue
        suggestions.append({"text": text, "category": category})
    return suggestions
