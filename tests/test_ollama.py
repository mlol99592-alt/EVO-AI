import json, sys, threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.ollama import OllamaBackend

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def do_GET(self):
        body=json.dumps({'models':[{'name':'qwen3.5:4b','size':1024,'details':{'quantization_level':'Q4_K_M'}}]}).encode();self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_POST(self):
        self.server.last_request=(self.path,json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        if self.path=='/api/chat':lines=[{'message':{'content':'مرحباً'},'done':False},{'message':{'content':' بك'},'done':True}]
        elif self.path=='/api/embed':
            body=json.dumps({'embeddings':[[1.0,0.0],[0.0,1.0]]}).encode();self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body);return
        else:lines=[{'status':'pulling','completed':3,'total':9},{'status':'success'}]
        body=''.join(json.dumps(line)+'\n' for line in lines).encode();self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_DELETE(self):
        self.server.last_request=(self.path,json.loads(self.rfile.read(int(self.headers['Content-Length']))));self.server.last_method='DELETE'
        self.send_response(200);self.send_header('Content-Length','0');self.end_headers()

@pytest.fixture
def server():
    srv=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
    yield srv
    srv.shutdown();srv.server_close();thread.join(timeout=2)

def test_rejects_remote_and_non_http_hosts():
    with pytest.raises(ValueError):OllamaBackend('https://example.com')
    with pytest.raises(ValueError):OllamaBackend('http://192.0.2.8:11434')

def test_list_and_stream_chat_are_real_http_calls(server):
    api=OllamaBackend(f'http://127.0.0.1:{server.server_port}')
    assert api.list_models()==['qwen3.5:4b']
    assert ''.join(api.chat_stream('qwen3.5:4b',[{'role':'user','content':'مرحبا'}]))=='مرحباً بك'
    assert server.last_request[0]=='/api/chat'
    assert server.last_request[1]['stream'] is True

def test_model_alias_latest_matching():
    assert OllamaBackend.model_is_installed('bge-m3',['bge-m3:latest'])
    assert not OllamaBackend.model_is_installed('bge-m3',['qwen3.5:4b'])

def test_json_response_format_is_forwarded(server):
    api=OllamaBackend(f'http://127.0.0.1:{server.server_port}')
    list(api.chat_stream('qwen3.5:4b',[{'role':'user','content':'{}'}],response_format='json'))
    assert server.last_request[1]['format']=='json'

def test_model_pull_requires_explicit_confirmation(server):
    api=OllamaBackend(f'http://127.0.0.1:{server.server_port}')
    with pytest.raises(PermissionError):list(api.pull_model('qwen3.5:4b'))
    events=list(api.pull_model('qwen3.5:4b',confirmed_by_user=True))
    assert events[-1]['status']=='success'
    assert server.last_request[0]=='/api/pull'

def test_embeddings_and_model_details_are_local(server):
    api=OllamaBackend(f'http://127.0.0.1:{server.server_port}')
    assert api.list_model_details()[0]['details']['quantization_level']=='Q4_K_M'
    assert api.embed('bge-m3',['مرحبا','hello'])==[[1.0,0.0],[0.0,1.0]]
    assert server.last_request[0]=='/api/embed'
    assert server.last_request[1]['model']=='bge-m3'

def test_model_delete_requires_confirmation_and_uses_delete_method(server):
    api=OllamaBackend(f'http://127.0.0.1:{server.server_port}')
    with pytest.raises(PermissionError):api.delete_model('qwen3.5:4b')
    result=api.delete_model('qwen3.5:4b',confirmed_by_user=True)
    assert result['status']=='deleted'
    assert server.last_method=='DELETE' and server.last_request[1]['model']=='qwen3.5:4b'
