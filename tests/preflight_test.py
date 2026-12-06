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
    sha=bin/'sha256sum';sha.write_text('#!/bin/sh\nshift\nfor file in "$@"; do case "$file" in *steamclient.so) echo "${TEST_CLIENT}  $file";; *) echo "${TEST_SERVICE}  $file";; esac; done\n');sha.chmod(0o700)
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
    bin=p/'bin';bin.mkdir(); runtime=p/'data/ioql-headless/runtime'
    sha=bin/'sha256sum';sha.write_text('#!/bin/sh\nshift\nfor file in "$@"; do case "$file" in *steamclient.so) echo "${TEST_CLIENT}  $file";; *) echo "${TEST_SERVICE}  $file";; esac; done\n');sha.chmod(0o700)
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
    def run(mode,**updates):return subprocess.run([runner,mode]+(['9'] if mode=='--managed' else []),env=dict(env,**updates),input='account data must not reach import\n',capture_output=True,text=True,timeout=20)
    r=run('--check');assert r.returncode!=0 and not runtime.exists() and not trace.exists(),(r.stdout,r.stderr)
    print('Read-only --check does not start Conty or create a runtime: PASS')
    for mode in ('--managed','--once','--hold'):
        r=run(mode)
        assert r.returncode!=0 and 'ioql --prepare' in r.stderr and not trace.exists() and not runtime.exists(),(mode,r.stdout,r.stderr)
    print('Missing libraries never invoke Conty during launch: PASS')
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
    assert trace.read_text().splitlines()==['called']*3
    assert set(copies.read_text().splitlines())=={('/usr/lib/pulseaudio/' if name=='libpulsecommon-17.0.so' else '/usr/lib/')+name for name in expected}
    assert all(f.read_bytes()==fixture.read_bytes() and f.stat().st_mode & 0o777==0o600 for f in runtime.iterdir())
    print('Clean Gentoo-style runtime: all 11 allowlisted libraries imported over three rounds: PASS')
    old=trace.read_bytes();r=run('--check');assert r.returncode==0 and trace.read_bytes()==old,(r.stdout,r.stderr)
    r=run('--prepare');assert r.returncode==0 and trace.read_bytes()==old,(r.stdout,r.stderr)
    print('Existing native runtime reused without Conty: PASS')

    # Mock only the final exec target; real profile/preflight commands still
    # run through the production host's static CLI. No Valve session is started.
    import shutil
    mock=p/'mock runner';mock.mkdir();shutil.copy2(runner,mock/'run.sh')
    target=mock/'ioql-native-host';target.write_text('''#!/bin/sh
case "$1" in --managed|--hold|--once)
    printf 'HOST %s %s %s\\n' "$1" "$MALLOC_ARENA_MAX" "$MALLOC_TRIM_THRESHOLD_"
    printf 'TUNABLES %s\\n' "${GLIBC_TUNABLES-}";;
    *) exec "$TEST_REAL_HOST" "$@";;
esac
''');target.chmod(0o700)
    mock_env=dict(env,TEST_PRESENT='1',TEST_REAL_HOST=str(host))
    for key in ('MALLOC_ARENA_MAX','MALLOC_TRIM_THRESHOLD_','GLIBC_TUNABLES','IOQL_HOST_MALLOC_ARENA_MAX','IOQL_HOST_MALLOC_TRIM_THRESHOLD_','IOQL_HOST_GLIBC_TUNABLES'):mock_env.pop(key,None)
    for mode in ('--managed','--hold','--once'):
        args=[mock/'run.sh',mode]+(['9'] if mode=='--managed' else [])
        for overrides,expected_values in [({},'2 131072'),({'MALLOC_ARENA_MAX':'7','MALLOC_TRIM_THRESHOLD_':'262144'},'7 262144')]:
            result=subprocess.run(args,env=dict(mock_env,**overrides),capture_output=True,text=True,timeout=10)
            assert result.returncode==0 and f'HOST {mode} {expected_values}' in result.stdout,(result.stdout,result.stderr)
    result=subprocess.run([mock/'run.sh','--managed','9'],env=dict(mock_env,MALLOC_ARENA_MAX='7',MALLOC_TRIM_THRESHOLD_='262144',IOQL_HOST_MALLOC_ARENA_MAX='1',IOQL_HOST_MALLOC_TRIM_THRESHOLD_='65536',IOQL_HOST_GLIBC_TUNABLES='glibc.malloc.tcache_count=4'),capture_output=True,text=True,timeout=10)
    assert result.returncode==0 and 'HOST --managed 7 262144' in result.stdout and 'TUNABLES \n' in result.stdout,(result.stdout,result.stderr)
    assert trace.read_bytes()==old
    print('Allocator defaults and explicit overrides reach each host mode without Conty: PASS')
    print('Obsolete IOQL-specific allocator/tunable overrides have no effect: PASS')

    # Exercise the actual launcher -> run.sh -> harmless fake host -> game
    # process chain. Neither test executable loads a Valve library.
    import json
    import textwrap
    game=p/'game';game.mkdir()
    config=p/'launch-config/ioql-headless';config.mkdir(parents=True)
    (config/'config').write_text(f'game "{game}"\nsteam_root "{steam}"\naccount "fixture-user"\n')
    (game/'ioquakelive-vulkan.x86_64').write_text(textwrap.dedent('''
    #!/usr/bin/env python3
    import json,os
    from pathlib import Path
    keys=('MALLOC_ARENA_MAX','MALLOC_TRIM_THRESHOLD_','GLIBC_TUNABLES')
    Path(os.environ['TEST_GAME_ENV']).write_text(json.dumps({k:os.environ.get(k) for k in keys}))
    ''').lstrip())
    (game/'ioquakelive-vulkan.x86_64').chmod(0o700)
    target.write_text(textwrap.dedent('''
    #!/usr/bin/env python3
    import json,os,signal,sys
    from pathlib import Path
    if sys.argv[1]!='--managed':os.execv(os.environ['TEST_REAL_HOST'],[os.environ['TEST_REAL_HOST'],*sys.argv[1:]])
    signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))
    assert sys.stdin.readline()=='\\n' and sys.stdin.readline()=='fixture-user\\n'
    keys=('MALLOC_ARENA_MAX','MALLOC_TRIM_THRESHOLD_','GLIBC_TUNABLES')
    Path(os.environ['TEST_HOST_ENV']).write_text(json.dumps({k:os.environ.get(k) for k in keys}))
    fd=int(sys.argv[2]);os.write(fd,b'R');os.close(fd)
    while True:signal.pause()
    ''').lstrip())
    host_env=p/'host-env.json';game_env=p/'game-env.json'
    launch_env=dict(mock_env,XDG_CONFIG_HOME=str(config.parent),XDG_CACHE_HOME=str(p/'launch-cache'),IOQL_HOST_RUNNER=str(mock/'run.sh'),TEST_HOST_ENV=str(host_env),TEST_GAME_ENV=str(game_env),IOQL_HOST_MALLOC_ARENA_MAX='1',IOQL_HOST_GLIBC_TUNABLES='glibc.malloc.tcache_count=0')
    result=subprocess.run([root/'ioql-headless'],env=launch_env,stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=15)
    assert result.returncode==0,(result.stdout,result.stderr)
    assert json.loads(host_env.read_text())=={'MALLOC_ARENA_MAX':'2','MALLOC_TRIM_THRESHOLD_':'131072','GLIBC_TUNABLES':None}
    assert all(value is None for value in json.loads(game_env.read_text()).values())
    print('Plain launch applies automatic allocator defaults only to host, not game: PASS')

    # ldd output with spaces, unpinned runtime file, and static report labels.
    ldd.write_text('''#!/bin/sh
printf 'libnm.so.0 => %s/libnm.so.0 (0x00000001)\\n' "$TEST_RUNTIME"
printf 'steamservice.so => %s/steamservice.so (0x00000002)\\n' "$IOQL_STEAM_ROOT/steamrt64"
''')
    r=run('--check');assert r.returncode==0,(r.stdout,r.stderr)
    assert f'unpinned: {runtime}/libnm.so.0' in r.stdout and f'pinned target: {lib}/steamservice.so' in r.stdout
    assert 'libvideo.so current SHA-256 (unpinned): e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855' in r.stdout
    assert 'No readable active host mapping snapshot.' in r.stdout
    print('Dependency trace preserves spaces and distinguishes pinned targets from unpinned objects: PASS')

    ldd.write_text('''#!/bin/sh
printf '%s\\n' 'libunknown.so => not found' 'libc.so.6: version GLIBC_99.0 not found'
''')
    r=run('--prepare');assert r.returncode!=0 and 'ABI mismatch' in r.stderr and trace.read_bytes()==old,(r.stdout,r.stderr)
    print('Mixed missing-dependency/ABI-error output fails closed without import: PASS')
