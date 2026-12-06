#!/usr/bin/env python3
"""Deterministic subprocess mutation fuzzing of both static ELF inspection modes."""
import argparse
import collections
import concurrent.futures
import os
from pathlib import Path
import random
import struct
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
HOST=ROOT/'host/ioql-native-host'
SEED=0x10_011


def mutation(data, index):
    r=random.Random(SEED+index)
    b=bytearray(data)
    kind=index%9
    if kind==0:
        # Include valid objects, partially stripped section tables and trailing data.
        b.extend(r.randbytes(r.randrange(0,128)))
    elif kind==1:
        del b[r.randrange(len(b)+1):]
    elif kind==2:
        for _ in range(r.randrange(1,17)):
            b[r.randrange(len(b))]^=1<<r.randrange(8)
    elif kind==3:
        # ELF header counts, offsets, sizes and type/machine fields.
        off,n=r.choice([(16,2),(18,2),(32,8),(40,8),(52,2),(54,2),(56,2),(58,2),(60,2),(62,2)])
        b[off:off+n]=r.choice([0,1,0xffffffffffffffff,r.getrandbits(64)]).to_bytes(8,'little')[:n]
    elif kind==4:
        phoff=struct.unpack_from('<Q',b,32)[0];phnum=struct.unpack_from('<H',b,56)[0]
        off=phoff+r.randrange(phnum)*56+r.choice([8,16,24,32,40,48])
        struct.pack_into('<Q',b,off,r.choice([0,1,len(b),0xffffffffffffffff,r.getrandbits(64)]))
    elif kind==5:
        at=r.randrange(len(b));b[at:at+r.randrange(1,128)]=r.randbytes(r.randrange(0,96))
    elif kind==6:
        b[:r.randrange(0,64)]=r.randbytes(r.randrange(0,64))
    elif kind==7:
        shoff=struct.unpack_from('<Q',b,40)[0];shnum=struct.unpack_from('<H',b,60)[0]
        if shoff and shnum and shoff+shnum*64<=len(b):
            off=shoff+r.randrange(shnum)*64+r.choice([8,16,24,32,48,56]);struct.pack_into('<Q',b,off,r.getrandbits(64))
    else:
        at=r.randrange(len(b));del b[at:at+r.randrange(1,512)]
    return bytes(b)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--iterations',type=int,default=10000);parser.add_argument('--jobs',type=int,default=4)
    args=parser.parse_args()
    if args.iterations<10000 or args.jobs<1:parser.error('at least 10000 iterations and one worker required')
    env=dict(os.environ,ASAN_OPTIONS='detect_leaks=0:abort_on_error=1:halt_on_error=1',UBSAN_OPTIONS='halt_on_error=1:print_stacktrace=1')
    for name in ('LD_PRELOAD','LD_AUDIT','LD_LIBRARY_PATH'):env.pop(name,None)
    with tempfile.TemporaryDirectory(prefix='ioql-elf-fuzz-') as tmp:
        base=Path(tmp);fixture=base/'seed.so'
        subprocess.run(['cc','-x','c','-shared','-fPIC','-o',str(fixture),'-'],input='int CreateInterface(void){return 42;} const char n[]="SteamClient017";\n',text=True,check=True)
        data=fixture.read_bytes()
        def worker(w):
            counts=collections.Counter();failures=[];path=base/f'input-{w}.so'
            for i in range(w,args.iterations,args.jobs):
                blob=mutation(data,i);path.write_bytes(blob)
                flags=['--compat-prefix',path] if i%2==0 else ['--compat-inspect',path,'client' if i%4==1 else 'service']
                try:
                    proc=subprocess.run([HOST,*flags],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=10)
                    counts[proc.returncode]+=1
                    if proc.returncode not in (0,3) or b'AddressSanitizer' in proc.stderr or b'runtime error:' in proc.stderr:
                        failures.append((i,proc.returncode,proc.stderr.decode(errors='replace')))
                except subprocess.TimeoutExpired:
                    failures.append((i,'timeout',''));counts['timeout']+=1
            return counts,failures
        totals=collections.Counter();failures=[]
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for counts,bad in pool.map(worker,range(args.jobs)):
                totals.update(counts);failures.extend(bad)
        print(f'Seed: {SEED}; iterations: {args.iterations}; exit counts: {dict(totals)}',flush=True)
        for index,code,error in sorted(failures):
            print(f'FAIL iteration {index}, exit {code}: {error}',flush=True)
        if failures:
            path=ROOT/'fuzz-failure.elf';path.write_bytes(mutation(data,failures[0][0]));print(f'First failure input saved to {path}')
            return 1
        print('ELF mutation fuzz: PASS (only exits 0/3; no sanitizer diagnostics)')
        return 0


if __name__=='__main__':
    raise SystemExit(main())
