import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import hardware

ROOT=Path(__file__).resolve().parents[1]
MODELS=hardware.load_models(ROOT/'models.json')
def hw(ram,vram=0,vendor='nvidia'):
    return {'ram_gb':ram,'gpu':{'vendor':vendor,'name':'test gpu','vram_gb':vram} if vram else None,'free_disk_gb':100}

def test_tier_boundaries():
    assert hardware.classify(hw(8))=='LOW'
    assert hardware.classify(hw(16))=='MID'
    assert hardware.classify(hw(8,6))=='MID'
    assert hardware.classify(hw(32,12))=='HIGH'
    assert hardware.classify(hw(32,24))=='ULTRA'

def test_low_device_recommends_small_chat_and_code_without_image():
    rec=hardware.recommend(hw(8),MODELS)
    assert rec['chat']['model']['id']=='qwen3.5-4b'
    assert rec['code']['model']['id']=='qwen25-coder-1.5b'
    assert rec['image']['model'] is None

def test_recommendations_obey_gpu_headroom():
    for machine in (hw(8),hw(16),hw(16,8),hw(32,12),hw(64,24)):
        for result in hardware.recommend(machine,MODELS).values():
            model=result['model']
            if model and result.get('mode')=='gpu':
                assert model['size_gb']*hardware.HEADROOM<=machine['gpu']['vram_gb']

def test_larger_machine_gets_at_least_as_large_chat_model():
    small=hardware.recommend(hw(16,8),MODELS)['chat']['model']['size_gb']
    large=hardware.recommend(hw(64,24),MODELS)['chat']['model']['size_gb']
    assert large>=small

def test_catalog_entries_have_license_and_source():
    assert all(m.get('license') and m.get('source') for m in MODELS)

def test_probe_failure_degrades_to_unknown(monkeypatch):
    monkeypatch.setattr(hardware,'_ram_gb',lambda:None)
    monkeypatch.setattr(hardware,'_gpu',lambda:None)
    report=hardware.detect('/nonexistent/path')
    assert report['ram_gb'] is None and report['gpu'] is None
