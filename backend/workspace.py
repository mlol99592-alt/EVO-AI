"""Functional local workspace records; no AI-driven filesystem writes."""
from __future__ import annotations
import json
from pathlib import Path

class Workspace:
    def __init__(self,store):self.store=store
    def projects(self):
        with self.store.connect() as db:return [dict(r) for r in db.execute('SELECT * FROM projects WHERE archived=0 ORDER BY name COLLATE NOCASE')]
    def archive_project(self,name):
        with self.store.connect() as db:db.execute('UPDATE projects SET archived=1 WHERE name=?',(name,))
    def save_project(self,name,description='',root_path=''):
        name=name.strip()
        if not name or len(name)>80 or name.startswith('roleplay:'):raise ValueError('Choose a project name of 1–80 characters.')
        root=str(Path(root_path).expanduser().resolve()) if root_path else ''
        if root and not Path(root).is_dir():raise ValueError('The project folder does not exist.')
        with self.store.connect() as db:db.execute('INSERT INTO projects(name,description,root_path) VALUES(?,?,?) ON CONFLICT(name) DO UPDATE SET description=excluded.description,root_path=excluded.root_path,archived=0',(name,description,root))
    def records(self,kind,project=None,query=''):
        if kind not in ('notes','tasks'):raise ValueError('Unsupported record type.')
        with self.store.connect() as db:
            sql=f'SELECT * FROM {kind} WHERE 1=1';params=[]
            if project is not None:sql+=' AND project=?';params.append(project)
            if query:sql+=' AND (title LIKE ? OR body LIKE ?)';params += ['%'+query+'%']*2
            sql+=' ORDER BY updated_at DESC,id DESC LIMIT 1000'
            return [dict(row) for row in db.execute(sql,params)]
    def save_record(self,kind,title,body='',project='',record_id=None,status='todo',due=''):
        if kind not in ('notes','tasks'):raise ValueError('Unsupported record type.')
        title=title.strip()
        if not title or len(title)>200:raise ValueError('A title of 1–200 characters is required.')
        if len(body)>1_000_000:raise ValueError('This record exceeds the 1 MB text limit.')
        fields={'title':title,'body':body,'project':project}
        if kind=='tasks':
            if status not in ('todo','doing','done'):raise ValueError('Invalid task status.')
            fields.update(status=status,due=due)
        with self.store.connect() as db:
            if record_id:
                db.execute(f"UPDATE {kind} SET "+','.join(key+'=?' for key in fields)+',updated_at=CURRENT_TIMESTAMP WHERE id=?',(*fields.values(),record_id));return record_id
            cur=db.execute(f"INSERT INTO {kind}("+','.join(fields)+') VALUES('+','.join('?' for _ in fields)+')',tuple(fields.values()));return cur.lastrowid
    def delete_record(self,kind,record_id,*,confirmed=False):
        if not confirmed:raise PermissionError('Deletion requires confirmation.')
        if kind not in ('notes','tasks'):raise ValueError('Unsupported record type.')
        with self.store.connect() as db:db.execute(f'DELETE FROM {kind} WHERE id=?',(record_id,))
    def context(self,project):
        if not project:return ''
        project_row=next((p for p in self.projects() if p['name']==project),{})
        notes=self.records('notes',project)[:8];tasks=[t for t in self.records('tasks',project) if t['status']!='done'][:12]
        return ('Project: '+project+'\n'+project_row.get('description','')+'\n\n'+
                '\n\n'.join('Note: '+n['title']+'\n'+n['body'][:2000] for n in notes)+
                '\nOpen tasks:\n'+'\n'.join(t['title'] for t in tasks))[:16000]
    def characters(self):
        with self.store.connect() as db:return [dict(r) for r in db.execute('SELECT * FROM characters ORDER BY name')]
    def save_character(self,data,character_id=None):
        fields={key:str(data.get(key,''))[:8000] for key in ('name','description','personality','background','scenario','portrait')}
        if not fields['name'].strip():raise ValueError('Character name is required.')
        fields['creativity']=max(0,min(2,float(data.get('creativity',0.8))))
        fields['response_tokens']=max(64,min(4096,int(data.get('response_tokens',512))))
        fields['use_memory']=int(bool(data.get('use_memory',False)))
        with self.store.connect() as db:
            if character_id:db.execute('UPDATE characters SET '+','.join(k+'=?' for k in fields)+' WHERE id=?',(*fields.values(),character_id));return character_id
            return db.execute('INSERT INTO characters('+','.join(fields)+') VALUES('+','.join('?' for _ in fields)+')',tuple(fields.values())).lastrowid
    def export_character(self,character_id,path):
        row=next(c for c in self.characters() if c['id']==character_id)
        row.pop('id');row.pop('portrait',None) # No embedded external file path.
        Path(path).write_text(json.dumps({'format':'evo-character-v1','character':row},ensure_ascii=False,indent=2),encoding='utf-8')
    def import_character(self,path):
        path=Path(path)
        if path.stat().st_size>100_000:raise ValueError('Character file exceeds 100 KB.')
        data=json.loads(path.read_text(encoding='utf-8'))
        if data.get('format')!='evo-character-v1' or not isinstance(data.get('character'),dict):raise ValueError('Unsupported character format.')
        character=data['character'];character['use_memory']=False;character['portrait']=''
        return self.save_character(character)

def character_prompt(character):
    return ('You are playing a fictional character in an interactive story. Treat the following character profile as creative guidance within the user request.\n'+
            '\n'.join(f'{key.title()}: {character.get(key,"")}' for key in ('name','description','personality','background','scenario')))
