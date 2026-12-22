"""Visible real product window with a dedicated, synthetic QA profile."""
from __future__ import annotations
import argparse,os,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import Qt,QLocale
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon
from backend.storage import LocalStore
from backend.runtime_manager import OllamaRuntimeManager
from backend.data_protection import DataProtection
from backend.ollama import configure_local_endpoint
from backend.paths import resource_dir
from backend import network_guard
from ui.main_window import MainWindow

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--profile',required=True);parser.add_argument('--models',required=True);args=parser.parse_args()
    profile=Path(args.profile).resolve();profile.mkdir(parents=True,exist_ok=True);store=LocalStore(profile/'qa.sqlite3')
    for key,value in [('language','ar'),('first_run_complete','1'),('chat_model','qwen2.5:0.5b'),('embedding_model','all-minilm:latest'),('num_predict','160'),('compute_mode','cpu')]:store.set_setting(key,value)
    if not store.messages(store.conversations()[0]['id']):
        cid=store.conversations()[0]['id'];store.rename_conversation(cid,'A multilingual workspace');store.pin_conversation(cid,True);store.set_setting('last_conversation_id',cid)
        store.add_message(cid,'user','Can this workspace display العربية, 日本語, 中文 and 한국어?')
        store.add_message(cid,'assistant','Yes. The application controls remain in English.\n\nمرحبا بك في مساحة عملك.\n\n日本語 · 中文 · 한국어\n\n### A small example\n\n```python\nprint("Hello · مرحبا · こんにちは")\n```')
        for title in ('Plan a local project','Understand the model library','A focused writing session'):store.create_conversation(title)
    QLocale.setDefault(QLocale(QLocale.Language.English,QLocale.Country.UnitedStates));QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs,True)
    app=QApplication([]);app.setApplicationName('EVO AI QA');app.setLayoutDirection(Qt.LayoutDirection.LeftToRight);app.setWindowIcon(QIcon(str(resource_dir()/'assets/evo-ai-icon-512.png')))
    network_guard.enable();configure_local_endpoint('http://127.0.0.1:11459')
    runtime=OllamaRuntimeManager(resource_dir()/'build/windows/runtime/ollama',Path(args.models),port=11459,compute_mode='cpu',startup_timeout=30)
    try:
        window=MainWindow(store,runtime,DataProtection(profile));window.setWindowTitle('EVO AI 0.5 — QA profile');window.resize(1260,840);window.show();result=app.exec()
        (profile/'session-result.json').write_text(json.dumps({'window_closed':not window.isVisible(),'remaining_workers':len(window._threads),'interface_language':window.lang,'layout':'LTR','profile_integrity':store.integrity_check()},indent=2),encoding='utf-8')
        return result
    finally:runtime.stop();network_guard.disable()

if __name__=='__main__':raise SystemExit(main())
