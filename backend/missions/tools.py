"""Bounded text tools. No shell, recursive mutation, overwrite or external network."""
from __future__ import annotations
import hashlib,itertools,json,os,re
from pathlib import Path
from backend.missions.plans import READ_SUFFIXES,WRITE_SUFFIXES
from backend.secure_data import is_linklike

def digest(raw):return hashlib.sha256(raw).hexdigest()

def _reject_nonfinite(value):raise ValueError('Verification failed: non-finite numbers are not valid JSON.')

class MissionTools:
    def __init__(self,permissions,mid):self.permissions=permissions;self.mid=mid

    def read(self,path):
        target=self.permissions.check(self.mid,'read',path)
        if target.suffix.lower() not in READ_SUFFIXES:raise ValueError('Unsupported UTF-8 file type.')
        if not target.is_file() or target.stat().st_size>256_000:raise ValueError('Select a regular text file of at most 256 KB.')
        # Bound the actual read, not only the racy pre-open size check.
        with target.open('rb') as stream:
            if not __import__('stat').S_ISREG(os.fstat(stream.fileno()).st_mode):raise ValueError('A regular file is required.')
            raw=stream.read(256_001)
        self.permissions.check(self.mid,'read',path)
        if len(raw)>256_000:raise ValueError('The file grew beyond the read limit.')
        text=raw.decode('utf-8-sig')
        if re.search(r'-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----|(?im:^\s*(?:password|api[_-]?key|access[_-]?token|secret[_-]?key)\s*[:=]\s*\S+)',text):
            raise PermissionError('Known credential material is excluded from mission reads. Credential access is not supported.')
        return {'path':path,'bytes':len(raw),'sha256':digest(raw),'text':text}

    def listing(self,path):
        target=self.permissions.check(self.mid,'read',path,directory=True)
        if not target.is_dir():raise ValueError('The selected path is not a directory.')
        entries=[];truncated=False
        with os.scandir(target) as iterator:
            for scanned,entry in enumerate(itertools.islice(iterator,501)):
                if scanned==500:truncated=True;break
                if entry.name.startswith('.') or is_linklike(entry.path):continue
                rel=str(Path(entry.path).relative_to(Path(self.permissions.repo.get(self.mid)['root']).resolve())).replace('\\','/')
                try:self.permissions.check(self.mid,'read',rel,directory=entry.is_dir(follow_symlinks=False))
                except (PermissionError,ValueError):continue
                if len(entries)==200:truncated=True;break
                entries.append({'name':entry.name,'kind':'folder' if entry.is_dir(follow_symlinks=False) else 'file'})
        entries.sort(key=lambda e:e['name'].casefold())
        text='# File inventory\n\n'+('\n'.join('- '+e['name']+(' /' if e['kind']=='folder' else '') for e in entries) or '(No visible files)')
        if truncated:text+='\n\nListing limited to 200 visible entries.'
        return {'path':path,'entries':entries,'truncated':truncated,'text':text}

    def prepare_create(self,path,text):
        target=self.permissions.check(self.mid,'create',path)
        if target.suffix.lower() not in WRITE_SUFFIXES:raise ValueError('Unsupported generated text file type.')
        if target.exists():raise FileExistsError('Output already exists. This milestone never overwrites files; choose a new output name in a new mission.')
        if not target.parent.is_dir():raise ValueError('Output parent folder must already exist.')
        raw=text.encode('utf-8')
        if not raw or len(raw)>64_000:raise ValueError('Generated output must contain 1–64000 UTF-8 bytes.')
        return {'path':path,'bytes':len(raw),'sha256':digest(raw),'verification':'Not checked yet'}

    def create(self,intent,text):
        if not intent.get('approved'):raise PermissionError('The exact output preview must be approved before creation.')
        target=self.permissions.check(self.mid,'create',intent['path'])
        if target.suffix.lower() not in WRITE_SUFFIXES:raise ValueError('Unsupported generated text file type.')
        raw=text.encode('utf-8')
        if not 1<=len(raw)<=64_000 or len(raw)!=intent['bytes'] or digest(raw)!=intent['sha256']:raise ValueError('The output changed after its intent was recorded.')
        # O_EXCL guarantees that even a raced-in file is never overwritten.
        fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,'O_BINARY',0),0o600)
        with os.fdopen(fd,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
        return {**intent,'text':text}

    def verify(self,path,contains,expected=None):
        result=self.read(path)
        if not result['bytes']:raise ValueError('Verification failed: the file is empty.')
        if expected and result['sha256']!=expected['sha256']:raise ValueError('Verification failed: the output changed after creation.')
        if Path(path).suffix.lower()=='.json':json.loads(result['text'],parse_constant=_reject_nonfinite)
        missing=[value for value in contains if value not in result['text']]
        if missing:raise ValueError('Verification failed: required text is missing: '+', '.join(missing))
        return {**result,'verification':'Passed','checks':['File exists','Nonempty UTF-8','SHA-256 recorded']+(['Matches created revision'] if expected else [])+(['Valid JSON'] if Path(path).suffix.lower()=='.json' else [])+['Contains: '+x for x in contains]}
