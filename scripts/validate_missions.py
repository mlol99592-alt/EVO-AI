"""Genuine local mission integration in a disposable profile, never download weights.

Uses actual Qt background workers and reviewed actions on synthetic files.
Screenshots document the test profile, not ordinary user data.
"""
from __future__ import annotations
import argparse,contextlib,hashlib,json,os,subprocess,sys,tempfile,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from backend.ollama import configure_local_endpoint,OllamaBackend
from backend.runtime_manager import OllamaRuntimeManager
from backend.storage import LocalStore
from backend.missions.plans import validate_plan
from backend import network_guard
from ui.main_window import MainWindow

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--models',required=True);parser.add_argument('--report',required=True);parser.add_argument('--previews',required=True);parser.add_argument('--port',type=int,default=11469);parser.add_argument('--offscreen',action='store_true');args=parser.parse_args()
    if args.offscreen:os.environ['QT_QPA_PLATFORM']='offscreen'
    output=Path(args.report).resolve();output.parent.mkdir(parents=True,exist_ok=True);previews=Path(args.previews).resolve();previews.mkdir(parents=True,exist_ok=True)
    app=QApplication([]);app.setQuitOnLastWindowClosed(False);window=None;runtime=None;report={'real_inference':True,'compute_mode':'cpu','model':'qwen2.5:0.5b','os_network_disconnected':False,'test_profile':'disposable synthetic data','phases':{}}
    temporary=tempfile.TemporaryDirectory(prefix='evo-missions-real-')
    log=open(str(output)+'.runtime.log','w',encoding='utf-8');ticks=[];timer=QTimer();timer.setInterval(20);timer.timeout.connect(lambda:ticks.append(time.monotonic()));timer.start()
    def spawn(**kwargs):kwargs.update(stdout=log,stderr=log);return subprocess.Popen(**kwargs)
    def pump(predicate,timeout=180):
        end=time.monotonic()+timeout;stable=None
        while time.monotonic()<end:
            app.processEvents();time.sleep(.01)
            if predicate():
                stable=stable or time.monotonic()
                if time.monotonic()-stable>.12:return
            else:stable=None
        raise TimeoutError('Mission integration timed out.')
    try:
        network_guard.enable();configure_local_endpoint(f'http://127.0.0.1:{args.port}')
        runtime=OllamaRuntimeManager(Path(__file__).resolve().parents[1]/'build/windows/runtime/ollama',Path(args.models),port=args.port,process_factory=spawn,compute_mode='cpu')
        status=runtime.ensure_running();report['runtime']=status.__dict__;assert status.available and status.managed
        assert report['model'] in OllamaBackend().list_models(),'Preinstalled test model required. No download is attempted.'
        # Keep the test DB alive until window/worker cleanup, even on failure.
        with contextlib.nullcontext(temporary.name) as temp:
            base=Path(temp);root=base/'authorized-files';root.mkdir();source=root/'observatory.txt';original='The observatory opens at 9 AM. The telescope is violet.\nيفتح المرصد الساعة 9 AM.';source.write_text(original,encoding='utf-8')
            store=LocalStore(base/'profile'/'evo.sqlite3');store.set_setting('language','ar');store.set_setting('first_run_complete','1');window=MainWindow(store,runtime);window.setWindowTitle('EVO AI 0.6 — Mission QA');window.show();window.resize(1380,950)
            pump(lambda:bool(window.inventory) and not window._threads and not window._loading_chat)
            window.navigate('missions');page=window.pages['missions']
            def select(mid):
                page.selected=mid;page._request+=1;page.refresh();pump(lambda:page.snapshot and page.snapshot[0]['id']==mid and not page._refreshing)
            def idle():return window.mission_worker is None and not page._refreshing
            def reviewed_run(mid):
                select(mid);page.read.setChecked(True);page.create.setChecked(True);page.approve_run();pump(idle)
                for _ in range(12):
                    state=window.missions.get(mid)['state']
                    if state in ('Completed','Failed','Cancelled'):break
                    rows=window.missions.steps(mid);pending=next((r for r in rows if r['state']=='Awaiting Approval'),None)
                    if not pending:break
                    page.refresh();pump(lambda:not page._refreshing and page.snapshot[1][pending['position']]['state']=='Awaiting Approval')
                    page.steps.setCurrentItem(page.steps.topLevelItem(pending['position']));page.show_step()
                    assert not (root/pending['intent']['path']).exists(),'Output exists before its preview was approved.'
                    window.grab().save(str(previews/'mission-output-preview-dark.png'))
                    page.approve_output.click();pump(idle)
                return window.missions.evidence(mid)
            mid=window.missions.create('List the selected folder using list_files path ., create evo-inventory.md using that result, then verify_file contains # File inventory. Use the three-step inventory example. Do not read or change other files.',str(root),model=report['model'])
            select(mid);page.start_worker('plan');pump(idle)
            planned=window.missions.get(mid);report['phases']['ai_planning']={'state':planned['state'],'error':planned['error'],'plan':planned['plan']}
            if planned['state']=='Ready' and not planned['plan'].get('questions'):
                validate_plan(planned['plan'])
                # Test authorization is narrowly limited to this known synthetic output.
                if all(s['args'].get('path','.') in ('.','evo-inventory.md') for s in planned['plan']['steps']):
                    report['phases']['planned_execution']=reviewed_run(mid)
            draft={'version':1,'summary':'Create a reviewed Arabic report from an authorized note','questions':[],'steps':[
                {'id':'note','title':'Read the authorized observatory note','tool':'read_text','args':{'path':'observatory.txt'}},
                {'id':'draft','title':'Draft the Arabic report locally','tool':'draft_text','args':{'instruction':'اكتب فقرة قصيرة باللغة العربية تلخص الملاحظة. اذكر وقت الافتتاح حرفياً بالشكل 9 AM. أعد الفقرة فقط.','sources':['note']}},
                {'id':'save','title':'Preview and create observatory-report.md','tool':'create_text','args':{'path':'observatory-report.md','source':'draft'}},
                {'id':'check','title':'Verify saved report and required time','tool':'verify_file','args':{'path':'observatory-report.md','contains':['9 AM']}},
            ]}
            draft_id=window.missions.create('Write a short Arabic report using observatory.txt.',str(root),model=report['model']);window.missions.save_plan(draft_id,draft)
            report['phases']['reviewed_plan_real_drafting']=reviewed_run(draft_id)
            assert window.missions.get(draft_id)['state']=='Completed',window.missions.get(draft_id)['error']
            artifact=root/'observatory-report.md';report['artifact']={'text':artifact.read_text(encoding='utf-8'),'bytes':artifact.stat().st_size,'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest()}
            assert any('\u0600'<=c<='\u06ff' for c in report['artifact']['text']),'Arabic drafting was not demonstrated.'
            assert source.read_text(encoding='utf-8')==original;report['source_unchanged']=True
            window.grab().save(str(previews/'mission-completed-dark.png'));store.set_setting('theme','light');window.apply_appearance();app.processEvents();window.grab().save(str(previews/'mission-completed-light.png'))
            window.resize(960,720);app.processEvents();window.grab().save(str(previews/'mission-compact-light.png'));report['compact_size']=[window.width(),window.height()]
            report['interface_language']=window.lang;report['ui_timer_ticks']=len(ticks);report['integrity']=store.integrity_check();window.close();pump(lambda:not window.isVisible());report['window_closed']=True;report['remaining_workers']=len(window._threads)
        report['passed']=bool(report['integrity']['ok'] and report['window_closed'] and not report['remaining_workers'] and report['phases'].get('planned_execution',{}).get('mission',{}).get('state')=='Completed')
    except Exception as exc:report['passed']=False;report['error']=str(exc)
    finally:
        if window and window.isVisible():
            try:window.close();pump(lambda:not window.isVisible(),20)
            except Exception as exc:report['cleanup_error']=str(exc)
        if runtime:runtime.stop();report['managed_runtime_stopped']=runtime.process is None
        timer.stop();network_guard.disable();log.close();output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=True,indent=2))
        if not window or not window.isVisible():temporary.cleanup()
    return 0 if report.get('passed') else 1

if __name__=='__main__':raise SystemExit(main())
