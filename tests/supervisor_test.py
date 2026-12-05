#!/usr/bin/env python3
"""Offline process and terminal integration tests. Never load Valve libraries."""
import os
import pty
import select
import signal
import struct
import subprocess
import tempfile
import termios
import fcntl
import json
import time
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / 'ioql-headless'
CPUS = sorted(os.sched_getaffinity(0))
BACK_CPU = CPUS[0]
GAME_CPU = CPUS[-1]

HOST = '''#!/usr/bin/env python3
import json, os, signal, sys, time
from pathlib import Path
p=Path(os.environ['TEST_TRACE'])
def log(event, **kw):
    with p.open('a') as f: f.write(json.dumps(dict(event=event, **kw))+'\\n')
def stop(*args):
    log('host-stop'); sys.exit(0)
signal.signal(signal.SIGTERM, stop)
if sys.argv[1]=='--prepare': sys.exit(0)
assert sys.argv[1]=='--managed'
fd=int(sys.argv[2]); account_id=sys.stdin.readline().rstrip('\\n'); name=sys.stdin.readline().rstrip('\\n')
log('host-start', name=name, account_id=account_id, cpu=sorted(os.sched_getaffinity(0)), nice=os.getpriority(os.PRIO_PROCESS,0), steam_root=os.environ['IOQL_STEAM_ROOT'], runtime=os.environ['IOQL_RUNTIME_DIR'], conty=os.environ['IOQL_CONTY_SCRIPT'])
if os.environ.get('TEST_FAIL')=='1': sys.exit(7)
log('ready'); os.write(fd,b'R'); os.close(fd)
while True: signal.pause()
'''
GAME = '''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
with Path(os.environ['TEST_TRACE']).open('a') as f:
    f.write(json.dumps(dict(event='game',cpu=sorted(os.sched_getaffinity(0)),nice=os.getpriority(os.PRIO_PROCESS,0),args=sys.argv[1:]))+'\\n')
'''

def executable(path, source):
    path.write_text(source); path.chmod(0o700)

def read_until(fd, needle, timeout=8):
    data=b''; end=time.monotonic()+timeout
    while needle not in data:
        remaining=end-time.monotonic()
        if remaining <= 0: raise AssertionError('timeout waiting for '+repr(needle)+'; tail='+repr(data[-1600:]))
        r,_,_=select.select([fd],[],[],min(remaining,.2))
        if r:
            try: chunk=os.read(fd,65536)
            except OSError: chunk=b''
            if not chunk: raise AssertionError('terminal closed: '+repr(data[-1000:]))
            data+=chunk
    return data

def send(fd, data): os.write(fd,data)

def fixture(base, failure=False, account=True):
    base.mkdir(); game=base/'game'; game.mkdir(); cfg=base/'config/ioql-headless'; cfg.mkdir(parents=True)
    cache=base/'cache/ioql-headless'; cache.mkdir(parents=True)
    executable(game/'ioquakelive-vulkan.x86_64',GAME)
    runner=base/'mock-host'; executable(runner,HOST)
    trace=base/'events.jsonl'; config=cfg/'config'
    config.write_text(f'game "{game}"\ngame_cpu "{GAME_CPU}"\ngame_nice "2"\nbackend_cpu "{BACK_CPU}"\nbackend_nice "3"\naccount "'+('mock-user' if account else '')+'"\n')
    env=dict(os.environ,HOME=str(base),XDG_CONFIG_HOME=str(base/'config'),XDG_CACHE_HOME=str(base/'cache'),XDG_DATA_HOME=str(base/'data'),IOQL_HOST_RUNNER=str(runner),TEST_TRACE=str(trace),TEST_FAIL='1' if failure else '0')
    return config,cache,trace,env

def saved_path(path, env):
    return "~/" + str(path.relative_to(Path(env["HOME"])))

def events(trace): return [json.loads(l) for l in trace.read_text().splitlines()] if trace.exists() else []
def assert_launch(trace,edit=False):
    e=events(trace);assert [x['event'] for x in e]==['host-start','ready','game','host-stop'],e
    assert e[0]['name']=='mock-user' and e[0]['account_id']==''
    assert e[0]['cpu']==(CPUS if edit else [BACK_CPU]),e
    assert e[0]['nice']==(5 if edit else 3),e
    assert e[2]['cpu']==(CPUS if edit else [GAME_CPU]),e
    assert e[2]['nice']==(4 if edit else 2),e
    assert e[2]['args']==['+set','com_steamPrompt','0'],e

def headless(env, expected=0):
    p=subprocess.run([str(BIN)],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,start_new_session=True,timeout=20)
    assert p.returncode==expected,(p.returncode,p.stderr,p.stdout)
    assert b'\x1b[' not in p.stdout+p.stderr

def tui_start(env,args):
    master,slave=pty.openpty();fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack('HHHH',28,100,0,0))
    p=subprocess.Popen([str(BIN)]+args,stdin=slave,stdout=slave,stderr=slave,env=env,start_new_session=True);os.close(slave)
    screen=read_until(master,b'Up/Down select   Enter edit');assert b'\x1b[48;2;0;0;0m' in screen and b'\x1b[38;2;255;255;255m' in screen
    import re
    assert set(re.findall(rb'\x1b\[(?:38|48);2;[0-9;]+m', screen)) <= {b'\x1b[48;2;0;0;0m', b'\x1b[38;2;255;255;255m'}
    return p,master

def edit_value(fd,keys,value):
    send(fd,keys+b'\r');read_until(fd,b'Ctrl+U clear');send(fd,b'\x15'+value+b'\r');read_until(fd,b'Up/Down select   Enter edit')

def finish(p,fd):
    try:
        assert p.wait(timeout=8)==0
    finally:
        if p.poll() is None:p.kill();p.wait()
        os.close(fd)

with tempfile.TemporaryDirectory(prefix='ioql-minimal-test-') as tmp:
    tmp=Path(tmp)
    config,cache,trace,env=fixture(tmp/'normal')
    headless(env);assert_launch(trace)
    assert not (cache/'servers.json').exists()
    assert 'Session closed.' in (cache/'launcher.log').read_text()
    print('Silent launch without terminal, separate scheduling, ordered shutdown: PASS',flush=True)
    config,cache,trace,env=fixture(tmp/'settings')
    p,fd=tui_start(env,['--settings'])
    # Initial cursor on game affinity. Change all four values, then save only.
    edit_value(fd,b'',b'');edit_value(fd,b'j',b'4');edit_value(fd,b'j',b'');edit_value(fd,b'j',b'5')
    send(fd,b's');finish(p,fd);assert not trace.exists()
    text=config.read_text();assert 'game_cpu ""' in text and 'backend_cpu ""' in text and 'game_nice "4"' in text and 'backend_nice "5"' in text,text
    headless(env);assert_launch(trace,edit=True)
    print('Settings-only TUI, persisted affinity/niceness, subsequent silent launch: PASS',flush=True)
    config,cache,trace,env=fixture(tmp/'first',account=False)
    p,fd=tui_start(env,[]);edit_value(fd,b'',b'mock-user');send(fd,b's');finish(p,fd)
    # The setup process exits before the detached supervisor finishes.
    end=time.monotonic()+10
    while time.monotonic()<end and not any(e['event']=='host-stop' for e in events(trace)):time.sleep(.05)
    assert_launch(trace);assert 'account "mock-user"' in config.read_text()
    print('First-run account setup saves and detaches automatically: PASS',flush=True)
    config,cache,trace,env=fixture(tmp/'fail',failure=True)
    headless(env,1);assert [x['event'] for x in events(trace)]==['host-start']
    assert 'Backend not ready' in (cache/'launcher.log').read_text()
    print('Failed readiness blocks game and records error: PASS',flush=True)
    config,cache,trace,env=fixture(tmp/'paths')
    root=tmp/'paths'/'Steam with spaces';root.mkdir()
    game=tmp/'paths'/'Alternative game';game.mkdir();executable(game/'ioquakelive-vulkan.x86_64',GAME)
    p,fd=tui_start(env,['--settings'])
    edit_value(fd,b'jjjj',str(root).encode());edit_value(fd,b'j',str(game).encode());send(fd,b's');finish(p,fd)
    assert f'steam_root "{saved_path(root, env)}"' in config.read_text()
    assert f'game "{saved_path(game, env)}"' in config.read_text()
    headless(env);assert_launch(trace)
    assert events(trace)[0]['steam_root']==str(root)
    assert events(trace)[0]['runtime']==''
    print('Custom Steam/game paths, paths with spaces, optional runtime: PASS',flush=True)

    config,cache,trace,env=fixture(tmp/'conty')
    conty=tmp/'conty'/'my Conty.sh';executable(conty,'#!/bin/sh\nexit 0\n')
    p,fd=tui_start(env,['--settings'])
    edit_value(fd,b'jjjjjj',str(conty).encode());send(fd,b's');finish(p,fd)
    assert f'conty_script "{saved_path(conty, env)}"' in config.read_text()
    headless(env);assert_launch(trace)
    assert events(trace)[0]['conty']==str(conty)
    print('Optional Conty path with spaces, settings persistence and propagation: PASS',flush=True)

    # A completely new HOME: no config file or legacy development tree.
    config,cache,trace,env=fixture(tmp/'clean',account=False)
    config.unlink()
    base=tmp/'clean'; default_game=base/'Games/ioquakelive';default_game.mkdir(parents=True)
    executable(default_game/'ioquakelive-vulkan.x86_64',GAME)
    default_steam=base/'.steam/root';default_steam.mkdir(parents=True)
    conty=base/'conty_lite.sh';executable(conty,'#!/bin/sh\nexit 0\n')
    p,fd=tui_start(env,[])
    edit_value(fd,b'',b'mock-user')
    edit_value(fd,b'j',str(GAME_CPU).encode());edit_value(fd,b'j',b'2')
    edit_value(fd,b'j',str(BACK_CPU).encode());edit_value(fd,b'j',b'3')
    edit_value(fd,b'jjj',b'~/conty_lite.sh')
    send(fd,b's');finish(p,fd)
    end=time.monotonic()+10
    while time.monotonic()<end and not any(e['event']=='host-stop' for e in events(trace)):time.sleep(.05)
    assert_launch(trace)
    assert events(trace)[0]['steam_root']==str(default_steam)
    assert events(trace)[0]['conty']==str(conty)
    assert not (base/'misc/ioql-host').exists()
    assert f'game "{saved_path(default_game, env)}"' in config.read_text()
    print('Completely fresh setup, default directories and ~/ Conty path: PASS',flush=True)

    config,cache,trace,env=fixture(tmp/'setup-failure',account=False)
    # Preparation fails before the first-run launcher is allowed to detach.
    runner=Path(env['IOQL_HOST_RUNNER']);runner.write_text(runner.read_text().replace("if sys.argv[1]=='--prepare': sys.exit(0)","if sys.argv[1]=='--prepare': sys.exit(5)"))
    p,fd=tui_start(env,[]);edit_value(fd,b'',b'mock-user');send(fd,b's')
    read_until(fd,b'Preparation failed')
    assert p.wait(timeout=8)==5;os.close(fd)
    assert not trace.exists() and 'account "mock-user"' in config.read_text()
    print('First-run preparation failure blocks game and preserves editable setup: PASS',flush=True)
