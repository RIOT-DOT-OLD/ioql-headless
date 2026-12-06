#!/usr/bin/env python3
"""Clean staged install with mock Steam metadata; never load Valve libraries."""
import os
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
version=(root/'VERSION').read_text().strip()
assert subprocess.check_output([root/'ioql-headless','--version'],text=True).strip()=='IOQL '+version
assert subprocess.check_output([root/'ioql-headless','--help'],text=True).splitlines()[0]=='IOQL '+version
profile, client, service = subprocess.check_output([root/'host/ioql-native-host', '--list-builds'], text=True).splitlines()[0].split()
with tempfile.TemporaryDirectory(prefix='ioql-install-') as tmp:
    p = Path(tmp)
    dest = p/'install root'
    make_env = {k:v for k,v in os.environ.items() if k not in ('MAKEFLAGS','MFLAGS','MAKEOVERRIDES')}
    def make(target):
        subprocess.run(['make',target,'DESTDIR='+str(dest),'PREFIX=/usr/local'],cwd=root,env=make_env,check=True,stdout=subprocess.DEVNULL)
    prefix = dest/'usr/local'
    (prefix/'bin').mkdir(parents=True)
    (prefix/'bin/ioql-headless').touch()
    (prefix/'bin/ioql-session').touch()
    (prefix/'bin/ioql').symlink_to('ioql-headless')
    make('install')
    expected = {'bin/ioql','libexec/ioql-native-host/ioql-native-host','libexec/ioql-native-host/run.sh'}
    assert {str(f.relative_to(prefix)) for f in prefix.rglob('*') if f.is_file()} == expected
    home=p/'home'; game=home/'Games/ioquakelive'; game.mkdir(parents=True)
    exe=game/'ioquakelive-vulkan.x86_64';exe.write_text('#!/bin/sh\nexit 0\n');exe.chmod(0o700)
    steam=home/'.steam/root/steamrt64';steam.mkdir(parents=True)
    for name in ['steamclient.so','steamservice.so','libvideo.so']:(steam/name).touch()
    tools=p/'tools';tools.mkdir()
    sha=tools/'sha256sum';sha.write_text('#!/bin/sh\nshift\nfor file in "$@"; do case "$file" in *steamclient.so) echo "${TEST_CLIENT}  $file";; *) echo "${TEST_SERVICE}  $file";; esac; done\n');sha.chmod(0o700)
    ldd=tools/'ldd';ldd.write_text('#!/bin/sh\nexit 0\n');ldd.chmod(0o700)
    env={k:v for k,v in os.environ.items() if not k.startswith('IOQL_')}
    env.update(HOME=str(home),XDG_CONFIG_HOME=str(home/'config'),XDG_DATA_HOME=str(home/'data'),XDG_CACHE_HOME=str(home/'cache'),PATH=str(tools)+':'+os.environ['PATH'],TEST_CLIENT=client,TEST_SERVICE=service)
    for flag in ['--check','--prepare']:
        r=subprocess.run([prefix/'bin/ioql',flag],env=env,capture_output=True,text=True,timeout=10)
        assert r.returncode==0 and 'Native runtime: dependency preflight passed' in r.stdout,(r.stdout,r.stderr)
    assert not (home/'misc/ioql-host').exists() and not (home/'data/ioql-headless/runtime').exists()
    make('uninstall')
    assert not any(f.is_file() for f in prefix.rglob('*'))
    print('Clean staged installation, installed host discovery, native check and uninstall: PASS')
