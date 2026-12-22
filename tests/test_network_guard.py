import socket,sys
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend import network_guard as guard

@pytest.fixture(autouse=True)
def guarded():
    guard.enable()
    yield
    guard.disable()

def test_blocks_remote_ip_without_network_attempt():
    with pytest.raises(guard.NetworkBlocked):socket.create_connection(('203.0.113.9',80),timeout=.1)
    assert '203.0.113.9' in guard.blocked_attempts()

def test_blocks_external_dns():
    with pytest.raises(guard.NetworkBlocked):socket.getaddrinfo('example.invalid',443)

def test_allows_localhost_socket():
    listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen(1)
    client=socket.create_connection(('127.0.0.1',listener.getsockname()[1]),timeout=2)
    accepted,_=listener.accept();client.close();accepted.close();listener.close()

def test_download_marker_does_not_open_remote_socket():
    with guard.allow_explicit_download():
        with pytest.raises(guard.NetworkBlocked):socket.getaddrinfo('example.invalid',443)
