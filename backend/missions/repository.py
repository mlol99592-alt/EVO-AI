"""Transactional mission state and a process-owned, single-runner lease."""
from __future__ import annotations
import json,os,uuid
import psutil
from backend.missions.plans import validate_plan,plan_hash,TERMINAL

def dump(value):return json.dumps(value,ensure_ascii=False)

class MissionRepository:
    def __init__(self,store):self.store=store

    def create(self,goal,root='',project='',model=''):
        goal=goal.strip()
        if not 1<=len(goal)<=8000:raise ValueError('Describe a goal of 1–8000 characters.')
        with self.store.connect() as db:
            mid=db.execute('INSERT INTO missions(goal,root,project,model) VALUES(?,?,?,?)',(goal,root,project,model)).lastrowid
            self._event(db,mid,'created','Mission created. Plans and tool results are stored locally, separately from chat history.')
        return mid

    @staticmethod
    def _event(db,mid,kind,message):
        db.execute('INSERT INTO mission_events(mission_id,kind,message) VALUES(?,?,?)',(mid,kind,str(message)[:3000]))

    def event(self,mid,kind,message):
        with self.store.connect() as db:self._event(db,mid,kind,message)

    def get(self,mid):
        with self.store.connect() as db:row=db.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
        if not row:raise ValueError('Mission no longer exists.')
        result=dict(row);result['plan']=json.loads(result.pop('plan_json'));return result

    def list(self,query='',limit=60,offset=0):
        with self.store.connect() as db:
            return [dict(r) for r in db.execute('SELECT id,goal,project,state,updated_at FROM missions WHERE instr(lower(goal),lower(?))>0 ORDER BY id DESC LIMIT ? OFFSET ?',(query[:200],min(100,max(1,limit)),max(0,offset)))]

    def steps(self,mid):
        with self.store.connect() as db:rows=db.execute('SELECT * FROM mission_steps WHERE mission_id=? ORDER BY position',(mid,)).fetchall()
        return [{**dict(r),'spec':json.loads(r['spec_json']),'result':json.loads(r['result_json']),'intent':json.loads(r['intent_json'])} for r in rows]

    def events(self,mid,after=0):
        with self.store.connect() as db:return [dict(r) for r in db.execute('SELECT * FROM mission_events WHERE mission_id=? AND id>? ORDER BY id LIMIT 250',(mid,after))]

    def recent_events(self,mid):
        with self.store.connect() as db:return list(reversed([dict(r) for r in db.execute('SELECT * FROM mission_events WHERE mission_id=? ORDER BY id DESC LIMIT 250',(mid,))]))

    def evidence(self,mid):
        with self.store.connect() as db:events=[dict(r) for r in db.execute('SELECT * FROM mission_events WHERE mission_id=? ORDER BY id',(mid,))]
        return {'format':'evo-mission-evidence-v1','mission':self.get(mid),'steps':self.steps(mid),'events':events,
                'limitations':['Verification covers declared file checks, not general factual or program correctness.',
                               'Contains locally stored goals and file excerpts. Share only after reviewing.',
                               'No shell, desktop/browser automation, overwrite, deletion or universal rollback in this milestone.']}

    @staticmethod
    def _live(owner):
        if not owner:return False
        try:
            process=psutil.Process(owner['pid'])
            return process.is_running() and abs(process.create_time()-owner['process_created'])<.01
        except (psutil.NoSuchProcess,psutil.AccessDenied,ValueError):
            # AccessDenied must never authorize taking over an unknown process.
            return psutil.pid_exists(owner['pid']) if owner['pid']>0 else False

    def recover(self):
        """Never take over a live executor. Interrupted writes require reconciliation."""
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE');owner=db.execute('SELECT * FROM mission_owner WHERE slot=1').fetchone()
            if self._live(owner):return []
            rows=db.execute("SELECT id FROM missions WHERE state IN ('Running','Planning')").fetchall()
            for row in rows:
                mid=row['id']
                db.execute("UPDATE missions SET state='Paused',control='',approved_hash='',error='Interrupted session. Review the plan and permissions before resuming.' WHERE id=?",(mid,))
                db.execute("UPDATE mission_steps SET state='Interrupted' WHERE mission_id=? AND state='Running'",(mid,))
                db.execute('UPDATE mission_grants SET revoked=1 WHERE mission_id=?',(mid,))
                self._event(db,mid,'recovered','Interrupted session paused. No file operation has been replayed; task grants were revoked.')
            db.execute('DELETE FROM mission_owner');return [r['id'] for r in rows]

    def claim(self,mid,*,planning=False):
        token=uuid.uuid4().hex
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE');owner=db.execute('SELECT * FROM mission_owner WHERE slot=1').fetchone()
            if owner:raise RuntimeError('Another mission owns execution. Wait, or reopen EVO after the previous process has stopped.')
            row=db.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
            if not row or row['state'] in TERMINAL or row['state']=='Running':raise ValueError('This mission cannot be started.')
            if not planning:
                if row['approved_hash']!=plan_hash(json.loads(row['plan_json'])):raise PermissionError('Review and approve the current plan before running.')
                if row['runs']>=20:raise RuntimeError('This mission reached its limit of 20 runs. Create a new mission after reviewing its history.')
            db.execute('INSERT INTO mission_owner VALUES(1,?,?,?,?)',(mid,token,os.getpid(),psutil.Process().create_time()))
            state='Planning' if planning else 'Running'
            db.execute("UPDATE missions SET state=?,control='',error='',runs=runs+?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(state,int(not planning),mid))
            self._event(db,mid,'state',state)
        return token

    @staticmethod
    def _owns(db,mid,token):
        if not db.execute('SELECT 1 FROM mission_owner WHERE mission_id=? AND token=?',(mid,token)).fetchone():raise RuntimeError('Mission execution ownership was lost.')

    def release(self,mid,token):
        with self.store.connect() as db:db.execute('DELETE FROM mission_owner WHERE mission_id=? AND token=?',(mid,token))

    def save_plan(self,mid,value,token=None):
        plan=validate_plan(value)
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
            if not row or row['state'] in TERMINAL:raise ValueError('This mission is closed.')
            if token:self._owns(db,mid,token)
            elif db.execute('SELECT 1 FROM mission_owner WHERE mission_id=?',(mid,)).fetchone():raise RuntimeError('Stop the active worker before editing the plan.')
            if token and row['control']:raise InterruptedError('Planning was stopped before the plan was committed.')
            if db.execute("SELECT 1 FROM mission_steps WHERE mission_id=? AND (state='Done' OR intent_json<>'{}')",(mid,)).fetchone():raise ValueError('A plan with executed steps is immutable. Create a new mission for a different plan.')
            db.execute('DELETE FROM mission_steps WHERE mission_id=?',(mid,))
            for pos,step in enumerate(plan['steps']):db.execute('INSERT INTO mission_steps(mission_id,position,step_id,spec_json) VALUES(?,?,?,?)',(mid,pos,step['id'],dump(step)))
            state='Waiting for Approval' if plan['questions'] else 'Ready'
            db.execute("UPDATE missions SET plan_json=?,approved_hash='',state=?,error='',updated_at=CURRENT_TIMESTAMP WHERE id=?",(dump(plan),state,mid))
            db.execute('UPDATE mission_grants SET revoked=1 WHERE mission_id=?',(mid,))
            self._event(db,mid,'plan','Plan validated. Review tool actions, output paths and permissions before running.')
        return plan

    def approve(self,mid):
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE');row=db.execute('SELECT * FROM missions WHERE id=?',(mid,)).fetchone()
            if not row or row['state'] in TERMINAL or row['state'] in ('Running','Planning'):raise ValueError('Stop planning/execution before approval.')
            plan=validate_plan(json.loads(row['plan_json']))
            if plan['questions']:raise ValueError('Resolve the plan questions by editing the goal/plan before approval.')
            db.execute("UPDATE missions SET approved_hash=?,state='Ready',control='',error='' WHERE id=?",(plan_hash(plan),mid))
            self._event(db,mid,'approved','User approved the displayed plan. This grants no shell, application or network access.')

    def revise_goal(self,mid,goal,model):
        goal=goal.strip()
        if not 1<=len(goal)<=8000 or not model:raise ValueError('Provide a goal and an installed local model.')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE');row=db.execute('SELECT state FROM missions WHERE id=?',(mid,)).fetchone()
            if not row or row['state'] in TERMINAL or db.execute('SELECT 1 FROM mission_owner WHERE mission_id=?',(mid,)).fetchone():raise ValueError('Stop this mission before replanning.')
            if db.execute("SELECT 1 FROM mission_steps WHERE mission_id=? AND (state='Done' OR intent_json<>'{}')",(mid,)).fetchone():raise ValueError('Executed plans cannot be replaced. Create a new mission instead.')
            db.execute('DELETE FROM mission_steps WHERE mission_id=?',(mid,));db.execute('UPDATE mission_grants SET revoked=1 WHERE mission_id=?',(mid,))
            db.execute("UPDATE missions SET goal=?,model=?,state='Planning',plan_json='{}',approved_hash='',control='',error='' WHERE id=?",(goal,model,mid))
            self._event(db,mid,'goal','User updated the goal for a new planning attempt. Previous approval and grants were removed.')

    def request(self,mid,action):
        if action not in ('pause','cancel'):raise ValueError('Invalid control request.')
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE');row=db.execute('SELECT state,control FROM missions WHERE id=?',(mid,)).fetchone()
            if not row or row['state'] in TERMINAL:return
            if row['control']=='cancel':action='cancel'
            active=db.execute('SELECT 1 FROM mission_owner WHERE mission_id=?',(mid,)).fetchone()
            if active:db.execute('UPDATE missions SET control=? WHERE id=?',(action,mid))
            else:db.execute("UPDATE missions SET state=?,control='' WHERE id=?",('Cancelled' if action=='cancel' else 'Paused',mid))
            if action=='cancel':db.execute('UPDATE mission_grants SET revoked=1 WHERE mission_id=?',(mid,))
            self._event(db,mid,'control',action.title()+' requested. Already created outputs are retained.')

    def state(self,mid,token,state,error=''):
        from backend.missions.plans import STATES
        if state not in STATES:raise ValueError('Invalid mission state.')
        with self.store.connect() as db:
            self._owns(db,mid,token)
            control=db.execute('SELECT control FROM missions WHERE id=?',(mid,)).fetchone()['control']
            if control=='cancel':state='Cancelled'
            elif control=='pause' and state=='Completed':state='Paused';error='Paused before finalization. Resume to recheck outputs.'
            db.execute("UPDATE missions SET state=?,error=?,control='',updated_at=CURRENT_TIMESTAMP WHERE id=?",(state,error[:3000],mid))
            if state in TERMINAL:db.execute('UPDATE mission_grants SET revoked=1 WHERE mission_id=?',(mid,))
            self._event(db,mid,'state',state+(': '+error if error else ''))

    def step(self,mid,token,pos,*,state=None,result=None,intent=None,error='',start=False,refund=False):
        values={}
        if state:values['state']=state
        if result is not None:values['result_json']=dump(result)
        if intent is not None:values['intent_json']=dump(intent)
        values['error']=error[:3000]
        with self.store.connect() as db:
            self._owns(db,mid,token)
            if start:db.execute('UPDATE mission_steps SET attempts=attempts+1 WHERE mission_id=? AND position=?',(mid,pos))
            if refund:db.execute('UPDATE mission_steps SET attempts=max(0,attempts-1) WHERE mission_id=? AND position=?',(mid,pos))
            db.execute('UPDATE mission_steps SET '+','.join(k+'=?' for k in values)+' WHERE mission_id=? AND position=?',(*values.values(),mid,pos))
            if state:self._event(db,mid,'step',f'Step {pos+1}: {state}'+(': '+error if error else ''))
