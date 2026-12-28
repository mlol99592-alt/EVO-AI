"""Ollama adapter restricted to loopback and local-only APIs."""
import json, math, urllib.error, urllib.request, socket,http.client,io,select,time
from urllib.parse import urlparse

LOOPBACK={'127.0.0.1','localhost','::1'}
_DEFAULT_BASE_URL='http://127.0.0.1:11434'
class BackendError(RuntimeError):pass

def is_embedding_model(name):
    return any(part in name.casefold() for part in ('embed','bge-m3','all-minilm'))

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise BackendError('Local Ollama API redirects are not permitted.')

class _CancellableHTTPHandler(urllib.request.HTTPHandler):
    """Expose the loopback socket before headers/first inference token arrive."""
    def __init__(self,owner):super().__init__();self.owner=owner
    def http_open(self,request):
        owner=self.owner
        class PolledSocketIO(socket.SocketIO):
            def readinto(self,buffer):
                timeout=self._sock.gettimeout();deadline=time.monotonic()+timeout if timeout is not None else None
                while True:
                    if owner._cancel_requested:return 0
                    remaining=deadline-time.monotonic() if deadline is not None else .2
                    if remaining<=0:raise TimeoutError('Local backend read timed out.')
                    if select.select([self._sock],[],[],min(.2,remaining))[0]:
                        if owner._cancel_requested:return 0
                        return super().readinto(buffer)
        class ResponseSocket:
            def __init__(self,sock):self.sock=sock
            def makefile(self,mode):
                raw=PolledSocketIO(self.sock,mode)
                # Match socket.makefile ownership: urllib closes its connection
                # after headers, while HTTPResponse must retain the descriptor.
                self.sock._io_refs+=1
                return io.BufferedReader(raw)
        class Response(http.client.HTTPResponse):
            def __init__(self,sock,*args,**kwargs):super().__init__(ResponseSocket(sock),*args,**kwargs)
        class Connection(http.client.HTTPConnection):
            response_class=Response
            def connect(self):
                super().connect();owner._active_socket=self.sock
                if owner._cancel_requested:self.sock.close();raise OSError('Local request cancelled.')
        return self.do_open(Connection,request)

def model_is_installed(tag,installed):
    if not tag:return False
    base=tag.split(':',1)[0]
    return any(name==tag or name==base or (':' not in tag and name==base+':latest') for name in installed)

class OllamaBackend:
    def __init__(self,base_url=None,timeout=120):
        base_url=base_url or _DEFAULT_BASE_URL
        parsed=urlparse(base_url)
        if parsed.scheme!='http' or parsed.hostname not in LOOPBACK or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in ('','/'):
            raise ValueError('EVO AI accepts only local Ollama over HTTP on a loopback address')
        if parsed.port is not None and not 1<=parsed.port<=65535:raise ValueError('The local backend port must be between 1 and 65535.')
        self.base=base_url.rstrip('/');self.timeout=timeout
        # Local prompts must never be sent through system HTTP proxies or an
        # HTTP redirect, even when the optional offline guard is disabled.
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect(),_CancellableHTTPHandler(self))
        self._active_response=None;self._active_socket=None;self._cancel_requested=False
    def cancel_current(self):
        self._cancel_requested=True
        try:
            if self._active_socket:self._active_socket.shutdown(socket.SHUT_RDWR)
        except OSError:pass
        response=self._active_response
        try:
            sock=response.fp.raw._sock
            sock.shutdown(socket.SHUT_RDWR)
        except (AttributeError,OSError):pass
    def _request(self,path,payload=None,timeout=None,method=None):
        if self._cancel_requested:raise BackendError('Local request cancelled.')
        data=json.dumps(payload).encode() if payload is not None else None
        req=urllib.request.Request(self.base+path,data=data,headers={'Content-Type':'application/json'},method=method or ('POST' if data is not None else 'GET'))
        try:
            response=self.opener.open(req,timeout=timeout or self.timeout)
            self._active_response=response
            return response
        except urllib.error.HTTPError as e:
            detail=e.read().decode(errors='replace')[:500]
            raise BackendError(f'Ollama returned HTTP {e.code}: {detail}') from e
        except TimeoutError as e:
            raise BackendError('Local Ollama timed out. The model may still be loading. Retry, or choose CPU compatibility mode in Advanced settings and restart if GPU inference hangs.') from e
        except (urllib.error.URLError,ConnectionError,OSError) as e:
            raise BackendError(f'Cannot reach local Ollama at {self.base}. Start Ollama and retry.') from e
    def is_running(self):
        try:
            with self._request('/api/tags',timeout=3) as r:json.load(r)
            return True
        except BackendError:return False
    def list_model_details(self):
        try:
            with self._request('/api/tags',timeout=5) as r:data=json.load(r)
            return [m for m in data.get('models',[]) if m.get('name')]
        except (BackendError,ValueError) as e:
            if isinstance(e,BackendError):raise
            raise BackendError('Ollama returned invalid model-list JSON.') from e
    def list_models(self):return [m['name'] for m in self.list_model_details()]
    def show_model(self,model):
        with self._request('/api/show',{'model':model},timeout=10) as response:return json.load(response)
    @staticmethod
    def model_is_installed(tag,installed):
        return model_is_installed(tag,installed)
    def chat_stream(self,model,messages,temperature=0.7,cancel=None,options=None,response_format=None):
        if not model:raise ValueError('Select an installed model before sending a message.')
        if model.lower().endswith((':cloud','-cloud')):raise BackendError('Cloud model tags are not supported. Select a downloaded local model.')
        generation={'temperature':max(0.0,min(2.0,float(temperature)))}
        for key,value in (options or {}).items():
            if key in {'num_ctx','num_predict','top_p','top_k','seed','repeat_penalty'}:generation[key]=value
        payload={'model':model,'messages':messages,'stream':True,'options':generation}
        # The 2B GGUF is the low-resource chat pick. Use its native direct
        # response mode so reasoning cannot exhaust the visible reply budget.
        if model.casefold()=='hf.co/unsloth/qwen3.5-2b-gguf:q4_k_m':
            payload['think']=False
        # This HF template always opens a thinking block. Close it in the
        # assistant prefix for short budgets so the reply has room to stream.
        if (model.casefold()=='hf.co/qwen/qwen3-0.6b-gguf:q8_0' and messages
                and messages[-1].get('role')=='user' and 0<int(generation.get('num_predict') or 0)<=256):
            payload['messages']=[*messages,{'role':'assistant','content':'<think>\n\n</think>\n\n'}]
            payload['think']=False
        if response_format=='json':payload['format']='json'
        elif isinstance(response_format,dict):payload['format']=response_format
        finished=False
        visible=False
        with self._request('/api/chat',payload,timeout=self.timeout) as response:
            for line in response:
                if cancel is not None and cancel.is_set():break
                if not line.strip():continue
                try:obj=json.loads(line)
                except json.JSONDecodeError as e:raise BackendError('Ollama returned malformed streaming data.') from e
                if obj.get('error'):raise BackendError(obj['error'])
                content=(obj.get('message') or {}).get('content','')
                if content:
                    visible=visible or bool(content.strip())
                    yield content
                if obj.get('done'):finished=True;break
        if finished and not visible and not (cancel is not None and cancel.is_set()):
            raise BackendError('No answer text was returned. Increase the response limit in Settings or choose a smaller model.')
        if not finished and not (cancel is not None and cancel.is_set()):
            raise BackendError('Ollama closed the chat stream before completion. Please retry.')
    def embed(self,model,texts):
        if not model:raise BackendError('Select or install a local embedding model first (for example bge-m3).')
        texts=list(texts)
        if not texts:return []
        payload={'model':model,'input':texts,'truncate':True}
        try:
            with self._request('/api/embed',payload,timeout=max(self.timeout,300)) as response:data=json.load(response)
        except (BackendError,ValueError) as e:
            if isinstance(e,BackendError):raise
            raise BackendError('Ollama returned invalid embedding JSON.') from e
        vectors=data.get('embeddings')
        if not isinstance(vectors,list) or len(vectors)!=len(texts):raise BackendError('Embedding response count did not match input count.')
        normalized=[]
        for vector in vectors:
            if not isinstance(vector,list) or not vector:raise BackendError('Ollama returned an empty embedding.')
            try:row=[float(x) for x in vector]
            except (TypeError,ValueError) as e:raise BackendError('Embedding contained non-numeric values.') from e
            if not all(math.isfinite(x) for x in row):raise BackendError('Embedding contained invalid numeric values.')
            normalized.append(row)
        dimensions={len(v) for v in normalized}
        if len(dimensions)!=1:raise BackendError('Embedding vectors have inconsistent dimensions.')
        return normalized
    def _prepare_hf_metadata(self,tag,cancel):
        # Some registry metadata responses lack a redirect required by Ollama.
        # Only seed the exact small, content-addressed files for this download.
        import hashlib
        from backend.paths import resource_dir
        manifest=resource_dir()/'assets'/'hf-metadata.json'
        entries=json.loads(manifest.read_text(encoding='utf-8')).get(tag,{})
        for digest,text in entries.items():
            if cancel is not None and cancel.is_set():return
            data=text.encode('utf-8')
            if len(data)>65536 or digest!='sha256:'+hashlib.sha256(data).hexdigest():
                raise BackendError('Model metadata check failed. Repair the EVO AI installation.')
            request=urllib.request.Request(self.base+'/api/blobs/'+digest,data=data,
                headers={'Content-Type':'application/octet-stream'},method='POST')
            try:
                with self.opener.open(request,timeout=15) as res:res.read()
            except OSError as exc:
                raise BackendError('Local engine could not prepare Hugging Face files. Restart EVO AI and retry.') from exc

    def pull_model(self,tag,confirmed_by_user=False,cancel=None):
        if not confirmed_by_user:raise PermissionError('Model downloads require an explicit user click.')
        if not tag or any(c.isspace() for c in tag):raise ValueError('Invalid model tag.')
        if tag.startswith('hf.co/'):
            self._prepare_hf_metadata(tag,cancel)
            if cancel is not None and cancel.is_set():return
        finished=False
        with self._request('/api/pull',{'model':tag,'stream':True},timeout=3600) as response:
            for line in response:
                if cancel is not None and cancel.is_set():break
                if line.strip():
                    try:event=json.loads(line)
                    except json.JSONDecodeError as e:raise BackendError('Ollama returned malformed download progress data.') from e
                    if event.get('error'):raise BackendError(event['error'])
                    if event.get('status')=='success':finished=True
                    yield event
        if not finished and not (cancel is not None and cancel.is_set()):
            raise BackendError('Model download ended before Ollama confirmed success. Retry to resume.')
    def delete_model(self,model,confirmed_by_user=False):
        if not confirmed_by_user:raise PermissionError('Model deletion requires an explicit user confirmation.')
        if not model or any(c.isspace() for c in model):raise ValueError('Invalid model name.')
        with self._request('/api/delete',{'model':model},timeout=60,method='DELETE') as response:
            body=response.read()
            if body:
                try:return json.loads(body)
                except json.JSONDecodeError:return {'status':'deleted'}
            return {'status':'deleted'}

def configure_local_endpoint(url):
    global _DEFAULT_BASE_URL
    validated=OllamaBackend(base_url=url)
    _DEFAULT_BASE_URL=validated.base
