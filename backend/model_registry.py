"""Evidence-based model catalog and actual local backend capability inspection."""
from __future__ import annotations
import json,threading
from backend.paths import model_catalog_path
from backend.hardware import fit_model

CATEGORIES={'general':('General Chat','محادثة عامة'),'coding':('Coding','البرمجة'),
 'writing':('Creative Writing','الكتابة الإبداعية'),'roleplay':('Roleplay','تقمّص الشخصيات'),
 'reasoning':('Reasoning','الاستدلال'),'vision':('Vision','فهم الصور'),'image':('Image Generation','توليد الصور'),
 'embeddings':('Embeddings','البحث الدلالي'),'lightweight':('Lightweight','خفيفة'),'multilingual':('Multilingual','متعددة اللغات')}

def canonical(tag):
    return (tag if ':' in tag else tag+':latest').casefold()

class ModelRegistry:
    def __init__(self,path=None):
        self.entries=json.loads((path or model_catalog_path()).read_text(encoding='utf-8'))['models']
        self._cache={};self._lock=threading.Lock()
    def lookup(self,tag):
        normalized=canonical(tag)
        return next((m for m in self.entries if m.get('ollama_tag') and canonical(m['ollama_tag'])==normalized),None)
    def inspect(self,api):
        rows=api.list_model_details();result=[]
        for model in rows:
            tag=model['name'];entry=self.lookup(tag);digest=model.get('digest','')
            with self._lock:cached=self._cache.get((tag,digest))
            detail=cached
            if detail is None:
                try:detail=api.show_model(tag)
                except Exception:detail=model
            capabilities=detail.get('capabilities',model.get('capabilities'))
            if capabilities is None:capabilities=(entry or {}).get('capabilities',[])
            capabilities=list(capabilities)
            if detail.get('remote_model') or detail.get('remote_host'):capabilities=[]
            with self._lock:self._cache[(tag,digest)]=detail
            result.append({**model,'capabilities':capabilities,'catalog':entry,'remote':bool(detail.get('remote_model') or detail.get('remote_host'))})
        return result
    def search(self,query='',category='',sort='size',installed=(),favorites=(),tab='discover'):
        rows=[];installed={canonical(t) for t in installed};favorites=set(favorites)
        for entry in self.entries:
            tag=entry.get('ollama_tag') or entry['id'];present=canonical(tag) in installed
            if tab=='installed' and not present:continue
            if tab=='favorites' and tag not in favorites:continue
            if category and category not in entry.get('categories',[]):continue
            if query.casefold() not in ' '.join([entry['name'],entry.get('maker',''),entry.get('ollama_tag') or '',('Hugging Face' if tag.startswith('hf.co/') else ''),entry.get('family',''),entry.get('description',''),*entry.get('categories',[])]).casefold():continue
            rows.append({**entry,'installed':present,'favorite':tag in favorites})
        key={'size':lambda m:m.get('size_gb',0),'requirements':lambda m:m.get('min_ram_gb',0),'name':lambda m:m['name'].casefold(),'capability':lambda m:(-len(m.get('capabilities',[])),m['name'])}.get(sort,lambda m:m['name'])
        return sorted(rows,key=key)
    def recommend(self,hardware,task='completion'):
        candidates=[]
        for entry in self.entries:
            if entry.get('backend')!='ollama' or task not in entry.get('capabilities',[]):continue
            fit=fit_model(entry,hardware)
            if fit['fits']:candidates.append((entry,fit))
        return sorted(candidates,key=lambda pair:pair[0].get('size_gb',0),reverse=True)
