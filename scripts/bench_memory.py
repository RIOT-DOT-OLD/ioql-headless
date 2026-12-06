#!/usr/bin/env python3
"""Synthetic memory and allocator comparisons. Never runs a Steam session."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--repeats',type=int,default=3);a=p.parse_args()
    if a.repeats<1:p.error('positive repeat count required')
    env={k:v for k,v in os.environ.items() if not k.startswith(('MALLOC_', 'IOQL_')) and k not in ('GLIBC_TUNABLES','LD_LIBRARY_PATH','LD_PRELOAD','LD_AUDIT')}
    def execute(cmd,**kwargs):return subprocess.run(list(map(str,cmd)),env=kwargs.pop('env',env),check=True,**kwargs)
    def read(cmd,overrides=None):
        return [json.loads(line) for line in execute(cmd,env=dict(env,**(overrides or {})),capture_output=True,text=True,timeout=90).stdout.splitlines()]
    result={'method':'synthetic only; no Valve data, no gameplay; batch latency is not input latency','memory':{},'allocator':{}}
    with tempfile.TemporaryDirectory(prefix='ioql-memory-bench-') as tmp:
        work=Path(tmp);b=work/'baseline';c=work/'candidate';alloc=work/'allocator'
        # Candidate uses no reclaim. Retain the exact 0.1.2 experimental
        # implementation as an isolated development fixture for comparison.
        execute(['g++','-std=c++17','-O2','-Wall','-Wextra','-Wpedantic',ROOT/'scripts/bench_memory.cpp','-o',c])
        baseline_version=(a.baseline/'VERSION').read_text().strip()
        if baseline_version != '0.1.2':p.error('baseline must be 0.1.2')
        execute(['g++','-std=c++17','-O2','-Wall','-Wextra','-Wpedantic','-DIOQL_BENCH_BASELINE','-I',a.baseline.resolve()/'host/src',ROOT/'scripts/bench_memory.cpp','-o',b])
        execute(['g++','-std=c++17','-O2','-Wall','-Wextra','-Wpedantic',ROOT/'scripts/bench_allocator.cpp','-pthread','-o',alloc])
        for label,exe,mode in [('0.1.3-none',c,'none'),('0.1.2-heap-only',b,'heap'),('0.1.2-startup-file',b,'startup-file')]:
            result['memory'][label]=[]
            for i in range(a.repeats):
                path=work/f'{label}-{i}';result['memory'][label].append(read([exe,mode,path]));
                # No retained 64 MiB fixture files across runs.
                import shutil;shutil.rmtree(path)
            print('memory:',label,flush=True)
        variants=[('glibc-default',{}),('two-arenas',{'MALLOC_ARENA_MAX':'2','MALLOC_TRIM_THRESHOLD_':'131072'}),('two-arenas-adaptive-threshold',{'MALLOC_ARENA_MAX':'2'}),('one-arena',{'MALLOC_ARENA_MAX':'1','MALLOC_TRIM_THRESHOLD_':'131072'}),('auto-arenas',{'MALLOC_ARENA_MAX':'0','MALLOC_TRIM_THRESHOLD_':'131072'}),('trim-64k',{'MALLOC_ARENA_MAX':'2','MALLOC_TRIM_THRESHOLD_':'65536'}),('trim-1m',{'MALLOC_ARENA_MAX':'2','MALLOC_TRIM_THRESHOLD_':'1048576'}),('tcache-off',{'MALLOC_ARENA_MAX':'2','MALLOC_TRIM_THRESHOLD_':'131072','GLIBC_TUNABLES':'glibc.malloc.tcache_count=0'}),('tcache-four',{'MALLOC_ARENA_MAX':'2','MALLOC_TRIM_THRESHOLD_':'131072','GLIBC_TUNABLES':'glibc.malloc.tcache_count=4'}),('tunable-arena-one',{'GLIBC_TUNABLES':'glibc.malloc.arena_max=1','MALLOC_TRIM_THRESHOLD_':'131072'})]
        for label,overrides in variants:
            result['allocator'][label]={'env':overrides,'runs':[read([alloc],overrides) for _ in range(a.repeats)]};print('allocator:',label,flush=True)
    a.output.write_text(json.dumps(result,indent=2)+'\n');print('Wrote',a.output,flush=True)
if __name__=='__main__':main()
