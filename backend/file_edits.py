"""Explicit, conflict-aware text edits inside a user-selected project root."""
from __future__ import annotations
import difflib,hashlib,os,tempfile,uuid
from pathlib import Path
from backend.secure_data import is_linklike

TEXT_SUFFIXES={'.py','.luau','.lua','.js','.jsx','.ts','.tsx','.json','.md','.txt','.css','.html','.yml','.yaml','.toml','.rs','.go','.c','.cpp','.h','.cs','.sql','.xml','.ini','.cfg','.sh','.bat','.ps1'}

def safe_file(root,path):
    root=Path(root).resolve();raw=Path(path)
    if not raw.is_absolute():raw=root/raw
    if any(is_linklike(p) for p in (raw,*raw.parents) if p!=root and root in p.parents):raise PermissionError('Linked paths cannot be edited.')
    target=raw.resolve()
    if not target.is_relative_to(root) or target==root:raise PermissionError('File must be inside the selected project.')
    if target.suffix.lower() not in TEXT_SUFFIXES:raise ValueError('Unsupported text/code file type.')
    return target

class FileRevision:
    def __init__(self,root,path):
        self.root=Path(root).resolve();self.path=safe_file(root,path)
        if self.path.stat().st_size>2_000_000:raise ValueError('Editor supports files up to 2 MB.')
        self.original=self.path.read_bytes();self.text=self.original.decode('utf-8-sig');self.digest=hashlib.sha256(self.original).hexdigest()
    def diff(self,new_text):return ''.join(difflib.unified_diff(self.text.splitlines(True),new_text.splitlines(True),fromfile=self.path.name+' (current)',tofile=self.path.name+' (proposed)'))
    def apply(self,new_text,*,confirmed=False):
        if not confirmed:raise PermissionError('File edits require an explicit Apply or Save action.')
        safe_file(self.root,self.path)
        if len(new_text.encode('utf-8'))>2_000_000:raise ValueError('Edited content exceeds 2 MB.')
        if hashlib.sha256(self.path.read_bytes()).hexdigest()!=self.digest:raise RuntimeError('The file changed on disk. Reopen it and review a new diff.')
        backup=self.root/'.evo-backups'
        if is_linklike(backup):raise PermissionError('The backup folder cannot be a linked directory.')
        backup.mkdir(exist_ok=True)
        with (backup/(self.path.name+'.'+uuid.uuid4().hex+'.bak')).open('xb') as stream:stream.write(self.original)
        mode=self.path.stat().st_mode
        fd,temp=tempfile.mkstemp(prefix='.evo-edit-',dir=self.path.parent)
        try:
            with os.fdopen(fd,'wb') as stream:stream.write(new_text.encode('utf-8'));stream.flush();os.fsync(stream.fileno())
            os.chmod(temp,mode);os.replace(temp,self.path)
        finally:
            if os.path.exists(temp):os.unlink(temp)
        self.__init__(self.root,self.path)
