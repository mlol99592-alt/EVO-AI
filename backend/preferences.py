"""Independent, explicit consent for history and personal memory."""
from __future__ import annotations
from dataclasses import dataclass

DEFAULTS = {
    'save_history':'1', 'long_term_memory':'1', 'automatic_memory_learning':'0',
    'automatic_memory_consent':'0', 'theme':'dark', 'interface_scale':'100',
    'comfy_url':'http://127.0.0.1:8188', 'ollama_url':'http://127.0.0.1:11434',
    'startup_page':'chat', 'auto_update_check':'0',
}

@dataclass(frozen=True)
class MemoryPreferences:
    save_history: bool = True
    long_term_memory: bool = True
    automatic_learning: bool = False

    @classmethod
    def read(cls, store):
        return cls(store.get_setting('save_history','1')=='1',
                   store.get_setting('long_term_memory','1')=='1',
                   store.get_setting('automatic_memory_learning','0')=='1' and
                   store.get_setting('automatic_memory_consent','0')=='1')

def enable_automatic_learning(store, *, explicitly_consented: bool):
    if not explicitly_consented:
        raise PermissionError('Automatic memory learning requires explicit opt-in.')
    store.set_setting('automatic_memory_consent','1')
    store.set_setting('automatic_memory_learning','1')
