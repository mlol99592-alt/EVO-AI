"""Package reviewed local artifacts; never include profiles, weights or credentials."""
from __future__ import annotations
import argparse,hashlib,json,re,shutil,zipfile
from pathlib import Path

ROOT_FILES={'.gitignore','README.md','LICENSE','SECURITY.md','THIRD_PARTY_NOTICES.md','TODO.md','DEVELOPMENT_CHECKLIST.md','UI_REFINEMENT_PLAN.md','pytest.ini','requirements.txt','requirements-runtime.txt','requirements-build-windows.txt','models.json','version.json','update-source.json','install.bat','install.sh','run.bat','run.sh'}
BUILD_FILES={'build.ps1','EVO-AI.iss','EVO-AI.spec','runtime-lock.json','version_info.txt'}

def source_files(root):
    for name in sorted(ROOT_FILES):
        if (root/name).is_file():yield root/name
    for folder in ('backend','ui','tests','scripts','.github','docs','assets','third_party'):
        for path in sorted((root/folder).rglob('*')):
            if not path.is_file() or path.is_symlink():continue
            if any(part in ('__pycache__','.git','.pytest_cache') for part in path.relative_to(root).parts):continue
            if path.suffix.lower() in ('.py','.yml','.yaml','.md','.json','.txt','.png','.ico','.ttf','.otf') or path.name.startswith(('LICENSE','NOTICE','COPYING')):yield path
    for name in sorted(BUILD_FILES):yield root/'build/windows'/name

def digest(path):
    sha=hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):sha.update(chunk)
    return sha.hexdigest()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output',required=True);args=parser.parse_args();root=Path(__file__).resolve().parents[1];output=Path(args.output).resolve();output.mkdir(parents=True,exist_ok=True)
    version=json.loads((root/'version.json').read_text())['version']
    if not re.fullmatch(r'\d+\.\d+\.\d+',version):raise ValueError('Invalid release version.')
    smoke=json.loads((root/'dist/frozen-smoke.json').read_text())
    if smoke.get('version')!=version or not smoke.get('passed'):raise RuntimeError('A matching successful frozen-bundle report is required.')
    installer=output/f'EVO-AI-Setup-{version}.exe';shutil.copy2(root/'dist/installer/EVO-AI-Setup.exe',installer)
    source=output/f'EVO-AI-source-{version}.zip';inventory=[]
    with zipfile.ZipFile(source,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as archive:
        for path in source_files(root):
            relative=path.relative_to(root).as_posix();inventory.append(relative);archive.write(path,'EVO-AI/'+relative)
    with zipfile.ZipFile(source) as archive:
        assert archive.testzip() is None
        assert not any(name.endswith(('.sqlite3','.db','.pyc')) or '/data/' in name or '/models/blobs/' in name for name in archive.namelist())
    print(f'Source: {len(inventory)} reviewed source/license/resource files',flush=True)
    portable=output/f'EVO-AI-Windows-standalone-{version}.zip';bundle=root/'dist/EVO AI'
    with zipfile.ZipFile(portable,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1) as archive:
        for path in sorted(bundle.rglob('*')):
            if path.is_file():archive.write(path,'EVO AI/'+path.relative_to(bundle).as_posix())
    with zipfile.ZipFile(portable) as archive:
        if archive.testzip() is not None:raise RuntimeError('Standalone ZIP failed full CRC verification.')
        for name in ('EVO AI.exe','_internal/runtime/ollama/ollama.exe','_internal/assets/fonts/NotoSansArabic.ttf'):
            if 'EVO AI/'+name not in archive.namelist():raise RuntimeError('Missing packaged resource: '+name)
    report={'version':version,'source_files':inventory,'artifacts':[{'name':p.name,'bytes':p.stat().st_size,'sha256':digest(p)} for p in (installer,source,portable)],'source_crc_verified':True,'portable_crc_verified':True}
    (output/f'EVO-AI-{version}-artifacts.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    (output/f'SHA256SUMS-{version}.txt').write_text(''.join(row['sha256']+'  '+row['name']+'\n' for row in report['artifacts']),encoding='ascii')
    print(json.dumps({key:value for key,value in report.items() if key!='source_files'},indent=2),flush=True)

if __name__=='__main__':main()
