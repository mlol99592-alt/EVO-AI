"""One application version for source, packaged UI and release checks."""
import json
from backend.paths import resource_dir

SOURCE_VERSION = '0.6.0'

def app_version() -> str:
    path = resource_dir() / 'version.json'
    if path.is_file():
        return str(json.loads(path.read_text(encoding='utf-8'))['version'])
    return SOURCE_VERSION
