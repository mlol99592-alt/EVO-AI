"""Real loopback HTTP transport against a test server, not real image inference."""
import json
import threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from threading import Event
import pytest
from backend.comfy import ComfyClient

@pytest.fixture
def comfy_fixture():
    requests=[];state={'running':[],'history':{'job-1':{'outputs':{'7':{'images':[{'filename':'sample.png','subfolder':'','type':'output'}]}},'status':{'completed':True}}}}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            requests.append(('GET',self.path,None))
            result={'devices':[]} if self.path=='/system_stats' else {'CheckpointLoaderSimple':{'input':{'required':{'ckpt_name':[['sdxl.safetensors']]}}}} if self.path.startswith('/object_info') else {'queue_running':state['running']} if self.path=='/queue' else state['history'] if self.path.startswith('/history/') else {}
            data=b'\x89PNG\r\n\x1a\nfixture-only' if self.path.startswith('/view?') else json.dumps(result).encode()
            self.send_response(200);self.end_headers();self.wfile.write(data)
        def do_POST(self):
            payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])));requests.append(('POST',self.path,payload));self.send_response(200);self.end_headers();self.wfile.write(json.dumps({'prompt_id':'job-1'} if self.path=='/prompt' else {}).encode())
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:yield ComfyClient(f'http://127.0.0.1:{server.server_port}'),requests,state
    finally:server.shutdown();server.server_close();thread.join(3)

def test_discovery_submission_results_and_image_transport(comfy_fixture):
    client,requests,state=comfy_fixture
    assert client.discover()['checkpoints']==['sdxl.safetensors']
    graph=client.workflow('sdxl.safetensors','A star','',512,512,12,42)
    assert graph['5']['inputs']['positive']==['2',0] and graph['7']['class_type']=='SaveImage'
    job=client.submit(graph);images=client.wait(job,Event(),timeout=2)
    assert client.image(images[0]).startswith(b'\x89PNG')
    assert next(body for method,path,body in requests if path=='/prompt')['prompt']==graph

def test_cancel_does_not_interrupt_an_unrelated_running_job(comfy_fixture):
    client,requests,state=comfy_fixture;state['running']=[[0,'someone-else',{}]];cancel=Event();cancel.set()
    with pytest.raises(InterruptedError):client.wait('job-1',cancel)
    assert ('POST','/queue',{'delete':['job-1']}) in requests
    assert not any(path=='/interrupt' for _,path,_ in requests)
    state['running']=[[0,'job-1',{}]];client.cancel('job-1')
    assert ('POST','/interrupt',{}) in requests

def test_unavailable_and_external_backends_fail_cleanly():
    with pytest.raises(ValueError):ComfyClient('https://external.invalid')
    with pytest.raises(Exception):ComfyClient('http://127.0.0.1:1',timeout=.1).discover()
    with pytest.raises(ValueError):ComfyClient.workflow('model','prompt','',513,512,10,1)
