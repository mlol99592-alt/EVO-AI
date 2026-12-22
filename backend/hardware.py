"""Cross-platform best-effort hardware detection and local-model recommendations."""
from __future__ import annotations
import json, os, platform, re, shutil, subprocess, sys
from pathlib import Path

HEADROOM = 1.2

def _ram_gb():
    try:
        import psutil
        return psutil.virtual_memory().total / 1024**3
    except Exception:
        try:
            if sys.platform.startswith("linux"):
                text = Path('/proc/meminfo').read_text()
                return int(re.search(r'MemTotal:\s+(\d+)', text).group(1)) / 1024**2
            if sys.platform == 'darwin':
                return int(subprocess.check_output(['sysctl','-n','hw.memsize'],timeout=3)) / 1024**3
            if os.name == 'nt':
                import ctypes
                class MEMORYSTATUSEX(ctypes.Structure):
                    _fields_=[('dwLength',ctypes.c_ulong),('dwMemoryLoad',ctypes.c_ulong),('ullTotalPhys',ctypes.c_ulonglong),('ullAvailPhys',ctypes.c_ulonglong),('ullTotalPageFile',ctypes.c_ulonglong),('ullAvailPageFile',ctypes.c_ulonglong),('ullTotalVirtual',ctypes.c_ulonglong),('ullAvailVirtual',ctypes.c_ulonglong),('ullAvailExtendedVirtual',ctypes.c_ulonglong)]
                s=MEMORYSTATUSEX(); s.dwLength=ctypes.sizeof(s)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)): return s.ullTotalPhys/1024**3
        except Exception: pass
    return None

def _cpu_name():
    name = platform.processor()
    if name: return name
    try:
        if sys.platform.startswith('linux'):
            text=Path('/proc/cpuinfo').read_text(errors='ignore')
            match=re.search(r'^(?:model name|Hardware)\s*:\s*(.+)$',text,re.M)
            if match: return match.group(1).strip()
        if sys.platform == 'darwin':
            return subprocess.check_output(['sysctl','-n','machdep.cpu.brand_string'],text=True,timeout=3).strip()
        if os.name == 'nt':
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
                return str(winreg.QueryValueEx(key,'ProcessorNameString')[0]).strip()
    except Exception: pass
    return platform.machine() or 'Unknown'

def _gpu():
    try:
        import pynvml
        pynvml.nvmlInit(); h=pynvml.nvmlDeviceGetHandleByIndex(0)
        name=pynvml.nvmlDeviceGetName(h); name=name.decode() if isinstance(name,bytes) else name
        return {'vendor':'nvidia','name':name,'vram_gb':pynvml.nvmlDeviceGetMemoryInfo(h).total/1024**3}
    except Exception: pass
    try:
        if shutil.which('nvidia-smi'):
            out=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.total','--format=csv,noheader,nounits'],text=True,timeout=5).splitlines()[0]
            name,mib=out.rsplit(',',1); return {'vendor':'nvidia','name':name.strip(),'vram_gb':float(mib)/1024}
    except Exception: pass
    try:
        if shutil.which('rocm-smi'):
            data=json.loads(subprocess.check_output(['rocm-smi','--showmeminfo','vram','--json'],text=True,timeout=5))
            for card in data.values():
                total=next((v for k,v in card.items() if 'Total' in k),None)
                if total is not None:return {'vendor':'amd','name':'AMD GPU','vram_gb':float(total)/1024**3}
    except Exception: pass
    machine=platform.machine().lower()
    if sys.platform=='darwin' and machine in ('arm64','aarch64'):
        ram=_ram_gb() or 0
        return {'vendor':'apple','name':'Apple Silicon','vram_gb':ram*.65,'unified_memory_gb':ram}
    return None

def detect(data_path=None):
    ram=_ram_gb(); gpu=_gpu()
    try: disk=shutil.disk_usage(data_path or Path.home()).free/1024**3
    except Exception: disk=None
    return {'os':platform.system(),'arch':platform.machine().lower(),'cpu':_cpu_name(),'cpu_cores':os.cpu_count(),'ram_gb':ram,'gpu':gpu,'free_disk_gb':disk}

def classify(hw):
    v=((hw.get('gpu') or {}).get('vram_gb') or 0); ram=hw.get('ram_gb') or 0
    if v>=24:return 'ULTRA'
    if v>=12:return 'HIGH'
    if v>=6 or ram>=16:return 'MID'
    return 'LOW'

def capabilities(hw):
    gpu=hw.get('gpu') or {}; v=gpu.get('vram_gb') or 0; ram=hw.get('ram_gb') or 0
    can_image=(gpu.get('vendor') in ('nvidia','amd') and v>=8) or (gpu.get('vendor')=='apple' and ram>=16)
    can_train=gpu.get('vendor')=='nvidia' and v>=8
    return {'can_chat':{'ok':True,'reason':''},'can_code':{'ok':True,'reason':''},
      'can_image':{'ok':can_image,'reason':'' if can_image else 'Requires approximately 8GB+ GPU memory; image generation is not available in this stage.'},
      'can_train':{'ok':can_train,'reason':'' if can_train else 'QLoRA training requires a supported NVIDIA GPU with about 8GB+ VRAM.'},
      'low_disk_warning':{'ok':bool((hw.get('free_disk_gb') or 999)<15),'reason':'Less than 15GB free disk space.' if (hw.get('free_disk_gb') or 999)<15 else ''}}

def _fit(model,hw):
    need=float(model.get('size_gb',0))*HEADROOM; v=((hw.get('gpu') or {}).get('vram_gb') or 0); ram=hw.get('ram_gb') or 0
    if model.get('min_vram_gb',0)==0 and ram>=max(model.get('min_ram_gb',0),need):return 'cpu','Fits in system RAM; CPU inference may be slower.'
    if v>=need and v>=model.get('min_vram_gb',0):return 'gpu',f"Fits in {v:.0f}GB GPU memory with the catalog's Q4 estimate."
    if model.get('task') in ('chat','code','embed') and ram*.6>=need and ram>=model.get('min_ram_gb',0):return 'cpu',f'Likely fits in system RAM ({ram:.0f}GB); CPU inference may be slower.'
    return None,'Does not fit the estimated memory budget.'

def fit_model(model,hw):
    """Return an estimate for a single catalog model without downloading it."""
    mode,reason=_fit(model,hw)
    return {'fits':mode is not None,'mode':mode,'reason':reason}

def recommend(hw,models):
    out={}; caps=capabilities(hw)
    for task in ('chat','code','embed','image'):
        if task=='image' and not caps['can_image']['ok']:
            out[task]={'model':None,'reason':caps['can_image']['reason']}; continue
        choices=[]
        for m in models:
            if m.get('task')!=task:continue
            mode,reason=_fit(m,hw)
            if mode:choices.append((mode=='gpu',float(m.get('size_gb',0)),m,mode,reason))
        if not choices:out[task]={'model':None,'reason':'No catalog model fits the estimated resources.'};continue
        _,_,model,mode,reason=max(choices,key=lambda x:(x[0],x[1]))
        out[task]={'model':model,'mode':mode,'reason':reason}
    return out

def load_models(path):
    with open(path,encoding='utf-8') as f: data=json.load(f)
    models=data.get('models')
    if not isinstance(models,list):raise ValueError('models.json must contain a models array')
    required={'id','name','task','size_gb','license','source'}
    for i,m in enumerate(models):
        missing=required-set(m)
        if missing:raise ValueError(f'Model entry {i} missing fields: {sorted(missing)}')
    return models
