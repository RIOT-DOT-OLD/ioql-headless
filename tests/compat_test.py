#!/usr/bin/env python3
"""Test the real shell resolver with synthetic ELF files, no Valve code loaded.
A test-only registry is compiled with fixture hashes. The shipping registry
and the actual authentication/service implementation are never altered.
"""
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / 'host/ioql-native-host'

def sha(data):
    return hashlib.sha256(data).hexdigest()

with tempfile.TemporaryDirectory(prefix='ioql-compat-') as tmp:
    p=Path(tmp); steam=p/'Steam root with \\ backslash'; lib=steam/'steamrt64'; lib.mkdir(parents=True)
    tools=p/'tools'; tools.mkdir(); runner_dir=p/'runner'; runner_dir.mkdir()
    shutil.copy2(ROOT/'host/run.sh',runner_dir/'run.sh')
    client=lib/'steamclient.so'; service=lib/'steamservice.so'; video=lib/'libvideo.so'
    for f,body in [(client,'int CreateInterface(void){return 1;}\nconst char names[]="SteamClient017";'),(service,'int SteamService_StartThread(void){return 2;}'),(video,'int example(void){return 3;}')]:
        subprocess.run(['cc','-x','c','-shared','-fPIC','-o',str(f),'-'],input=body,text=True,check=True)
        prefix,size,boundary=map(int,subprocess.check_output([REAL,'--compat-prefix',f],text=True).split())
        # Make an explicit nonmapped suffix; real ELF section tables are also
        # protected whenever they fall inside the conservatively covered pages.
        with f.open('ab') as out:
            if size<boundary:out.write(b'\0'*(boundary-size))
            out.write(b'original nonmapped fixture metadata\n')
    original_client=client.read_bytes(); original_service=service.read_bytes()
    profile,known_client,known_service=subprocess.check_output([REAL,'--list-builds'],text=True).splitlines()[0].split()
    registry=(ROOT/'host/src/build_profiles.hpp').read_text().replace(known_client,sha(original_client)).replace(known_service,sha(original_service))
    (p/'fixture_profiles.hpp').write_text(registry)
    (p/'fixture.cpp').write_text('''#include "fixture_profiles.hpp"
#include "compat_elf.hpp"
#include "inventory.hpp"
int main(int argc,char** argv){
    try{
        if(argc==2&&std::string(argv[1])=="--list-builds"){
            for(const auto& p:ioql::profiles)std::cout<<p.id<<" "<<p.client_sha256<<" "<<p.service_sha256<<"\\n";
            return 0;
        }
        if(argc==4&&std::string(argv[1])=="--match-build"){
            auto p=ioql::find_hashes(argv[2],argv[3]);if(!p)return 3;std::cout<<p->id<<"\\n";return 0;
        }
        if(argc==3&&std::string(argv[1])=="--compat-prefix")return ioql::compat::prefix_command(argv[2]);
        if(argc==4&&std::string(argv[1])=="--compat-inspect")return ioql::compat::report_command(argv[2],std::string(argv[3])=="client");
        if(argc==6&&std::string(argv[1])=="--inventory")return ioql::inventory::report(argv[2],argv[3],ioql::find_profile(argv[4])!=nullptr,nullptr,std::string(argv[5])=="--compat-report");
        return 99; // Never authorize a live session in this test executable.
    }catch(const std::exception& e){std::cerr<<e.what()<<"\\n";return 3;}
}''')
    subprocess.run([*shlex.split(os.environ.get('CXX','c++')),'-std=c++17','-Wall','-Wextra','-Wpedantic',*shlex.split(os.environ.get('IOQL_TEST_CXXFLAGS','')),'-I'+str(ROOT/'host/src'),str(p/'fixture.cpp'),'-o',str(runner_dir/'ioql-native-host')],check=True)
    trace=p/'ldd.trace'; ldd=tools/'ldd'
    ldd.write_text('''#!/bin/sh
printf 'checked\\n' >> "$TEST_TRACE"
if [ "${TEST_RACE:-0}" = 1 ]; then printf 'changed during preflight' >> "$TEST_STEAM/steamclient.so"; fi
''');ldd.chmod(0o755)
    env={k:v for k,v in os.environ.items() if not k.startswith('IOQL_') and k not in ('LD_LIBRARY_PATH','LD_PRELOAD','LD_AUDIT')}
    env.update(HOME=str(p),XDG_DATA_HOME=str(p/'data'),IOQL_STEAM_ROOT=str(steam),TEST_TRACE=str(trace),TEST_STEAM=str(lib),PATH=str(tools)+':'+os.environ['PATH'])
    proof=p/'data/ioql-headless/compatibility-v1'/profile
    def run(mode='--check',**extra):
        if trace.exists():trace.unlink()
        return subprocess.run([runner_dir/'run.sh',mode],env=dict(env,**extra),capture_output=True,text=True,timeout=15)
    def ok(r):assert r.returncode==0,(r.stdout,r.stderr)
    def rejected(r):
        assert r.returncode==3 and 'Unsupported Steam library build' in r.stderr and not trace.exists(),(r.stdout,r.stderr)
    def reset():client.write_bytes(original_client);service.write_bytes(original_service)
    r=run();ok(r);assert not proof.exists() and 'Run ioql --prepare' in r.stdout
    print('Exact profile still works; --check never seeds compatibility data: PASS')
    r=run('--prepare');ok(r);assert 'Compatibility proof saved' in r.stdout
    for name,data in [('client',original_client),('service',original_service)]:
        d=proof/name; n=int((d/'prefix').read_text());assert (d/'tail').read_bytes()==data[n:] and n>0
        assert d.stat().st_mode&0o777==0o700 and (d/'tail').stat().st_mode&0o777==0o600
    print('Exact validated files seed bounded private nonmapped tails: PASS')
    client.write_bytes(original_client+b'new trailer');r=run();ok(r);assert 'Compatibility: equivalent ELF image.' in r.stdout
    print('Client metadata-only change accepted with service exact: PASS')
    service.write_bytes(original_service+b'other trailer');r=run();ok(r);assert 'Compatibility: equivalent ELF image.' in r.stdout
    print('Both metadata-only changes accepted against original hash pair: PASS')
    reset();modified=bytearray(original_client)
    # Flip one file-backed byte in an executable PT_LOAD; preserve every name,
    # file size and header so a permissive symbol/pattern check would miss it.
    phoff=struct.unpack_from('<Q',modified,32)[0];phnum=struct.unpack_from('<H',modified,56)[0]
    for i in range(phnum):
        typ,flags,off,va,pa,filesz,memsz,align=struct.unpack_from('<IIQQQQQQ',modified,phoff+56*i)
        if typ==1 and flags&1 and filesz:modified[off+filesz//2]^=1;break
    else:raise AssertionError('no executable segment')
    client.write_bytes(modified);rejected(run())
    print('Executable-byte changes rejected before ldd, even with matching symbols: PASS')
    reset();modified=bytearray(original_service);modified[40]^=1;service.write_bytes(modified);rejected(run())
    print('ELF header/layout changes rejected before ldd: PASS')
    reset();client.write_bytes(original_client+b'new trailer');tail=proof/'client/tail';old_tail=tail.read_bytes();tail.write_bytes(old_tail+b'bad');rejected(run());tail.write_bytes(old_tail)
    print('Tampered proof cannot authorize a changed hash: PASS')
    reset();client.write_bytes(original_client+b'new trailer');prefix=proof/'client/prefix';old_prefix=prefix.read_text();n=int(old_prefix)
    # Try to pass a shortened candidate within the last protected page by
    # shifting the original byte into an attacker-edited proof tail.
    short=original_client[:n-1];client.write_bytes(short);prefix.write_text(str(n-1)+'\n');tail.write_bytes(original_client[n-1:]);rejected(run());prefix.write_text(old_prefix);tail.write_bytes(old_tail)
    print('Shortened mapped-page candidate cannot be accepted by shifting proof boundary: PASS')
    reset();client.write_bytes(b'not ELF');rejected(run());r=run('--compat-report');assert r.returncode!=0 and not trace.exists()
    print('Malformed or non-ELF update rejected without loading it: PASS')
    reset();client.write_bytes(original_client+b'new trailer');shutil.rmtree(proof);rejected(run());assert not proof.exists()
    print('Unknown hash without previously captured proof rejected: PASS')
    reset();client.write_bytes(original_client+b'not registered');r=run('--compat-report');ok(r);assert 'Profile: unsupported' in r.stdout and 'Export CreateInterface: present' in r.stdout and 'Static library candidates' in r.stdout and 'libvideo.so current SHA-256 (unpinned)' in r.stdout and not trace.exists() and not proof.exists()
    print('Static compatibility report on unsupported build: no ldd, no login, no writes: PASS')
    reset();r=run(TEST_RACE='1');assert r.returncode==3 and 'changed during preflight' in r.stderr
    print('Files changed during preflight force a restart: PASS')
    reset();ok(run('--prepare'));tail=proof/'client/tail';tail.write_bytes(b'broken');ok(run())
    print('Corrupt optional proof does not break exact-hash support: PASS')

    # A failed or incomplete grouped checksum must never authorize ldd.
    checksum=tools/'sha256sum'
    checksum.write_text('#!/bin/sh\nexit 8\n');checksum.chmod(0o755)
    reset();r=run();assert r.returncode==3 and 'Cannot hash Steam libraries' in r.stderr and not trace.exists()
    checksum.write_text('#!/bin/sh\nprintf "%064d  steamclient.so\\n" 0\n')
    r=run();assert r.returncode==3 and 'malformed Steam library digest' in r.stderr and not trace.exists()
    print('Failed or incomplete checksum output rejected before dependency inspection: PASS')
