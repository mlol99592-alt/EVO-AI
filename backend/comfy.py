"""Optional loopback-only ComfyUI: native checkpoint workflow and scoped cancel."""
from __future__ import annotations
import json,time,uuid,urllib.request,urllib.parse
from backend.ollama import OllamaBackend,_NoRedirect

class ComfyClient:
    def __init__(self,url='http://127.0.0.1:8188',timeout=8):
        self.base=OllamaBackend(url).base;self.timeout=timeout
        self.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect())
    def request(self,path,payload=None,binary=False):
        request=urllib.request.Request(self.base+path,data=json.dumps(payload).encode() if payload is not None else None,headers={'Content-Type':'application/json'})
        with self.opener.open(request,timeout=self.timeout) as response:
            raw=response.read(32_000_001)
            if len(raw)>32_000_000:raise ValueError('ComfyUI response exceeds the 32 MB limit.')
            return raw if binary else json.loads(raw)
    def discover(self):
        stats=self.request('/system_stats');nodes=self.request('/object_info/CheckpointLoaderSimple')
        checkpoints=nodes.get('CheckpointLoaderSimple',{}).get('input',{}).get('required',{}).get('ckpt_name',[[]])[0]
        return {'stats':stats,'checkpoints':checkpoints}
    @staticmethod
    def workflow(checkpoint,prompt,negative,width,height,steps,seed,cfg=7.0):
        if not checkpoint:raise ValueError('Choose an installed ComfyUI checkpoint.')
        if width%64 or height%64 or not 256<=width<=2048 or not 256<=height<=2048:raise ValueError('Dimensions must be multiples of 64 between 256 and 2048.')
        if not 1<=steps<=100:raise ValueError('Steps must be 1–100.')
        return {
          '1':{'class_type':'CheckpointLoaderSimple','inputs':{'ckpt_name':checkpoint}},
          '2':{'class_type':'CLIPTextEncode','inputs':{'text':prompt,'clip':['1',1]}},
          '3':{'class_type':'CLIPTextEncode','inputs':{'text':negative,'clip':['1',1]}},
          '4':{'class_type':'EmptyLatentImage','inputs':{'width':width,'height':height,'batch_size':1}},
          '5':{'class_type':'KSampler','inputs':{'seed':seed,'steps':steps,'cfg':cfg,'sampler_name':'euler','scheduler':'normal','denoise':1.0,'model':['1',0],'positive':['2',0],'negative':['3',0],'latent_image':['4',0]}},
          '6':{'class_type':'VAEDecode','inputs':{'samples':['5',0],'vae':['1',2]}},
          '7':{'class_type':'SaveImage','inputs':{'filename_prefix':'EVO_AI','images':['6',0]}},
        }
    def submit(self,workflow):
        result=self.request('/prompt',{'prompt':workflow,'client_id':str(uuid.uuid4())})
        if result.get('error') or not result.get('prompt_id'):raise ValueError('ComfyUI rejected the workflow: '+str(result.get('error',result))[:500])
        return result['prompt_id']
    def cancel(self,prompt_id):
        queue=self.request('/queue')
        running=[entry[1] for entry in queue.get('queue_running',[]) if len(entry)>1]
        if prompt_id in running:self.request('/interrupt',{})
        else:self.request('/queue',{'delete':[prompt_id]})
    def wait(self,prompt_id,cancel,timeout=600):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            if cancel.is_set():self.cancel(prompt_id);raise InterruptedError('Image generation cancellation requested.')
            history=self.request('/history/'+urllib.parse.quote(prompt_id,safe=''))
            entry=history.get(prompt_id)
            if entry:
                if entry.get('status',{}).get('status_str')=='error':raise RuntimeError('ComfyUI generation failed. Inspect its local console for node errors.')
                images=[image for output in entry.get('outputs',{}).values() for image in output.get('images',[])]
                if images:return images
                if entry.get('status',{}).get('completed'):raise RuntimeError('Workflow completed without a generated image.')
            cancel.wait(.5)
        # A timed-out request is scoped to this job; never clear the shared queue.
        self.cancel(prompt_id);raise TimeoutError('Image generation timed out; this job was cancelled.')
    def image(self,descriptor):
        query=urllib.parse.urlencode({key:descriptor.get(key,'') for key in ('filename','subfolder','type')})
        return self.request('/view?'+query,binary=True)
