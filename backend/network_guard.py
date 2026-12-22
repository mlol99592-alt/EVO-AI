"""Process-level guard: only loopback and Unix sockets are allowed, always.

Model pulls are sent to the local Ollama daemon; the daemon performs the actual
transfer. No remote-network exception is opened in this Python process.
"""
import contextlib, ipaddress, socket, threading
_lock=threading.RLock(); _original={}; _state={'enabled':False,'blocked':[]}
class NetworkBlocked(RuntimeError):pass

def _loopback(host):
    if host=='localhost':return True
    try:return ipaddress.ip_address(host).is_loopback
    except (ValueError,TypeError):return False

def _check(address):
    if not _state['enabled'] or isinstance(address,(str,bytes)):return
    host=address[0]
    if isinstance(host,bytes):host=host.decode(errors='ignore')
    if not _loopback(host):
        _state['blocked'].append(str(host));raise NetworkBlocked(f'Offline mode blocked network connection to {host!r}')

def _connect(self,address):_check(address);return _original['connect'](self,address)
def _connect_ex(self,address):_check(address);return _original['connect_ex'](self,address)
def _getaddrinfo(host,*args,**kwargs):
    if _state['enabled'] and not _loopback(host):
        _state['blocked'].append(str(host));raise NetworkBlocked(f'Offline mode blocked DNS lookup for {host!r}')
    return _original['getaddrinfo'](host,*args,**kwargs)

def enable():
    with _lock:
        if _state['enabled']:return
        _original.update(connect=socket.socket.connect,connect_ex=socket.socket.connect_ex,getaddrinfo=socket.getaddrinfo)
        socket.socket.connect=_connect;socket.socket.connect_ex=_connect_ex;socket.getaddrinfo=_getaddrinfo
        _state['enabled']=True;_state['blocked'].clear()
def disable():
    with _lock:
        if not _state['enabled']:return
        socket.socket.connect=_original['connect'];socket.socket.connect_ex=_original['connect_ex'];socket.getaddrinfo=_original['getaddrinfo'];_state['enabled']=False

def is_enabled():return _state['enabled']
def blocked_attempts():return list(_state['blocked'])
@contextlib.contextmanager
def allow_explicit_download():
    """Marks an explicit download operation; does not permit remote sockets here."""
    if not _state['enabled']:raise RuntimeError('Network guard must remain enabled')
    yield
