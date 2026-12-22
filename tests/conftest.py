import sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import network_guard

@pytest.fixture(autouse=True)
def deny_non_loopback_network():
    network_guard.enable()
    yield
    network_guard.disable()
