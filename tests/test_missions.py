"""Real filesystem/state recovery tests for the mission foundation, no cloud."""
import copy,json,threading,time
from pathlib import Path
import pytest
from backend.storage import LocalStore
from backend.missions.repository import MissionRepository
from backend.missions.permissions import MissionPermissions
from backend.missions.plans import inventory_plan,validate_plan,relative_path
from backend.missions.engine import MissionEngine
from backend.missions.tools import MissionTools
from backend.missions.planner import LocalMissionModel
from backend.ollama import BackendError

@pytest.fixture
def mission(tmp_path):
    store=LocalStore(tmp_path/'profile'/'data.sqlite3');root=tmp_path/'work';root.mkdir();(root/'notes.txt').write_text('日本語 · العربية\nProject opens at 9 AM.',encoding='utf-8')
    repo=MissionRepository(store);mid=repo.create('Make a folder inventory',str(root),'Observatory','test');repo.save_plan(mid,inventory_plan())
    return repo,mid,root

def approve(repo,mid):
    permissions=MissionPermissions(repo)
    for cap in ('read','create'):permissions.grant(mid,cap,confirmed=True)
    repo.approve(mid)

def finish_inventory(repo,mid):
    engine=MissionEngine(repo,mid);engine.run();assert repo.get(mid)['state']=='Waiting for Approval'
    engine.approve_output(1,confirmed=True);MissionEngine(repo,mid).run()

def test_real_inventory_preview_approval_verification_and_reopen(mission):
    repo,mid,root=mission;approve(repo,mid);engine=MissionEngine(repo,mid);engine.run()
    assert not (root/'evo-inventory.md').exists()
    assert repo.steps(mid)[1]['state']=='Awaiting Approval'
    assert 'notes.txt' in repo.steps(mid)[1]['result']['text']
    with pytest.raises(PermissionError):engine.approve_output(1)
    engine.approve_output(1,confirmed=True);engine.run()
    assert repo.get(mid)['state']=='Completed' and (root/'evo-inventory.md').read_text(encoding='utf-8').startswith('# File inventory')
    reopened=MissionRepository(LocalStore(repo.store.path));assert reopened.get(mid)['project']=='Observatory'
    assert reopened.steps(mid)[2]['result']['verification']=='Passed'
    assert any(e['kind']=='verification' for e in reopened.events(mid))
    with pytest.raises(PermissionError):MissionPermissions(repo).check(mid,'read','notes.txt')

def test_no_implicit_permissions_and_revocation(mission):
    repo,mid,root=mission;repo.approve(mid);MissionEngine(repo,mid).run()
    assert repo.get(mid)['state']=='Waiting for Approval' and repo.steps(mid)[0]['state']=='Pending'
    with pytest.raises(PermissionError):MissionPermissions(repo).grant(mid,'read')
    approve(repo,mid);MissionPermissions(repo).revoke(mid)
    assert repo.get(mid)['state']=='Paused'
    with pytest.raises(PermissionError):MissionPermissions(repo).check(mid,'read','notes.txt')
    assert list(root.iterdir())==[root/'notes.txt']

@pytest.mark.parametrize('path',['../outside.txt','C:/Windows/a.txt','/root/a.txt','\\\\server\\share\\a.txt','a/../b.txt','.env','a/.git/config','a.txt:stream','CON.txt','a/','a\\..\\b.txt','a\nname.txt','file.','file '])
def test_paths_reject_traversal_hidden_ads_reserved_and_absolute(path):
    with pytest.raises(ValueError):relative_path(path)

@pytest.mark.parametrize('tool,args',[('shell',{'command':'whoami'}),('read_text',{'path':'notes.txt','command':'whoami'}),('create_text',{'path':'run.ps1','source':'files'})])
def test_model_cannot_invent_execution_tools_or_extra_args(tool,args):
    plan=inventory_plan();plan['steps'][1]['tool']=tool;plan['steps'][1]['args']=args
    with pytest.raises((ValueError,TypeError)):validate_plan(plan)

def test_plan_requires_output_checks_prior_sources_and_explicit_questions():
    plan=inventory_plan();plan['steps'].pop()
    with pytest.raises(ValueError,match='verify_file'):validate_plan(plan)
    plan=inventory_plan();plan['steps'][1]['args']['source']='future'
    with pytest.raises(ValueError):validate_plan(plan)
    questions={'version':1,'summary':'Need a supported input format','questions':['Export the workbook to CSV first.'],'steps':[]}
    assert validate_plan(questions)==questions

def test_stale_plan_approval_never_executes(mission):
    repo,mid,root=mission;approve(repo,mid);changed=inventory_plan();changed['summary']='Changed after approval'
    with repo.store.connect() as db:db.execute('UPDATE missions SET plan_json=? WHERE id=?',(json.dumps(changed),mid))
    with pytest.raises(PermissionError):MissionEngine(repo,mid).run()
    assert not (root/'evo-inventory.md').exists()

def test_existing_file_is_never_overwritten_even_after_preview(mission):
    repo,mid,root=mission;approve(repo,mid);engine=MissionEngine(repo,mid);engine.run();engine.approve_output(1,confirmed=True)
    path=root/'evo-inventory.md';path.write_text('User work',encoding='utf-8');engine.run()
    assert path.read_text()=='User work' and repo.get(mid)['state']=='Failed'

def test_symlink_or_junction_retargeting_is_refused(mission,tmp_path):
    repo,mid,root=mission;approve(repo,mid);outside=tmp_path/'outside';outside.mkdir();(outside/'secret.txt').write_text('private')
    try:(root/'linked').symlink_to(outside,target_is_directory=True)
    except OSError:pytest.skip('Windows symlink privileges unavailable')
    with pytest.raises(PermissionError):MissionPermissions(repo).check(mid,'read','linked/secret.txt')
    assert 'linked' not in MissionTools(MissionPermissions(repo),mid).listing('.')['text']

def test_grant_cannot_follow_replaced_root(mission):
    repo,mid,root=mission;approve(repo,mid);root.rename(root.with_name('old'));root.mkdir()
    with pytest.raises(PermissionError):MissionPermissions(repo).check(mid,'read','new.txt')

def test_profile_root_is_never_granted(mission):
    repo,mid,root=mission
    with repo.store.connect() as db:db.execute('UPDATE missions SET root=? WHERE id=?',(str(repo.store.path.parent),mid))
    with pytest.raises(PermissionError):MissionPermissions(repo).grant(mid,'read',confirmed=True)

def test_live_owner_prevents_parallel_execution_and_false_recovery(mission):
    repo,mid,root=mission;approve(repo,mid);token=repo.claim(mid)
    try:
        assert repo.recover()==[] and repo.get(mid)['state']=='Running'
        with pytest.raises(RuntimeError,match='Another mission'):repo.claim(mid)
    finally:repo.state(mid,token,'Paused');repo.release(mid,token)

def crashed_write(repo,mid,*,create=True):
    approve(repo,mid);engine=MissionEngine(repo,mid);engine.run();engine.approve_output(1,confirmed=True);token=repo.claim(mid)
    row=repo.steps(mid)[1];repo.step(mid,token,1,state='Running',start=True)
    if create:MissionTools(MissionPermissions(repo),mid).create(row['intent'],row['result']['text'])
    with repo.store.connect() as db:db.execute('UPDATE mission_owner SET pid=-1,process_created=0')
    assert repo.recover()==[mid]
    return row

def test_crash_after_write_requires_explicit_hash_reconciliation_and_never_replays(mission):
    repo,mid,root=mission;crashed_write(repo,mid);path=root/'evo-inventory.md';original=path.read_bytes();stamp=path.stat().st_mtime_ns
    assert repo.steps(mid)[1]['state']=='Interrupted' and repo.get(mid)['state']=='Paused'
    with pytest.raises(PermissionError):MissionPermissions(repo).check(mid,'read','notes.txt')
    approve(repo,mid);MissionEngine(repo,mid).run();assert repo.get(mid)['state']=='Waiting for Approval'
    assert path.stat().st_mtime_ns==stamp and path.read_bytes()==original
    engine=MissionEngine(repo,mid);engine.reconcile(1);assert repo.steps(mid)[1]['state']=='Done'
    engine.run();assert repo.get(mid)['state']=='Completed' and path.stat().st_mtime_ns==stamp

def test_uncertain_write_without_file_is_not_automatically_retried(mission):
    repo,mid,root=mission;crashed_write(repo,mid,create=False);approve(repo,mid)
    engine=MissionEngine(repo,mid);engine.run();engine.reconcile(1)
    assert repo.get(mid)['state']=='Waiting for Approval' and not (root/'evo-inventory.md').exists()

def draft_plan(output='report.md'):
    return {'version':1,'summary':'Draft from the selected note','questions':[],'steps':[
        {'id':'input','title':'Read notes','tool':'read_text','args':{'path':'notes.txt'}},
        {'id':'draft','title':'Draft a local report','tool':'draft_text','args':{'instruction':'Summarize the note in Arabic.','sources':['input']}},
        {'id':'save','title':'Save reviewed report','tool':'create_text','args':{'path':output,'source':'draft'}},
        {'id':'check','title':'Verify saved report','tool':'verify_file','args':{'path':output,'contains':[]}},
    ]}

class DraftModel:
    entered=None;release=None;calls=0
    def __init__(self,model,cancel):self.cancel=cancel
    def stop(self):self.cancel.set()
    def draft(self,instruction,sources):
        type(self).calls+=1
        if self.entered:
            self.entered.set()
            while not self.cancel.is_set() and not self.release.is_set():time.sleep(.005)
        if self.cancel.is_set():raise InterruptedError()
        return 'يفتح المشروع الساعة التاسعة.\n'

def test_pause_resume_and_cancel_stop_background_drafting_without_file_side_effects(mission):
    repo,mid,root=mission;repo.save_plan(mid,draft_plan());approve(repo,mid)
    DraftModel.entered=threading.Event();DraftModel.release=threading.Event();engine=MissionEngine(repo,mid,model_factory=DraftModel);thread=threading.Thread(target=engine.run);thread.start()
    assert DraftModel.entered.wait(3);engine.stop();thread.join(5);assert not thread.is_alive()
    assert repo.get(mid)['state']=='Paused' and not (root/'report.md').exists()
    DraftModel.entered=None;DraftModel.release=None
    next_engine=MissionEngine(repo,mid,model_factory=DraftModel);next_engine.run();assert repo.get(mid)['state']=='Waiting for Approval'
    assert 'التاسعة' in repo.steps(mid)[2]['result']['text']
    next_engine.stop('cancel');assert repo.get(mid)['state']=='Cancelled'
    with pytest.raises(ValueError):next_engine.run()
    assert not (root/'report.md').exists()

def test_revocation_during_work_stops_before_next_action(mission):
    repo,mid,root=mission;repo.save_plan(mid,draft_plan());approve(repo,mid)
    DraftModel.entered=threading.Event();DraftModel.release=threading.Event();engine=MissionEngine(repo,mid,model_factory=DraftModel);thread=threading.Thread(target=engine.run);thread.start();assert DraftModel.entered.wait(3)
    MissionPermissions(repo).revoke(mid);DraftModel.release.set();thread.join(5)
    DraftModel.entered=None;DraftModel.release=None
    assert not thread.is_alive() and repo.get(mid)['state']=='Paused' and not (root/'report.md').exists()

def test_bounded_retries_and_failed_verification_are_never_success(mission):
    repo,mid,root=mission;repo.save_plan(mid,draft_plan());approve(repo,mid)
    class Broken(DraftModel):
        calls=0
        def draft(self,*args):type(self).calls+=1;raise BackendError('Transient local error')
    MissionEngine(repo,mid,model_factory=Broken).run()
    assert Broken.calls==2 and repo.get(mid)['state']=='Failed' and repo.steps(mid)[1]['attempts']==2
    MissionEngine(repo,mid,model_factory=Broken).run();assert Broken.calls==2
    second=repo.create('Check JSON',str(root),model='test');repo.save_plan(second,draft_plan('result.json'));approve(repo,second)
    engine=MissionEngine(repo,second,model_factory=DraftModel);engine.run();engine.approve_output(2,confirmed=True);engine.run()
    assert repo.get(second)['state']=='Failed' and (root/'result.json').is_file()

def test_malformed_model_plans_and_remote_models_cannot_execute():
    import threading
    class API:
        def __init__(self,**kw):pass
        def show_model(self,tag):return {'capabilities':['completion']}
        def chat_stream(self,*args,**kw):yield '{"tool":"shell","command":"whoami"}'
    with pytest.raises(ValueError,match='supported mission plan'):LocalMissionModel('local',threading.Event(),API).plan('Run a task')
    class Remote(API):
        def show_model(self,tag):return {'capabilities':['completion'],'remote_host':'https://cloud.invalid'}
    with pytest.raises(ValueError,match='local completion'):LocalMissionModel('remote',threading.Event(),Remote).plan('Do work')

def test_v5_migration_preserves_existing_chats_settings_and_memories(tmp_path):
    store=LocalStore(tmp_path/'profile.sqlite3');cid=store.conversations()[0]['id'];store.add_message(cid,'user','مرحبا · 日本語');store.set_setting('save_history','0')
    from backend.memory import MemoryService
    MemoryService(store).add('Existing approved preference',approved=True)
    with store.connect() as db:
        db.execute('PRAGMA user_version=5')
        for table in ('mission_steps','mission_events','mission_grants','mission_owner','missions'):db.execute('DROP TABLE '+table)
    reopened=LocalStore(store.path)
    assert reopened.messages(cid)[0]['content']=='مرحبا · 日本語' and reopened.get_setting('save_history')=='0'
    assert MemoryService(reopened).list()[0]['text']=='Existing approved preference'
    assert (tmp_path/'backups'/'before-v6.sqlite3').is_file() and reopened.integrity_check()['ok']

def test_trusted_policy_adds_only_mandatory_checks_and_rejects_unsafe_proposals():
    from backend.missions.plans import compile_proposal
    proposal=inventory_plan();proposal['steps'].pop();plan,added=compile_proposal(proposal)
    assert added==1 and plan['steps'][:2]==proposal['steps'] and plan['steps'][2]['tool']=='verify_file'
    assert plan['steps'][2]['args']=={'path':'evo-inventory.md','contains':[]}
    proposal['steps'][1]['args']['path']='../outside.md'
    with pytest.raises(ValueError):compile_proposal(proposal)

def test_partial_write_is_retained_as_uncertain_and_never_replayed(mission,monkeypatch):
    repo,mid,root=mission;approve(repo,mid);engine=MissionEngine(repo,mid);engine.run();engine.approve_output(1,confirmed=True);calls=[]
    def partial(tools,intent,text):
        calls.append(1);(root/intent['path']).write_bytes(b'partial');raise OSError('Simulated interrupted disk write')
    monkeypatch.setattr(MissionTools,'create',partial);engine.run()
    assert repo.get(mid)['state']=='Paused' and repo.steps(mid)[1]['state']=='Interrupted'
    engine.run();engine.reconcile(1);assert calls==[1] and (root/'evo-inventory.md').read_bytes()==b'partial'
    assert repo.get(mid)['state']=='Waiting for Approval'

def test_permission_replacement_does_not_keep_unchecked_capabilities(mission):
    repo,mid,root=mission;approve(repo,mid);permissions=MissionPermissions(repo)
    permissions.replace(mid,['create'],confirmed=True)
    with pytest.raises(PermissionError):permissions.check(mid,'read','notes.txt')
    assert permissions.check(mid,'create','new.md')==root/'new.md'

@pytest.mark.parametrize('name,text',[('credentials.json','{}'),('notes.txt','api_key = private-test-value'),('notes.txt','-----BEGIN PRIVATE KEY-----\nlocal-test-only')])
def test_known_credentials_are_not_returned_to_models(mission,name,text):
    repo,mid,root=mission;approve(repo,mid);(root/name).write_text(text)
    with pytest.raises((PermissionError,ValueError)):MissionTools(MissionPermissions(repo),mid).read(name)

def test_local_planning_can_pause_when_transport_reports_cancellation(mission):
    repo,mid,root=mission;entered=threading.Event()
    class Planner(DraftModel):
        def plan(self,goal):
            entered.set()
            while not self.cancel.is_set():time.sleep(.005)
            raise BackendError('Request was cancelled')
    engine=MissionEngine(repo,mid,model_factory=Planner);thread=threading.Thread(target=engine.plan);thread.start();assert entered.wait(3);engine.stop();thread.join(5)
    assert not thread.is_alive() and repo.get(mid)['state']=='Paused'

def test_replanning_unexecuted_mission_revokes_approval_but_executed_plan_is_immutable(mission):
    repo,mid,root=mission;approve(repo,mid);repo.revise_goal(mid,'A clearer objective','test')
    assert repo.get(mid)['state']=='Planning' and not repo.get(mid)['approved_hash'] and repo.steps(mid)==[]
    with pytest.raises(PermissionError):MissionPermissions(repo).check(mid,'read','notes.txt')
    repo.save_plan(mid,inventory_plan());approve(repo,mid);MissionEngine(repo,mid).run()
    with pytest.raises(ValueError,match='Executed'):repo.revise_goal(mid,'Different goal','test')

def test_mission_history_is_paged_and_recent_events_are_current(mission):
    repo,mid,root=mission
    for i in range(65):repo.create('Task '+str(i),str(root))
    assert len(repo.list())==60 and len(repo.list(offset=60))==6
    for i in range(260):repo.event(mid,'tick',str(i))
    assert len(repo.recent_events(mid))==250 and repo.recent_events(mid)[-1]['message']=='259'
    assert len(repo.evidence(mid)['events'])>260

def test_tool_itself_requires_output_approval_and_program_text_is_never_executed(mission):
    repo,mid,root=mission;approve(repo,mid);tools=MissionTools(MissionPermissions(repo),mid);intent=tools.prepare_create('new.md','Text')
    with pytest.raises(PermissionError):tools.create(intent,'Text')
    marker=root/'executed.txt';code=f"from pathlib import Path\nPath({str(marker)!r}).write_text('ran')\n";(root/'notes.txt').write_text(code)
    plan=inventory_plan();plan['steps'][0]={'id':'files','title':'Read code as text','tool':'read_text','args':{'path':'notes.txt'}}
    for step in plan['steps'][1:]:step['args']['path']='generated.py'
    plan['steps'][2]['args']['contains']=[];repo.save_plan(mid,plan);approve(repo,mid);finish_inventory(repo,mid)
    assert repo.get(mid)['state']=='Completed' and (root/'generated.py').read_text()==code and not marker.exists()

def test_explicit_run_limit_prevents_any_action(mission):
    repo,mid,root=mission;approve(repo,mid)
    with repo.store.connect() as db:db.execute('UPDATE missions SET runs=20 WHERE id=?',(mid,))
    with pytest.raises(RuntimeError,match='20 runs'):MissionEngine(repo,mid).run()
    assert not (root/'evo-inventory.md').exists()

def test_structured_planner_repairs_invalid_reference_once_without_executing_tools():
    class API:
        calls=0
        def __init__(self,**kw):pass
        def show_model(self,tag):return {'capabilities':['completion']}
        def chat_stream(self,*args,**kw):
            assert isinstance(kw['response_format'],dict)
            type(self).calls+=1;plan=inventory_plan()
            if self.calls==1:plan['steps'][1]['args']['source']='unknown'
            yield json.dumps(plan)
    model=LocalMissionModel('test',threading.Event(),API);plan=model.plan('Inventory')
    assert model.plan_attempts==2 and API.calls==2 and plan==inventory_plan()

def test_cancel_survives_close_pause_and_late_permission_failure(mission):
    repo,mid,root=mission;approve(repo,mid);token=repo.claim(mid)
    try:
        repo.request(mid,'cancel');repo.request(mid,'pause')
        assert repo.get(mid)['control']=='cancel'
        repo.state(mid,token,'Waiting for Approval','Access was revoked during cancellation.')
        assert repo.get(mid)['state']=='Cancelled'
    finally:repo.release(mid,token)

@pytest.mark.parametrize('text',['NaN','{"value": Infinity}'])
def test_json_verification_rejects_nonstandard_nonfinite_values(mission,text):
    repo,mid,root=mission;approve(repo,mid);(root/'result.json').write_text(text)
    with pytest.raises(ValueError,match='non-finite'):MissionTools(MissionPermissions(repo),mid).verify('result.json',[])
