#!/usr/bin/env python3
"""Real ELF fixtures; no Valve code, no test profile in the shipping host."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
HOST=ROOT/'host/ioql-native-host'
TEST=ROOT/'host/integrity-test'

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

with tempfile.TemporaryDirectory(prefix='ioql-integrity-') as tmp:
    base=Path(tmp); steam=base/'Steam root'; libs=steam/'steamrt64';libs.mkdir(parents=True)
    runtime=base/'runtime with spaces';runtime.mkdir()
    proof=base/'proof';proof.mkdir(mode=0o700)
    service=libs/'steamservice.so';client=libs/'steamclient.so';shadow=runtime/'steamservice.so'
    def cc(file,code,*flags):
        subprocess.run(['cc','-x','c','-shared','-fPIC','-o',str(file),'-',*map(str,flags)],input=code,text=True,check=True)
    cc(service,'int fixture_service(void){return 42;}','-Wl,-soname,steamservice.so')
    cc(shadow,'int fixture_service(void){return -1;}','-Wl,-soname,steamservice.so')
    cc(client,'extern int fixture_service(void); void* service_address(void){return (void*)fixture_service;}','-L'+str(libs),'-Wl,--no-as-needed','-l:steamservice.so')
    for name,path in [('client',client),('service',service)]:
        prefix,size,end=map(int,subprocess.check_output([HOST,'--compat-prefix',path],text=True).split())
        with path.open('ab') as f:
            f.write(b'\0'*max(0,end-size)+b'fixture nonmapped metadata')
        prefix,size,end=map(int,subprocess.check_output([HOST,'--compat-prefix',path],text=True).split())
        dest=proof/name;dest.mkdir(mode=0o700)
        (dest/'prefix').write_text(str(prefix)+'\n');(dest/'tail').write_bytes(path.read_bytes()[prefix:])
        for file in dest.iterdir():file.chmod(0o600)
    original=client.read_bytes(); service_original=service.read_bytes()
    hashes=[sha(client),sha(service)]
    env=dict(os.environ,LD_LIBRARY_PATH=str(runtime)+':'+str(libs))
    def run(mode):
        subprocess.run([TEST,mode,steam,*hashes,proof,shadow],env=env,check=True,timeout=15)
    run('load');run('replace');run('modify');client.write_bytes(original)
    client.write_bytes(original+b'changed metadata');run('equivalent')
    service.write_bytes(service_original+b'changed service metadata');run('equivalent')
    tail=proof/'client/tail';data=tail.read_bytes();tail.write_bytes(data+b'corrupt');run('reject');tail.write_bytes(data)
    client.write_bytes(original[:int((proof/'client/prefix').read_text())-1]);run('reject')
    client.write_bytes(original);service.write_bytes(service_original)
    modified=bytearray(original);modified[0]^=1;client.write_bytes(modified);run('reject');client.write_bytes(original)
    (proof/'client/prefix').chmod(0o644);client.write_bytes(original+b'metadata');run('reject');(proof/'client/prefix').chmod(0o600)
    print('Open-FD full hash, exact/equivalent gates, corrupt proofs, metadata and inode changes: PASS')
    # The shipping host must reject a forged shell match status before a Valve
    # constructor or exported function can run. Use a harmless constructor marker.
    marker=base/'constructor-ran'
    cc(service,'#include <stdio.h>\n#include <stdlib.h>\n__attribute__((constructor)) static void start(void){const char* p=getenv("TEST_MARKER");if(p){FILE* f=fopen(p,"w");if(f)fclose(f);}}\nint CreateInterface(void){return 0;}')
    profile=subprocess.check_output([HOST,'--list-builds'],text=True).split()[0]
    for status in ('exact','equivalent'):
        real_env=dict(env,HOME=str(base),XDG_CACHE_HOME=str(base/'cache'),XDG_DATA_HOME=str(base/'data'),IOQL_STEAM_ROOT=str(steam),IOQL_BUILD_PROFILE=profile,IOQL_MATCH_KIND=status,TEST_MARKER=str(marker))
        result=subprocess.run([HOST,'--service-base'],env=real_env,capture_output=True,text=True,timeout=10)
        assert result.returncode==1 and not marker.exists(),(result.stdout,result.stderr)
        assert 'hash mismatch' in result.stderr or 'proof directory' in result.stderr,(result.stdout,result.stderr)
    lock=base/'cache/ioql-headless/host.lock';assert lock.is_file() and lock.stat().st_mode&0o777==0o600
    print('Shipping host rejects forged preflight status before dlopen; XDG host lock: PASS')
