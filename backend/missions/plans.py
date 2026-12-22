"""An allowlisted plan language, never Python/shell or model-provided tool code."""
from __future__ import annotations
import hashlib,json,re
from pathlib import PureWindowsPath

TOOLS = {
    'list_files': {'path'},
    'read_text': {'path'},
    'draft_text': {'instruction','sources'},
    'create_text': {'path','source'},
    'verify_file': {'path','contains'},
}

def _argument_schema(name):
    if name in ('sources','contains'):return {'type':'array','items':{'type':'string'},'maxItems':10}
    return {'type':'string'}

PLAN_SCHEMA={'type':'object','additionalProperties':False,
    'required':['version','summary','questions','steps'],
    'properties':{'version':{'type':'integer','enum':[1]},'summary':{'type':'string'},
        'questions':{'type':'array','items':{'type':'string'},'maxItems':5},
        'steps':{'type':'array','maxItems':12,'items':{'oneOf':[
            {'type':'object','additionalProperties':False,'required':['id','title','tool','args'],
             'properties':{'id':{'type':'string'},'title':{'type':'string'},'tool':{'type':'string','enum':[tool]},
                'args':{'type':'object','additionalProperties':False,'required':sorted(fields),'properties':{key:_argument_schema(key) for key in sorted(fields)}}}}
            for tool,fields in TOOLS.items()]}}}}
READ_SUFFIXES={'.txt','.md','.csv','.json','.py','.js','.ts','.jsx','.tsx','.html','.css','.lua','.luau','.yaml','.yml','.toml','.xml','.sql','.ini','.cfg','.rs','.go','.c','.cpp','.h','.cs'}
WRITE_SUFFIXES={'.txt','.md','.csv','.json','.py','.js','.ts','.html','.css'}
STATES={'Planning','Ready','Running','Waiting for Approval','Paused','Completed','Failed','Cancelled'}
TERMINAL={'Completed','Cancelled'}
SENSITIVE_NAMES={'credentials','credentials.json','credentials.txt','passwords.txt','secrets.json','secrets.txt','tokens.json','token.json','service-account.json','kubeconfig','id_rsa','id_ed25519'}

def relative_path(value, *, directory=False):
    if not isinstance(value,str) or len(value)>240:raise ValueError('Use a relative path of at most 240 characters.')
    value=value.replace('\\','/')
    if value=='.' and directory:return value
    parts=value.split('/')
    reserved={'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}
    if not value or PureWindowsPath(value).drive or value.startswith('/') or any(
        not p or p.startswith('.') or p.casefold() in SENSITIVE_NAMES or p.rstrip(' .')!=p or p.split('.')[0].upper() in reserved or
        re.search(r'[<>:"|?*\x00-\x1f]',p) for p in parts
    ):raise ValueError('Paths must stay inside the selected folder, without hidden, linked or reserved names.')
    return value

def validate_plan(value,*,allow_missing_checks=False):
    if isinstance(value,str):
        if len(value.encode('utf-8'))>48_000:raise ValueError('The plan exceeds 48 KB.')
        value=json.loads(value)
    if not isinstance(value,dict) or set(value)!={'version','summary','questions','steps'} or type(value['version']) is not int or value['version']!=1:
        raise ValueError('A version 1 mission plan with summary, questions and steps is required.')
    if not isinstance(value['summary'],str) or not 1<=len(value['summary'])<=2000:raise ValueError('The plan needs a concise summary.')
    if not isinstance(value['questions'],list) or len(value['questions'])>5 or any(not isinstance(q,str) or not 1<=len(q)<=500 for q in value['questions']):raise ValueError('Invalid clarification questions.')
    steps=value['steps']
    if not isinstance(steps,list) or not (0 if value['questions'] else 1)<=len(steps)<=12:raise ValueError('A mission supports 1–12 bounded steps, or clarification questions without execution.')
    seen=set();created=[];verified=set()
    for step in steps:
        if not isinstance(step,dict) or set(step)!={'id','title','tool','args'}:raise ValueError('Each step needs id, title, tool and args only.')
        sid=step['id'];tool=step['tool'];args=step['args']
        if not isinstance(sid,str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,30}',sid) or sid in seen:raise ValueError('Use unique, short step IDs.')
        if not isinstance(step['title'],str) or not 1<=len(step['title'])<=160:raise ValueError('Each step needs a short title.')
        if tool not in TOOLS or not isinstance(args,dict) or set(args)!=TOOLS[tool]:raise ValueError('Unsupported tool or arguments; arbitrary commands are never accepted.')
        if 'path' in args:
            args['path']=relative_path(args['path'],directory=tool=='list_files')
            if tool in ('read_text','verify_file') and PureWindowsPath(args['path']).suffix.lower() not in READ_SUFFIXES:raise ValueError('Only supported UTF-8 text files can be read or verified.')
        if tool=='draft_text':
            if not isinstance(args['instruction'],str) or not 1<=len(args['instruction'])<=4000:raise ValueError('A bounded drafting instruction is required.')
            sources=args['sources']
            if not isinstance(sources,list) or len(sources)>6 or any(s not in seen for s in sources):raise ValueError('Sources must refer to earlier steps.')
        if tool=='create_text':
            if args['source'] not in seen:raise ValueError('Created text must come from an earlier step.')
            if PureWindowsPath(args['path']).suffix.lower() not in WRITE_SUFFIXES:raise ValueError('This output file type is not supported.')
            if args['path'].casefold() in {p.casefold() for p in created}:raise ValueError('An output path can only be created once.')
            created.append(args['path'])
        if tool=='verify_file':
            if not isinstance(args['contains'],list) or len(args['contains'])>10 or any(not isinstance(s,str) or not 1<=len(s)<=200 for s in args['contains']):raise ValueError('Invalid required-text checks.')
            if args['path'] in created:verified.add(args['path'])
        seen.add(sid)
    if set(created)-verified and not allow_missing_checks:raise ValueError('Every created output needs a later verify_file step.')
    return json.loads(json.dumps(value,ensure_ascii=False))

def compile_proposal(value):
    """Trusted policy adds visible mandatory file checks to a model proposal.

    This cannot add permissions, writes, input files, or unsupported actions.
    The completed plan still needs user approval; checks must actually execute.
    """
    plan=validate_plan(value,allow_missing_checks=True);added=0;ids={s['id'] for s in plan['steps']}
    for index,step in enumerate(list(plan['steps'])):
        if step['tool']!='create_text':continue
        path=step['args']['path']
        if any(s['tool']=='verify_file' and s['args']['path']==path for s in plan['steps'][index+1:]):continue
        number=1
        while f'check_output_{number}' in ids:number+=1
        sid=f'check_output_{number}';ids.add(sid)
        plan['steps'].append({'id':sid,'title':'Verify new output · '+path[:100],'tool':'verify_file','args':{'path':path,'contains':[]}});added+=1
    return validate_plan(plan),added

def plan_hash(plan):
    return hashlib.sha256(json.dumps(validate_plan(plan),sort_keys=True,ensure_ascii=False).encode('utf-8')).hexdigest()

def inventory_plan():
    return validate_plan({'version':1,'summary':'List the selected folder and save a verified inventory. Originals remain unchanged.','questions':[], 'steps':[
        {'id':'files','title':'Inspect the selected folder','tool':'list_files','args':{'path':'.'}},
        {'id':'report','title':'Create evo-inventory.md','tool':'create_text','args':{'path':'evo-inventory.md','source':'files'}},
        {'id':'check','title':'Verify the saved inventory','tool':'verify_file','args':{'path':'evo-inventory.md','contains':['# File inventory']}},
    ]})
