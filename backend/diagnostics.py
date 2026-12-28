"""Bounded frozen-bundle smoke check; never downloads models or uses user data."""
from __future__ import annotations
import json
import tempfile
import time
from pathlib import Path

def run_self_test(report_path: str) -> int:
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication
    from backend.paths import bundled_ollama_dir, resource_dir
    from backend.runtime_manager import OllamaRuntimeManager
    from backend.storage import LocalStore
    from backend.data_protection import DataProtection
    from backend.version import app_version
    from ui.main_window import MainWindow
    from ui.first_run import FirstRunWizard
    from backend import network_guard

    report = {'version': app_version(), 'real_inference_tested': False}
    runtime = None
    try:
        app = QApplication.instance() or QApplication([])
        app.setQuitOnLastWindowClosed(False)
        with tempfile.TemporaryDirectory(prefix='evo-ai-smoke-') as tmp:
            profile = Path(tmp)/'profile'
            store = LocalStore(profile / 'evo_ai.sqlite3')
            store.set_setting('language', 'en')
            runtime = OllamaRuntimeManager(bundled_ollama_dir(), profile / 'models')
            result = runtime.ensure_running()
            report['runtime'] = result.__dict__
            report['database'] = store.integrity_check()
            from backend.missions.repository import MissionRepository
            from backend.missions.permissions import MissionPermissions
            from backend.missions.engine import MissionEngine
            from backend.missions.plans import inventory_plan
            folder=Path(tmp)/'mission-work';folder.mkdir();(folder/'smoke.txt').write_text('Synthetic frozen-bundle test',encoding='utf-8')
            missions=MissionRepository(store);mid=missions.create('Inventory test files',str(folder));missions.save_plan(mid,inventory_plan())
            grants=MissionPermissions(missions)
            for capability in ('read','create'):grants.grant(mid,capability,confirmed=True)
            missions.approve(mid);engine=MissionEngine(missions,mid);engine.run()
            report['mission_output_waited_for_review']=not (folder/'evo-inventory.md').exists() and missions.get(mid)['state']=='Waiting for Approval'
            engine.approve_output(1,confirmed=True);engine.run()
            report['mission_foundation']=missions.get(mid)['state']=='Completed' and (folder/'evo-inventory.md').is_file()
            report['icon_loaded'] = not QIcon(str(resource_dir() / 'assets' / 'evo-ai-icon-512.png')).isNull()
            # Runtime is already ready; the window exercises refresh ownership.
            protection = DataProtection(profile)
            window = MainWindow(store, runtime_manager=runtime, data_protection=protection)
            window.show()
            wizard = FirstRunWizard(window, protection)
            report['onboarding_pages'] = len(wizard.pageIds())
            wizard.reject()
            from PySide6.QtGui import QFontDatabase
            report['bundled_fonts_loaded']='Noto Sans' in QFontDatabase.families()
            report['cjk_font_loaded']='Noto Sans CJK SC' in QFontDatabase.families()
            report['interface_language']=window.lang
            report['application_layout']='LTR' if window.layoutDirection().name=='LeftToRight' else 'RTL'
            report['product_pages']=[]
            for page in ('models','memory','projects','notes','tasks','documents','code','images','roleplay','settings','downloads','missions','chat'):
                window.navigate(page)
                report['product_pages'].append(page)
            library=window.pages['models']
            library.origin.setCurrentText('Hugging Face')
            report['hf_count']=sum((m.get('ollama_tag') or '').startswith('hf.co/') for m in library.registry.entries)
            report['model_count']=len(library.registry.entries)
            report['hf_metadata']=(resource_dir()/'assets'/'hf-metadata.json').is_file()
            report['picker_ready']=bool(library.pick and library.action.isEnabled())
            library.origin.setCurrentText('All sources')
            deadline = time.monotonic() + 25
            timer = QTimer()
            timer.setInterval(100)
            def finish():
                active = [window.runtime_worker, window.model_worker]
                if any(worker and worker.isRunning() for worker in active):
                    if time.monotonic() > deadline:
                        report['worker_timeout'] = True
                    else:
                        return
                window.close()
                if not window.isVisible():
                    timer.stop()
                    app.quit()
            timer.timeout.connect(finish)
            timer.start()
            app.exec()
            report['window_closed'] = not window.isVisible()
            report['passed'] = bool(report['hf_metadata'] and report['hf_count']>=13 and result.available and report['database']['ok'] and report['icon_loaded'] and report['window_closed'] and report['bundled_fonts_loaded'] and report['cjk_font_loaded'] and report['interface_language']=='en' and report['application_layout']=='LTR' and len(report['product_pages'])==13 and report['onboarding_pages'] == 3 and report['mission_foundation'] and report['mission_output_waited_for_review'] and not report.get('worker_timeout'))
    except Exception as exc:
        report.update(passed=False, error=str(exc))
    finally:
        if runtime:
            runtime.stop()
        network_guard.disable()
    Path(report_path).write_text(json.dumps(report, indent=2), encoding='utf-8')
    return 0 if report.get('passed') else 1
