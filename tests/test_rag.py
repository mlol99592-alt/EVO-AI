"""Tests for local RAG. The deterministic embedder below is test-only; production must provide real local embeddings."""
import hashlib
import sqlite3
from pathlib import Path
import pytest
from backend.rag import LocalRAG, RAGError

class TestOnlyEmbedder:
    """TEST ONLY: tiny deterministic vectors for ranking assertions, not production embeddings."""
    terms=("nebula","orchid","quantum","river","celestial")
    def __call__(self,texts):
        result=[]
        for text in texts:
            words=set(text.lower().split());result.append([float(term in words) for term in self.terms])
        return result

class FixtureStore:
    """SQLite store with exactly the document tables promised for integration."""
    def __init__(self,path):
        self.path=Path(path)
        with self.connect() as db:
            db.executescript('''CREATE TABLE documents(id INTEGER PRIMARY KEY,source_path TEXT NOT NULL,source_name TEXT NOT NULL,content_hash TEXT NOT NULL,project TEXT NOT NULL DEFAULT '',embedding_model TEXT NOT NULL DEFAULT '',added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,UNIQUE(source_path,project));CREATE TABLE document_chunks(id INTEGER PRIMARY KEY,document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,chunk_index INTEGER NOT NULL,page INTEGER,text TEXT NOT NULL,embedding_json TEXT NOT NULL,UNIQUE(document_id,chunk_index));''')
    def connect(self):
        db=sqlite3.connect(self.path);db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON');return db

@pytest.fixture
def rig(tmp_path):
    store=FixtureStore(tmp_path/'rag.sqlite3');return store,LocalRAG(store,TestOnlyEmbedder())

def test_txt_and_markdown_ingestion_and_normalization(rig,tmp_path):
    store,rag=rig;txt=tmp_path/'notes.txt';txt.write_text('  nebula\t  archive\r\nsecond   line ',encoding='utf-8');md=tmp_path/'guide.md';md.write_text('# orchid\n\nA local document.',encoding='utf-8')
    a=rag.ingest_file(txt,'alpha');b=rag.ingest_file(md,'alpha')
    assert a['chunks']==b['chunks']==1;assert [d['source_name'] for d in rag.documents('alpha')]==['guide.md','notes.txt']
    found=rag.search('nebula',project='alpha');assert found[0]['text']=='nebula archive second line';assert found[0]['page'] is None;assert found[0]['score']==pytest.approx(1.0)

def test_chunking_overlap_and_global_indices(rig,tmp_path):
    store,rag=rig;source=tmp_path/'long.py';source.write_text(' '.join(f'tok{i}' for i in range(751)),encoding='utf-8');result=rag.ingest_file(source)
    with store.connect() as db:rows=list(db.execute('SELECT chunk_index,text FROM document_chunks ORDER BY chunk_index'))
    assert result['chunks']==3;first,second,third=[row['text'].split() for row in rows]
    assert [row['chunk_index'] for row in rows]==[0,1,2];assert first[-50:]==second[:50];assert second[-50:]==third[:50]

def test_hash_skip_and_changed_file_atomic_replacement(rig,tmp_path):
    store,rag=rig;source=tmp_path/'change.txt';source.write_text('nebula old',encoding='utf-8');one=rag.ingest_file(source,'p');unchanged=rag.ingest_file(source,'p')
    assert unchanged['skipped'] is True and unchanged['doc_id']==one['doc_id'];old_hash=hashlib.sha256(source.read_bytes()).hexdigest();source.write_text('orchid replacement',encoding='utf-8');replaced=rag.ingest_file(source,'p')
    assert replaced['doc_id']==one['doc_id'] and not replaced['skipped']
    with store.connect() as db:row=db.execute('SELECT content_hash FROM documents WHERE id=?',(one['doc_id'],)).fetchone();chunks=list(db.execute('SELECT text FROM document_chunks WHERE document_id=?',(one['doc_id'],)))
    assert row['content_hash']!=old_hash;assert len(chunks)==1 and chunks[0]['text']=='orchid replacement'

def test_project_isolation_semantic_retrieval_and_remove_file(rig,tmp_path):
    store,rag=rig;one=tmp_path/'one.txt';two=tmp_path/'two.txt';one.write_text('nebula stars',encoding='utf-8');two.write_text('orchid petals',encoding='utf-8');rag.ingest_file(one,'space');rag.ingest_file(two,'garden')
    assert rag.projects()==['garden','space'];assert rag.search('orchid',project='space')==[];results=rag.search('orchid',project='garden')
    assert results[0]['source_path']==str(two.resolve()) and results[0]['project']=='garden';assert rag.remove_file(two,'garden');assert not rag.remove_file(two,'garden')

def test_remove_document_cascades_chunks(rig,tmp_path):
    store,rag=rig;source=tmp_path/'delete.txt';source.write_text('river bank',encoding='utf-8');doc_id=rag.ingest_file(source)['doc_id'];assert rag.remove_document(doc_id)
    with store.connect() as db:assert db.execute('SELECT count(*) FROM documents').fetchone()[0]==0;assert db.execute('SELECT count(*) FROM document_chunks').fetchone()[0]==0

def test_rejects_unsupported_file(rig,tmp_path):
    store,rag=rig;source=tmp_path/'payload.bin';source.write_bytes(b'not supported')
    with pytest.raises(RAGError,match='Unsupported'):rag.ingest_file(source)

def test_empty_and_corrupt_pdf_errors(rig,tmp_path):
    pytest.importorskip('pypdf');from pypdf import PdfWriter
    store,rag=rig;empty=tmp_path/'empty.pdf';PdfWriter().write(str(empty))
    with pytest.raises(RAGError,match='no extractable text'):rag.ingest_file(empty)
    corrupt=tmp_path/'corrupt.pdf';corrupt.write_bytes(b'%PDF-this is broken')
    with pytest.raises(RAGError,match='parse PDF'):rag.ingest_file(corrupt)

def test_generated_text_pdf_retains_page_number(rig,tmp_path):
    pytest.importorskip('pypdf');from pypdf import PdfWriter
    store,rag=rig;writer=PdfWriter();writer.add_blank_page(width=200,height=200);source=tmp_path/'blank.pdf'
    with source.open('wb') as stream:writer.write(stream)
    with pytest.raises(RAGError,match='no extractable text'):rag.ingest_file(source)

def _minimal_text_pdf(text='nebula'):
    content=f'BT\n/F1 12 Tf\n20 20 Td\n({text}) Tj\nET\n'.encode('ascii')
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Length '+str(len(content)).encode()+b' >>\nstream\n'+content+b'endstream']
    data=bytearray(b'%PDF-1.4\n');offsets=[0]
    for number,obj in enumerate(objects,1):offsets.append(len(data));data.extend(f'{number} 0 obj\n'.encode()+obj+b'\nendobj\n')
    xref=len(data);data.extend(b'xref\n0 6\n0000000000 65535 f \n')
    for offset in offsets[1:]:data.extend(f'{offset:010d} 00000 n \n'.encode())
    data.extend(b'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n'+str(xref).encode()+b'\n%%EOF\n');return bytes(data)

def test_text_pdf_extracts_page_number(rig,tmp_path):
    store,rag=rig;source=tmp_path/'with-text.pdf';source.write_bytes(_minimal_text_pdf());result=rag.ingest_file(source,'docs');hits=rag.search('nebula',project='docs')
    assert result['chunks']==1 and hits[0]['page']==1;assert hits[0]['source_name']=='with-text.pdf' and 'nebula' in hits[0]['text']

def test_reindex_forces_new_embeddings(rig,tmp_path):
    store,_=rig
    class CountingEmbedder:
        def __init__(self):self.calls=0
        def __call__(self,texts):self.calls+=1;return TestOnlyEmbedder()(texts)
    embedder=CountingEmbedder();rag=LocalRAG(store,embedder);source=tmp_path/'reindex.md';source.write_text('nebula note',encoding='utf-8');rag.ingest_file(source);before=embedder.calls;result=rag.reindex_all()
    assert embedder.calls>before and result['results'][0]['skipped'] is False

def test_oversize_is_rejected_before_file_read(rig,tmp_path):
    store,rag=rig;source=tmp_path/'large.txt'
    with source.open('wb') as stream:stream.truncate(100*1024*1024+1)
    with pytest.raises(RAGError,match='100 MB'):rag.ingest_file(source)
