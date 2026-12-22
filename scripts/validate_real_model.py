"""Opt-in real integration run. Downloads only with --download-models.

Uses a dedicated test profile/port, never the user's ordinary Ollama service.
"""
from __future__ import annotations
import argparse
import json
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend import network_guard
from backend.runtime_manager import OllamaRuntimeManager
from backend.ollama import OllamaBackend
from backend.storage import LocalStore
from backend.rag import LocalRAG
from backend.memory import MemoryService

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--profile', required=True)
    parser.add_argument('--report', required=True)
    parser.add_argument('--download-models', action='store_true')
    args = parser.parse_args()
    profile = Path(args.profile).resolve()
    profile.mkdir(parents=True, exist_ok=True)
    runtime_dir = Path(__file__).resolve().parents[1] / 'build/windows/runtime/ollama'
    api = OllamaBackend('http://127.0.0.1:11439', timeout=300)
    manager = OllamaRuntimeManager(runtime_dir, profile / 'models', port=11439, startup_timeout=30)
    report = {'chat_model': 'qwen2.5:0.5b', 'embedding_model': 'all-minilm:latest', 'os_network_disconnected': False}
    try:
        network_guard.enable()
        result = manager.ensure_running()
        report['startup'] = result.__dict__
        if not result.available or not result.managed:
            raise RuntimeError('A private bundled runtime could not start: ' + result.message)
        for tag in (report['chat_model'], report['embedding_model']):
            if tag not in api.list_models():
                if not args.download_models:
                    raise RuntimeError('Test model missing; opt in with --download-models')
                status = None
                for event in api.pull_model(tag, confirmed_by_user=True):
                    message = event.get('status')
                    if message != status:
                        print(tag, message, flush=True)
                        status = message
        report['model_downloads'] = 'confirmed present after real pulls'
        # Restart to exercise process cleanup and persisted weights. Broken
        # proxies block ordinary outbound HTTP(S) in the child during inference.
        manager.stop()
        original = {key: os.environ.get(key) for key in ('HTTP_PROXY', 'HTTPS_PROXY')}
        os.environ.update(HTTP_PROXY='http://127.0.0.1:9', HTTPS_PROXY='http://127.0.0.1:9')
        try:
            restarted = manager.ensure_running()
            if not restarted.available:
                raise RuntimeError(restarted.message)
            report['restart'] = restarted.__dict__
            parts = list(api.chat_stream(report['chat_model'], [{'role': 'user', 'content': 'Reply with a short hello.'}], temperature=0, options={'num_predict':48, 'num_ctx':2048}))
            if not ''.join(parts).strip():
                raise RuntimeError('Empty real-model response')
            report['stream_chunks'] = len(parts)
            report['response'] = ''.join(parts)
            store = LocalStore(profile / 'integration.sqlite3')
            cid = store.conversations()[0]['id']
            store.add_message(cid, 'user', 'Reply with a short hello.')
            store.add_message(cid, 'assistant', report['response'])
            reopened = LocalStore(store.path)
            assert reopened.messages(cid)[-1]['content'] == report['response']
            report['chat_persistence'] = True
            embed = lambda texts: api.embed(report['embedding_model'], texts)
            memories = MemoryService(store, lambda text: embed([text])[0], report['embedding_model'])
            try:
                memories.add('My favorite color is violet.', approved=False)
                raise AssertionError('Unapproved memory was stored')
            except PermissionError:
                pass
            memories.add('My favorite color is violet.', approved=True)
            assert MemoryService(reopened, lambda text: embed([text])[0], report['embedding_model']).search('favorite color')
            report['memory_approval_and_retrieval'] = True
            note = profile / 'integration-note.txt'
            note.write_text('The EVO test observatory opens at 9 AM. Its telescope is violet.', encoding='utf-8')
            rag = LocalRAG(store, embed)
            rag.ingest_file(note, 'integration')
            hits = rag.search('When does the observatory open?', project='integration')
            assert hits and '9 AM' in hits[0]['text']
            report['real_embedding_dimensions'] = len(embed(['hello'])[0])
            report['rag_retrieval'] = True
            report['database_integrity'] = reopened.integrity_check()
            report['python_network_guard'] = network_guard.is_enabled()
            report['python_blocked_attempts'] = network_guard.blocked_attempts()
            report['passed'] = report['database_integrity']['ok']
        finally:
            for key, value in original.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
    except Exception as exc:
        report.update(passed=False, error=str(exc))
    finally:
        manager.stop()
        report['managed_process_stopped'] = manager.process is None
        network_guard.disable()
        Path(args.report).write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2), flush=True)
    return 0 if report.get('passed') else 1

if __name__ == '__main__':
    raise SystemExit(main())
