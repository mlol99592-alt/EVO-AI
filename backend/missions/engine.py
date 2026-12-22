"""Bounded, sequential executor with durable intents and explicit output review."""
from __future__ import annotations
import threading,time
from backend.ollama import BackendError
from backend.missions.repository import MissionRepository
from backend.missions.permissions import MissionPermissions
from backend.missions.planner import LocalMissionModel
from backend.missions.tools import MissionTools
from backend.missions.plans import validate_plan

class _Control(Exception):
    def __init__(self,action):self.action=action

class MissionEngine:
    def __init__(self,repo:MissionRepository,mid,*,model_factory=LocalMissionModel):
        self.repo=repo;self.mid=mid;self.permissions=MissionPermissions(repo);self.cancel=threading.Event()
        self.model_factory=model_factory;self.model=None;self.deadline=0

    def stop(self,action='pause'):
        self.repo.request(self.mid,action);self.cancel.set()
        if self.model:self.model.stop()

    def _control(self):
        action=self.repo.get(self.mid)['control']
        if action or self.cancel.is_set():raise _Control(action or 'pause')
        if self.deadline and time.monotonic()>self.deadline:raise TimeoutError('Mission exceeded its 10-minute run limit.')

    def _model(self):
        if self.model is None:
            tag=self.repo.get(self.mid)['model']
            if not tag:raise ValueError('Select an installed local model for AI planning or drafting.')
            self.model=self.model_factory(tag,self.cancel)
            if hasattr(self.model,'deadline'):self.model.deadline=self.deadline
        return self.model

    def plan(self):
        token=self.repo.claim(self.mid,planning=True);self.deadline=time.monotonic()+600
        try:
            self._control();plan=self._model().plan(self.repo.get(self.mid)['goal']);self._control()
            self.repo.save_plan(self.mid,plan,token)
            self.repo.event(self.mid,'planning','Validated local plan after '+str(getattr(self.model,'plan_attempts',1))+' bounded attempt(s). No tools executed during planning.')
            if getattr(self.model,'policy_checks',0):self.repo.event(self.mid,'policy','EVO added '+str(self.model.policy_checks)+' mandatory file-check step(s) to the displayed plan. Completion requires these checks to pass.')
        except (InterruptedError,_Control):self._finish_control(token)
        except Exception as exc:
            if self.cancel.is_set() or self.repo.get(self.mid)['control']:self._finish_control(token)
            else:self.repo.state(self.mid,token,'Failed',str(exc))
        finally:self.repo.release(self.mid,token)

    def _finish_control(self,token):
        action=self.repo.get(self.mid)['control']
        self.repo.state(self.mid,token,'Cancelled' if action=='cancel' else 'Paused','Stopped at a safe boundary; produced files are retained.')

    def run(self):
        token=self.repo.claim(self.mid);self.deadline=time.monotonic()+600;pos=None
        tools=MissionTools(self.permissions,self.mid)
        try:
            mission=self.repo.get(self.mid);validate_plan(mission['plan'])
            for row in self.repo.steps(self.mid):
                self._control();pos=row['position'];spec=row['spec'];tool=spec['tool'];args=spec['args']
                if row['state']=='Done':continue
                if tool=='create_text' and row['state']=='Interrupted':
                    self.repo.state(self.mid,token,'Waiting for Approval','A previous write may have completed. Review its intent and verify the existing file; it will never be replayed automatically.');return
                if tool in ('list_files','read_text','verify_file'):
                    self.permissions.check(self.mid,'read',args['path'],directory=tool=='list_files')
                if row['attempts']>=2:raise RuntimeError('Step attempt limit reached. Review the error and create a new mission if needed.')
                if tool=='create_text':
                    sources={r['step_id']:r['result'] for r in self.repo.steps(self.mid) if r['state']=='Done'}
                    text=sources[args['source']].get('text','')
                    if not row['intent'].get('approved'):
                        intent=tools.prepare_create(args['path'],text)
                        self.repo.step(self.mid,token,pos,state='Awaiting Approval',intent={**intent,'approved':False},result={'text':text})
                        self.repo.state(self.mid,token,'Waiting for Approval','Review the proposed new file, then approve this output to continue.');return
                    intent=row['intent']
                    # Approval is bound to the exact content, not only the name.
                    prepared=tools.prepare_create(args['path'],text)
                    if prepared['sha256']!=intent['sha256']:raise ValueError('Output no longer matches the approved preview.')
                self.repo.step(self.mid,token,pos,state='Running',start=True)
                try:
                    for attempt in range(row['attempts'],2):
                        self._control()
                        try:
                            result=self._execute(spec,tools,token,pos,row)
                            break
                        except (BackendError,TimeoutError) as exc:
                            self._control()
                            if tool!='draft_text' or attempt>=1:raise
                            self.repo.event(self.mid,'retry','Retrying local drafting once: '+str(exc))
                            self.repo.step(self.mid,token,pos,start=True)
                    self.repo.step(self.mid,token,pos,state='Done',result=result)
                except (InterruptedError,_Control):
                    # A write is not interrupted inside create(); it either returns
                    # and is recorded, or keeps its durable intent for inspection.
                    self.repo.step(self.mid,token,pos,state='Pending' if tool!='create_text' else 'Interrupted',refund=tool!='create_text')
                    raise
            self._control()
            for row in self.repo.steps(self.mid):
                if row['spec']['tool']=='create_text':
                    result=tools.verify(row['spec']['args']['path'],[],row['intent'])
                    self.repo.event(self.mid,'verification','Final output verified: '+result['path']+' · '+result['sha256'])
            self._control();self.repo.state(self.mid,token,'Completed')
        except (InterruptedError,_Control):self._finish_control(token)
        except PermissionError as exc:
            if pos is not None:
                current=self.repo.steps(self.mid)[pos]
                state=('Interrupted' if current['intent'] else 'Pending') if current['state']=='Running' else current['state']
                self.repo.step(self.mid,token,pos,state=state,error=str(exc),refund=current['state']=='Running' and not current['intent'])
            self.repo.state(self.mid,token,'Waiting for Approval',str(exc))
        except Exception as exc:
            if pos is not None:
                current=self.repo.steps(self.mid)[pos]
                ambiguous=current['spec']['tool']=='create_text' and current['state']=='Running' and bool(current['intent'])
                self.repo.step(self.mid,token,pos,state='Interrupted' if ambiguous else 'Failed',error=str(exc))
                self.repo.state(self.mid,token,'Paused' if ambiguous else 'Failed',str(exc))
            else:self.repo.state(self.mid,token,'Failed',str(exc))
        finally:self.repo.release(self.mid,token)

    def _execute(self,spec,tools,token,pos,row):
        tool=spec['tool'];args=spec['args']
        if tool=='list_files':return tools.listing(args['path'])
        if tool=='read_text':return tools.read(args['path'])
        if tool=='draft_text':
            previous={r['step_id']:r for r in self.repo.steps(self.mid) if r['state']=='Done'};sources=[]
            for sid in args['sources']:
                source=previous[sid]
                if source['spec']['tool'] in ('read_text','list_files'):
                    self.permissions.check(self.mid,'read',source['spec']['args']['path'],directory=source['spec']['tool']=='list_files')
                sources.append({'step':sid,'text':source['result'].get('text','')})
            result=self._model().draft(args['instruction'],sources);self._control()
            return {'text':result,'verification':'Draft only; factual accuracy has not been independently checked.'}
        if tool=='create_text':
            previous={r['step_id']:r['result'] for r in self.repo.steps(self.mid) if r['state']=='Done'}
            return tools.create(row['intent'],previous[args['source']].get('text',''))
        if tool=='verify_file':
            expected=next((r['intent'] for r in self.repo.steps(self.mid) if r['spec']['tool']=='create_text' and r['spec']['args']['path']==args['path']),None)
            return tools.verify(args['path'],args['contains'],expected)
        raise ValueError('Tool is not supported.')

    def approve_output(self,position,*,confirmed=False):
        if not confirmed:raise PermissionError('Output review requires an explicit approval.')
        with self.repo.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM mission_owner WHERE mission_id=?',(self.mid,)).fetchone():raise RuntimeError('Wait for the mission worker to stop.')
            mission=db.execute('SELECT state FROM missions WHERE id=?',(self.mid,)).fetchone()
            if not mission or mission['state'] in ('Completed','Cancelled'):raise ValueError('This mission is closed.')
            row=next((r for r in self.repo.steps(self.mid) if r['position']==position),None)
            if not row or row['state']!='Awaiting Approval' or row['spec']['tool']!='create_text':raise ValueError('Select a pending output preview.')
            import json
            intent={**row['intent'],'approved':True}
            db.execute('UPDATE mission_steps SET intent_json=? WHERE mission_id=? AND position=?',(json.dumps(intent),self.mid,position))
            self.repo._event(db,self.mid,'output-approved','User approved new file '+intent['path']+' · '+intent['sha256'])

    def reconcile(self,position):
        """Explicitly inspect an uncertain write; never recreate or overwrite it."""
        token=self.repo.claim(self.mid)
        try:
            row=self.repo.steps(self.mid)[position]
            if row['state']!='Interrupted' or row['spec']['tool']!='create_text' or not row['intent']:raise ValueError('No interrupted file intent is selected.')
            result=MissionTools(self.permissions,self.mid).verify(row['intent']['path'],[],row['intent'])
            self.repo.step(self.mid,token,position,state='Done',result=result)
            self.repo.event(self.mid,'reconciled','User-requested verification matched the interrupted write. Nothing was replayed.')
            self.repo.state(self.mid,token,'Paused','Interrupted output verified. Resume to finish remaining checks.')
        except Exception as exc:self.repo.state(self.mid,token,'Waiting for Approval',str(exc))
        finally:self.repo.release(self.mid,token)
