#!/usr/bin/env python3
"""Static ELF interface scanning, including names spanning 64 KiB boundaries."""
from pathlib import Path
import struct
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
HOST=ROOT/'host/ioql-native-host'
with tempfile.TemporaryDirectory(prefix='ioql-report-stream-') as tmp:
    f=Path(tmp)/'fixture.so'
    subprocess.run(['cc','-x','c','-shared','-fPIC','-o',f,'-'],input='int CreateInterface(void){return 42;}\n',text=True,check=True)
    # Extend the final PT_LOAD only in a static diagnostic fixture, not a
    # loadable program or a trusted Steam object. No dlopen is performed.
    with f.open('r+b') as fd:
        header=fd.read(64);off=struct.unpack_from('<Q',header,32)[0];count=struct.unpack_from('<H',header,56)[0]
        load=[]
        for i in range(count):
            fd.seek(off+56*i);ph=fd.read(56)
            if struct.unpack_from('<I',ph)[0]==1:load.append((i,struct.unpack_from('<Q',ph,8)[0]))
        idx,start=max(load,key=lambda x:x[1]);end=4*65536
        fd.seek(off+56*idx+32);fd.write(struct.pack('<QQ',end-start,end-start))
        fd.truncate(end)
        fd.seek(65536-5);fd.write(b'SteamClient017\0')
        fd.seek(2*65536-12);fd.write(b'CLIENTENGINE_INTERFACE_VERSION005\0')
        fd.seek(3*65536);fd.write(b'SteamUser018X') # must not match without NUL
        fd.seek(end-len(b'SteamFriends015'));fd.write(b'SteamFriends015') # NUL outside prefix
    r=subprocess.run([HOST,'--compat-inspect',f,'client'],capture_output=True,text=True,timeout=10,check=True)
    for name in ('SteamClient017','CLIENTENGINE_INTERFACE_VERSION005'):
        assert f'Interface name {name}: present' in r.stdout,r.stdout
    for name in ('SteamUser018','SteamFriends015','SteamClient023'):
        assert f'Interface name {name}: not found' in r.stdout,r.stdout
    print('Bounded streaming ELF report preserves NUL and chunk-boundary search semantics: PASS')
