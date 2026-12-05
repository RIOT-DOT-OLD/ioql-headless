#!/usr/bin/env python3
"""Offline tests for profile selection and runtime preflight; no real Valve files."""
import os, subprocess, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
host=root/'host/ioql-native-host'; runner=root/'host/run.sh'
profile, client, service=subprocess.check_output([host,'--list-builds'],text=True).splitlines()[0].split()
assert subprocess.check_output([host,'--match-build',client,service],text=True).strip()==profile
assert subprocess.run([host,'--match-build','0'*64,service]).returncode==3
assert subprocess.run([host,'--match-build',client,'0'*64]).returncode==3
print('Compiled profile selection and rejection of unknown hashes: PASS')
with tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp); steam=p/'Steam folder'; lib=steam/'steamrt64';lib.mkdir(parents=True)
    for name in ['steamclient.so','steamservice.so','libvideo.so']:(lib/name).touch()
    bin=p/'bin';bin.mkdir()
    # Deliberate mocks: exercise shell control flow, never inspect/load Valve binaries.
    sha=bin/'sha256sum';sha.write_text('#!/bin/sh\ncase "$2" in *steamclient.so) echo "${TEST_CLIENT}  $2";; *) echo "${TEST_SERVICE}  $2";; esac\n');sha.chmod(0o700)
    ldd=bin/'ldd';ldd.write_text('#!/bin/sh\nprintf "%s\\n" "$LD_LIBRARY_PATH" >> "$TEST_TRACE"\n[ "${TEST_MISSING:-0}" = 0 ] || echo "libexample.so => not found"\n');ldd.chmod(0o700)
    env=dict(os.environ,HOME=str(p),XDG_DATA_HOME=str(p/'data'),PATH=str(bin)+':'+os.environ['PATH'],IOQL_STEAM_ROOT=str(steam),IOQL_RUNTIME_DIR='',TEST_CLIENT=client,TEST_SERVICE=service,TEST_TRACE=str(p/'trace'))
    def run(**updates):return subprocess.run([runner,'--check'],env=dict(env,**updates),capture_output=True,text=True)
    r=run();assert r.returncode==0,(r.stdout,r.stderr)
    assert (p/'trace').read_text().splitlines()==[str(lib)]*3
    print('No private runtime required when dependencies resolve: PASS')
    (p/'trace').unlink();r=run(TEST_CLIENT='0'*64);assert r.returncode==3 and 'Unsupported Steam library build' in r.stderr and not (p/'trace').exists()
    print('Unknown build rejected before loader/dependency checks: PASS')
    r=run(TEST_MISSING='1');assert r.returncode!=0 and 'dependencies incomplete' in r.stderr
    print('Missing dependencies reported: PASS')

# Clean-install test: a mock Conty runs the actual import shell command. Only
# the copy source is redirected to a synthetic ELF file; no Steam/Conty files
# or cached sign-in are needed. The mocked ldd exposes transitive rounds.
with tempfile.TemporaryDirectory(prefix='ioql-runtime-') as tmp:
    p=Path(tmp); steam=p/'Steam root'; lib=steam/'steamrt64';lib.mkdir(parents=True)
    for name in ['steamclient.so','steamservice.so','libvideo.so']:(lib/name).touch()
    bin=p/'bin';bin.mkdir(); runtime=p/'data/ioql-headless/runtime'; legacy=p/'misc/ioql-host/runtime'
    sha=bin/'sha256sum';sha.write_text('#!/bin/sh\ncase "$2" in *steamclient.so) echo "${TEST_CLIENT}  $2";; *) echo "${TEST_SERVICE}  $2";; esac\n');sha.chmod(0o700)
    ldd=bin/'ldd';ldd.write_text('''#!/bin/sh
if [ "${TEST_UNKNOWN:-0}" = 1 ]; then echo 'libunknown.so => not found'; exit 0; fi
if [ "${TEST_ABI:-0}" = 1 ]; then echo 'libc.so.6: version GLIBC_99.0 not found'; exit 0; fi
if [ "${TEST_PRESENT:-0}" = 1 ]; then exit 0; fi
missing() { for name in "$@"; do [ -f "$TEST_RUNTIME/$name" ] || { printf '%s => not found\\n' "$name"; }; done; return 0; }
case "$1" in
    *steamclient.so)
        if [ ! -f "$TEST_RUNTIME/libpulse.so.0" ] || [ ! -f "$TEST_RUNTIME/libnm.so.0" ]; then
            missing libpulse.so.0 libnm.so.0
        elif [ ! -f "$TEST_RUNTIME/libsndfile.so.1" ]; then
            missing libpulsecommon-17.0.so libsndfile.so.1 libsystemd.so.0 libasyncns.so.0
        else
            missing libpulsecommon-17.0.so libsndfile.so.1 libsystemd.so.0 libasyncns.so.0 libFLAC.so.12 libopus.so.0 libmpg123.so.0 libmp3lame.so.0
        fi;;
    *libvideo.so) missing libva.so.2;;
esac
''');ldd.chmod(0o700)
    # A real, harmless x86-64 shared object for ELF format checks.
    fixture=p/'library.so'
    subprocess.run(['cc','-x','c','-shared','-fPIC','-o',str(fixture),'-'],input='int ioql_test(void){return 0;}\n',text=True,check=True)
    # This mock runs the importer command exactly, but routes its copies to
    # fixture bytes and records the requested source names.
    cp=bin/'cp';cp.write_text('''#!/bin/sh
set -eu
[ "$1" = -L ] && [ "$2" = -- ]
printf '%s\\n' "$3" >> "$TEST_COPIES"
if [ "${TEST_BAD:-0}" = 1 ]; then printf 'not ELF' > "$4"; else /bin/cp -- "$TEST_FIXTURE" "$4"; fi
''');cp.chmod(0o700)
    conty=p/'trusted Conty.sh';conty.write_text('''#!/bin/sh
set -eu
printf 'called\\n' >> "$TEST_CONTY_LOG"
[ -z "${LD_LIBRARY_PATH-}" ]
# Import must never consume the account-selection stream.
if IFS= read -r unwanted; then echo 'Unexpected stdin' >&2; exit 9; fi
exec "$@"
''');conty.chmod(0o700)
    trace=p/'conty.log'; copies=p/'copies.log'
    env=dict(os.environ,HOME=str(p),XDG_DATA_HOME=str(p/'data'),PATH=str(bin)+':'+os.environ['PATH'],IOQL_STEAM_ROOT=str(steam),IOQL_RUNTIME_DIR='',IOQL_CONTY_SCRIPT=str(conty),TEST_CLIENT=client,TEST_SERVICE=service,TEST_RUNTIME=str(runtime),TEST_CONTY_LOG=str(trace),TEST_COPIES=str(copies),TEST_FIXTURE=str(fixture))
    def run(mode,**updates):return subprocess.run([runner,mode],env=dict(env,**updates),input='account data must not reach import\n',capture_output=True,text=True,timeout=20)
    r=run('--check');assert r.returncode!=0 and not runtime.exists() and not trace.exists(),(r.stdout,r.stderr)
    print('Read-only --check does not start Conty or create a runtime: PASS')
    r=run('--prepare',TEST_PRESENT='1');assert r.returncode==0 and not runtime.exists() and not trace.exists(),(r.stdout,r.stderr)
    print('Normal native Steam installation skips Conty even when configured: PASS')
    r=run('--prepare',TEST_UNKNOWN='1');assert r.returncode!=0 and 'Unrecognized dependency' in r.stderr and not trace.exists(),(r.stdout,r.stderr)
    assert not list(runtime.glob('.import.*'))
    print('Unrecognized missing SONAME rejected without invoking Conty: PASS')
    r=run('--prepare',TEST_ABI='1');assert r.returncode!=0 and 'ABI mismatch' in r.stderr and not trace.exists(),(r.stdout,r.stderr)
    print('ABI version error is not treated as a missing library: PASS')
    r=run('--prepare',TEST_BAD='1');assert r.returncode!=0 and 'not a little-endian x86-64 ELF' in r.stderr,(r.stdout,r.stderr)
    assert not list(runtime.iterdir()),list(runtime.iterdir())
    print('Invalid imported file rejected before publishing any library: PASS')
    trace.unlink();copies.unlink()
    r=run('--prepare');assert r.returncode==0,(r.stdout,r.stderr)
    expected={'libpulse.so.0','libnm.so.0','libpulsecommon-17.0.so','libsndfile.so.1','libsystemd.so.0','libasyncns.so.0','libFLAC.so.12','libopus.so.0','libmpg123.so.0','libmp3lame.so.0','libva.so.2'}
    assert {f.name for f in runtime.iterdir()}==expected
    assert not legacy.exists() and trace.read_text().splitlines()==['called']*3
    assert set(copies.read_text().splitlines())=={('/usr/lib/pulseaudio/' if name=='libpulsecommon-17.0.so' else '/usr/lib/')+name for name in expected}
    assert all(f.read_bytes()==fixture.read_bytes() and f.stat().st_mode & 0o777==0o600 for f in runtime.iterdir())
    print('Clean Gentoo-style runtime: all 11 allowlisted libraries imported over three rounds: PASS')
    old=trace.read_bytes();r=run('--check');assert r.returncode==0 and trace.read_bytes()==old,(r.stdout,r.stderr)
    r=run('--prepare');assert r.returncode==0 and trace.read_bytes()==old,(r.stdout,r.stderr)
    print('Existing native runtime reused without Conty: PASS')
