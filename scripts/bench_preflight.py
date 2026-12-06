#!/usr/bin/env python3
"""Measure exact-match shell orchestration and the bounded ELF report offline.

Fixture hashes are computed from harmless generated objects and accepted only
by a temporary mock host. The shipping host/profile are never altered or used
for authentication in this benchmark.
"""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import statistics
import struct
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result={'method':'offline shell/loader fixture and static ELF report; no real Steam libraries or login'}
    env={k:v for k,v in os.environ.items() if not k.startswith('IOQL_') and k not in ('LD_LIBRARY_PATH','LD_PRELOAD','LD_AUDIT')}
    def run(cmd,**kw):return subprocess.run(list(map(str,cmd)),check=True,env=kw.pop('env',env),**kw)
    with tempfile.TemporaryDirectory(prefix='ioql-preflight-bench-') as tmp:
        root=Path(tmp);steam=root/'Steam root';libs=steam/'steamrt64';libs.mkdir(parents=True)
        seed=root/'seed.so'
        run(['cc','-x','c','-shared','-fPIC','-o',seed,'-'],input='#include <stdio.h>\nint CreateInterface(void){return puts("fixture");}\n',text=True)
        for name,size in (('steamclient.so',32),('steamservice.so',8),('libvideo.so',1)):
            target=libs/name;shutil.copy2(seed,target)
            with target.open('r+b') as f:f.truncate(size*1024*1024)
        digests={name:hashlib.sha256((libs/name).read_bytes()).hexdigest() for name in ('steamclient.so','steamservice.so')}
        commands=root/'commands';commands.mkdir();trace=root/'trace'
        for name in ('sha256sum','ldd','awk','grep','sort','tr','readlink','dirname'):
            actual=shutil.which(name)
            if not actual:raise RuntimeError(f'{name} unavailable')
            f=commands/name;f.write_text(f'#!/bin/sh\nprintf "{name}\\n" >> "$BENCH_TRACE"\nexec "{actual}" "$@"\n');f.chmod(0o700)
        result['preflight']={}
        for label,tree in [('baseline',a.baseline.resolve()),('candidate',ROOT)]:
            harness=root/label;harness.mkdir();shutil.copy2(tree/'host/run.sh',harness/'run.sh')
            fake=harness/'ioql-native-host';fake.write_text('''#!/bin/sh
printf 'host:%s\\n' "$1" >> "$BENCH_TRACE"
case "$1" in
--match-build) [ "$2" = "$BENCH_CLIENT" ] && [ "$3" = "$BENCH_SERVICE" ] && echo synthetic-profile;;
--managed) exit 0;;
*) exit 9;;
esac
''');fake.chmod(0o700)
            e=dict(env,HOME=str(root),XDG_DATA_HOME=str(root/'data'),XDG_CACHE_HOME=str(root/'cache'),IOQL_STEAM_ROOT=str(steam),BENCH_TRACE=str(trace),PATH=str(commands)+':'+env['PATH'],BENCH_CLIENT=digests['steamclient.so'],BENCH_SERVICE=digests['steamservice.so'])
            samples=[];counts=[]
            for _ in range(7):
                trace.write_text('');start=time.perf_counter_ns()
                r=run([harness/'run.sh','--managed','9'],env=e,capture_output=True,text=True,timeout=15)
                samples.append((time.perf_counter_ns()-start)/1e6)
                assert 'Native runtime: dependency preflight passed' in r.stdout
                count=Counter(trace.read_text().splitlines());assert count['sha256sum']==(4 if label=='baseline' else 2) and count['ldd']==3
                counts.append(dict(count))
            result['preflight'][label]={'samples_ms':samples,'median_ms':statistics.median(samples),'observed_external_commands':counts,'sha256_input_bytes':2*(32+8)*1024*1024}
        # A sparse, large PT_LOAD diagnostic fixture. It is never dlopened.
        report=root/'report.so';shutil.copy2(seed,report);length=128*1024*1024
        with report.open('r+b') as fd:
            eh=fd.read(64);off=struct.unpack_from('<Q',eh,32)[0];n=struct.unpack_from('<H',eh,56)[0];segments=[]
            for i in range(n):
                fd.seek(off+56*i);ph=fd.read(56)
                if struct.unpack_from('<I',ph)[0]==1:segments.append((i,struct.unpack_from('<Q',ph,8)[0]))
            idx,start=max(segments,key=lambda x:x[1]);fd.seek(off+56*idx+32);fd.write(struct.pack('<QQ',length-start,length-start));fd.truncate(length)
            fd.seek(65536-5);fd.write(b'SteamClient017\0');fd.seek(length-32);fd.write(b'SteamUser018\0')
        result['report']={};outputs=[]
        for label,tree in [('baseline',a.baseline.resolve()),('candidate',ROOT)]:
            records=[]
            for _ in range(3):
                stats=root/'time';start=time.perf_counter_ns()
                r=run(['/usr/bin/time','-f','%M','-o',stats,tree/'host/ioql-native-host','--compat-inspect',report,'client'],capture_output=True,text=True,timeout=60)
                records.append({'wall_ms':(time.perf_counter_ns()-start)/1e6,'peak_rss_kb':int(stats.read_text().strip())});outputs.append(r.stdout)
            result['report'][label]=records
        assert len(set(outputs))==1,'Diagnostic output changed'
        result['report']['fixture_bytes']=length;result['report']['output_identical']=True
    a.output.write_text(json.dumps(result,indent=2)+'\n');print('Wrote',a.output)
if __name__=='__main__':main()
