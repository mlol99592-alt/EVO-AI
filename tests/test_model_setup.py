from backend.hardware import recommend
from backend.model_registry import ModelRegistry
from backend.ollama import OllamaBackend
from backend.paths import resource_dir
import hashlib,json,pytest

def test_cpu_limits_and_cache():
    models=ModelRegistry().entries
    for cores,ram,limit in [(2,4,0.6),(4,8,2.2)]:
        hw=dict(cpu_cores=cores,ram_gb=ram,free_disk_gb=25,cpu_only=True,gpu={'vram_gb':24})
        result=recommend(hw,models)['chat']
        assert result['model'] and result['mode']=='cpu' and result['model']['size_gb']<=limit
        hw['free_disk_gb']=0
        assert recommend(hw,models)['chat']['model'] is None
        tag='qwen2.5:0.5b'
        assert recommend(hw,models,[tag],'quick')['chat']['model']['ollama_tag']==tag

def test_hub_tags_and_metadata():
    registry=ModelRegistry()
    entries=registry.search('Hugging Face')
    metadata=json.loads((resource_dir()/'assets/hf-metadata.json').read_text(encoding='utf8'))
    assert len(entries)>=13 and set(metadata)=={m['ollama_tag'] for m in entries}
    for m in entries:
        tag=m['ollama_tag']
        assert registry.lookup(tag.lower())==next(x for x in registry.entries if x['id']==m['id'])
        assert registry.search(installed=[tag.lower()],tab='installed')[0]['id']==m['id']
        for digest,text in metadata[tag].items():
            assert 'sha256:'+hashlib.sha256(text.encode()).hexdigest()==digest
    assert {'NVIDIA','Alibaba'}<={m['maker'] for m in entries}

def test_requires_consent_before_hub_preparation(monkeypatch):
    api=OllamaBackend()
    monkeypatch.setattr(api,'_prepare_hf_metadata',lambda *args:pytest.fail('unexpected preparation'))
    with pytest.raises(PermissionError):
        list(api.pull_model('hf.co/Qwen/Qwen3-0.6B-GGUF:Q8_0'))
