"""Revocable task grants, checked at every file boundary, never inferred by AI."""
from __future__ import annotations
import json,time
from pathlib import Path,PureWindowsPath
from backend.secure_data import is_linklike
from backend.missions.plans import relative_path,SENSITIVE_NAMES

class MissionPermissions:
    def __init__(self,repo):self.repo=repo;self.store=repo.store

    def _root(self,value):
        raw=Path(value).absolute()
        if PureWindowsPath(str(raw)).drive.startswith('\\\\'):raise PermissionError('Network shares are not supported; select a local working folder.')
        if not raw.is_dir() or raw.parent==raw or raw==Path.home():raise PermissionError('Select a specific existing working folder, not a drive root or home directory.')
        if any(is_linklike(p) for p in (raw,*raw.parents)):raise PermissionError('Linked folders cannot be authorized.')
        if any(p.startswith('.') or p.casefold() in SENSITIVE_NAMES for p in raw.parts):raise PermissionError('Hidden and credential directories are unavailable to mission tools.')
        root=raw.resolve();profile=self.store.path.parent.resolve()
        if root.is_relative_to(profile):raise PermissionError('The EVO AI profile cannot be a mission working folder.')
        stat=root.stat();return root,json.dumps([stat.st_dev,stat.st_ino])

    def grant(self,mid,capability,*,confirmed=False,hours=8):
        if not confirmed:raise PermissionError('Task permissions require an explicit user action.')
        if capability not in ('read','create'):raise PermissionError('This milestone supports read and create-new-file capabilities only.')
        mission=self.repo.get(mid)
        if mission['state'] in ('Running','Planning','Completed','Cancelled'):raise PermissionError('Permissions can only be granted to an inactive, reviewed mission.')
        root,identity=self._root(mission['root'])
        with self.store.connect() as db:
            db.execute('UPDATE mission_grants SET revoked=1 WHERE mission_id=? AND capability=?',(mid,capability))
            db.execute('INSERT INTO mission_grants(mission_id,capability,root,identity,expires) VALUES(?,?,?,?,?)',(mid,capability,str(root),identity,time.time()+min(8,max(.01,hours))*3600))
            self.repo._event(db,mid,'permission',f'User granted {capability} inside {root} for this task (up to 8 hours).')

    def revoke(self,mid):
        with self.store.connect() as db:
            db.execute('UPDATE mission_grants SET revoked=1 WHERE mission_id=?',(mid,))
            self.repo._event(db,mid,'permission','All task file grants revoked.')
        self.repo.request(mid,'pause')

    def replace(self,mid,capabilities,*,confirmed=False):
        """Apply exactly the scope choices shown for this run, including no grants."""
        if not confirmed or not set(capabilities)<= {'read','create'}:raise PermissionError('Review the task capability choices first.')
        mission=self.repo.get(mid)
        if mission['state'] in ('Running','Planning','Completed','Cancelled'):raise PermissionError('Stop the mission before changing its grants.')
        root,identity=self._root(mission['root']) if capabilities else (None,None)
        with self.store.connect() as db:
            db.execute('UPDATE mission_grants SET revoked=1 WHERE mission_id=?',(mid,))
            for capability in set(capabilities):db.execute('INSERT INTO mission_grants(mission_id,capability,root,identity,expires) VALUES(?,?,?,?,?)',(mid,capability,str(root),identity,time.time()+8*3600))
            self.repo._event(db,mid,'permission','User replaced task grants with: '+(', '.join(sorted(capabilities)) or 'none'))

    def check(self,mid,capability,path='.',*,directory=False):
        relative=relative_path(path,directory=directory);mission=self.repo.get(mid)
        root,identity=self._root(mission['root'])
        with self.store.connect() as db:
            grant=db.execute('SELECT 1 FROM mission_grants WHERE mission_id=? AND capability=? AND root=? AND identity=? AND revoked=0 AND expires>?',(mid,capability,str(root),identity,time.time())).fetchone()
        if not grant:raise PermissionError(f'This task needs a current {capability} grant for its selected folder.')
        raw=root/relative
        if any(is_linklike(p) for p in (raw,*raw.parents)):raise PermissionError('A linked path is not permitted.')
        target=raw.resolve();profile=self.store.path.parent.resolve()
        if not target.is_relative_to(root) or target.is_relative_to(profile):raise PermissionError('Path is outside the granted working area.')
        return target
