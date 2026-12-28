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
    if os.name=='nt':
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as key:
                return str(winreg.QueryValueEx(key,'ProcessorNameString')[0]).strip()
        except OSError:pass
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
    import psutil
    available=psutil.virtual_memory().available/1024**3
    if data_path:
        data_path=Path(data_path)
        while not data_path.exists() and data_path.parent!=data_path:
            data_path=data_path.parent
    try: disk=shutil.disk_usage(data_path or Path.home()).free/1024**3
    except Exception: disk=None
    return {'os':platform.system(),'arch':platform.machine().lower(),'cpu':_cpu_name(),'cpu_cores':psutil.cpu_count(logical=False) or os.cpu_count(),'available_gb':available,'ram_gb':ram,'gpu':gpu,'free_disk_gb':disk}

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

def fit_model(model,hw,installed=False):
    """Conservative estimates for a modest context. Never start a download here."""
    size=float(model.get('size_gb',0))
    disk=hw.get('free_disk_gb')
    if not installed and disk is not None and disk<size*HEADROOM:
        return dict(fits=False,mode=None,reason='Insufficient disk space including download headroom.')
    ram=float(hw.get('ram_gb') or 0)
    available=hw.get('available_gb')
    gpu=hw.get('gpu') or {}
    vram=0 if hw.get('cpu_only') else float(gpu.get('vram_gb') or 0)
    need=size*HEADROOM
    if vram>=max(need,model.get('min_vram_gb',0)) and vram>0 and ram>=3.5:
        return dict(fits=True,mode='gpu',reason=f'GPU estimate · {vram:.1f} GiB VRAM. Speed depends on the driver and context.')
    if model.get('task')!='image' and ram+0.25>=model.get('min_ram_gb',0) and ram*0.65>=need:
        if available is None or available>=need+0.5:
            return dict(fits=True,mode='cpu',reason=f'CPU estimate · {ram:.1f} GiB RAM. Longer prompts need extra memory.')
    return dict(fits=False,mode=None,reason='Not enough memory detected for a comfortable fit.')

def recommend(hw,models,installed=(),profile='balanced'):
    """Select per task using a curated priority, resource limits and CPU speed tier."""
    result={}
    cores=hw.get('cpu_cores') or 0
    ram=hw.get('ram_gb') or 0
    installed={s.casefold() for s in installed}
    for task in ('chat','code','embed','image'):
        choices=[]
        for m in models:
            if m.get('task')!=task:continue
            if task!='image' and not m.get('install_supported',True):continue
            tag=(m.get('ollama_tag') or '').casefold()
            present=tag in installed or (':' not in tag and tag+':latest' in installed)
            fit=fit_model(m,hw,present)
            if not fit['fits']:continue
            size=m['size_gb']
            gpu=fit['mode']=='gpu'
            if task in ('chat','code') and profile=='balanced' and not gpu:
                cap=0.6 if 0<cores<=2 or ram<5 else 2.2 if 0<cores<=4 else 8.0
                if size>cap:continue
            score=m.get('preference',min(90,10+size*7.5))
            if profile=='quick':
                key=(present,-size,score)
            elif profile=='quality':
                key=(score,gpu,present)
            else:
                key=(gpu,score+(4 if present else 0),-size)
            choices.append((key,m,fit))
        if not choices:
            result[task]=dict(model=None,reason='No model fits the current memory and storage budget.')
            continue
        _,model,fit=max(choices,key=lambda row:row[0])
        result[task]=dict(model=model,mode=fit['mode'],reason=fit['reason'])
    return result

def load_models(path):
    with open(path,encoding='utf-8') as f: data=json.load(f)
    models=data.get('models')
    if not isinstance(models,list):raise ValueError('models.json must contain a models array')
    required={'id','name','task','size_gb','license','source'}
    for i,m in enumerate(models):
        missing=required-set(m)
        if missing:raise ValueError(f'Model entry {i} missing fields: {sorted(missing)}')
    return models
