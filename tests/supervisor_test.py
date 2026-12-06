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
if sys.argv[1]=='--check': print('Mock read-only check');sys.exit(0)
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

    config,cache,trace,env=fixture(tmp/'account-id')
    p,fd=tui_start(env,['--settings'])
    edit_value(fd,b'jjjjjjj',b'76561198000000000');send(fd,b's');finish(p,fd)
    assert 'account_id "76561198000000000"' in config.read_text()
    p,fd=tui_start(env,['--settings'])
    edit_value(fd,b'jjjjjjj',b'765611980000000000');send(fd,b's');finish(p,fd)
    assert 'account_id "76561198000000000"' in config.read_text()
    headless(env);assert events(trace)[0]['account_id']=='76561198000000000'
    p,fd=tui_start(env,['--settings']);edit_value(fd,b'k',b'mock-user');send(fd,b's');finish(p,fd)
    assert 'account_id "76561198000000000"' in config.read_text()
    p,fd=tui_start(env,['--settings']);edit_value(fd,b'k',b'other-user');send(fd,b's');finish(p,fd)
    assert 'account_id ""' in config.read_text()
    p,fd=tui_start(env,['--settings']);edit_value(fd,b'jjjjjjjj',b'opengl');send(fd,b's');finish(p,fd)
    assert 'renderer "opengl"' in config.read_text()
    print('SteamID64 validation, persistence, name-change clearing and renderer selection: PASS',flush=True)

    for i,bad in enumerate(('game_nice "20"\n','account "unterminated','account','account "a" extra','account_id "12345678901234567"\n')):
        config,cache,trace,env=fixture(tmp/f'bad-config-{i}')
        config.write_text(bad)
        for mode in ('--check','--prepare','--launch'):
            r=subprocess.run([BIN,mode],env=env,capture_output=True,timeout=5)
            assert r.returncode!=0 and not trace.exists(),(mode,r.stdout,r.stderr)
        master,slave=pty.openpty();fcntl.ioctl(slave,termios.TIOCSWINSZ,struct.pack('HHHH',28,100,0,0))
        p=subprocess.Popen([BIN,'--settings'],stdin=slave,stdout=slave,stderr=slave,env=env,start_new_session=True);os.close(slave)
        screen=read_until(master,b'Up/Down select   Enter edit');assert b'Config invalid; defaults loaded:' in screen
        edit_value(master,b'k',b'repaired-user');send(master,b's');finish(p,master)
        assert 'account "repaired-user"' in config.read_text() and not trace.exists()
    print('Malformed/invalid configs fail normal launch but can be repaired via settings: PASS',flush=True)

    # A child ignoring SIGTERM must still die when its leader exits on TERM.
    # Keep the launcher alive until escalation; inspect process identity/state
    # rather than requiring PID 1 in a container to promptly reap orphans.
    config,cache,trace,env=fixture(tmp/'group-shutdown')
    exe=tmp/'group-shutdown'/'game'/'ioquakelive-vulkan.x86_64'
    executable(exe,'''#!/usr/bin/env python3
import json,os,signal,time
from pathlib import Path
r,w=os.pipe()
pid=os.fork()
if pid==0:
    os.close(r);signal.signal(signal.SIGTERM,signal.SIG_IGN)
    os.write(w,b'R');os.close(w)
    while True: time.sleep(1)
os.close(w);assert os.read(r,1)==b'R';os.close(r)
with Path(os.environ['TEST_TRACE']).open('a') as f: f.write(json.dumps(dict(event='grandchild',pid=pid))+'\\n')
while True: signal.pause()
''')
    p=subprocess.Popen([BIN],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env,start_new_session=True)
    try:
        end=time.monotonic()+10
        while time.monotonic()<end and not any(e['event']=='grandchild' for e in events(trace)):time.sleep(.05)
        child=next(e['pid'] for e in events(trace) if e['event']=='grandchild')
        # Settings and --check remain accessible; a second session is refused.
        second=subprocess.run([BIN],env=env,stdin=subprocess.DEVNULL,capture_output=True,timeout=5)
        assert second.returncode!=0 and b'already running' in second.stderr
        check=subprocess.run([BIN,'--check'],env=env,capture_output=True,text=True,timeout=5)
        assert check.returncode==0 and 'Mock read-only check' in check.stdout
        q,fd=tui_start(env,['--settings']);send(fd,b'\x1b');finish(q,fd)
        p.send_signal(signal.SIGINT);assert p.wait(timeout=15)!=0
        end=time.monotonic()+3
        while time.monotonic()<end:
            stat=Path(f'/proc/{child}/stat')
            if not stat.exists():break
            try: state=stat.read_text().rsplit(')',1)[1].split()[0]
            except FileNotFoundError:break
            if state in ('Z','X'):break
            time.sleep(.05)
        else:raise AssertionError('grandchild survived group shutdown')
        assert any(e['event']=='host-stop' for e in events(trace))
    finally:
        if p.poll() is None:p.kill();p.wait()
    print('Ctrl+C, second-session refusal and TERM-resistant grandchild escalation: PASS',flush=True)

    config,cache,trace,env=fixture(tmp/'backend-exit')
    runner=Path(env['IOQL_HOST_RUNNER'])
    runner.write_text(runner.read_text().replace('while True: signal.pause()', "while not Path(os.environ['TEST_TRACE']+'.exit').exists(): time.sleep(.01)\nsys.exit(7)"))
    game=tmp/'backend-exit'/'game'/'ioquakelive-vulkan.x86_64'
    executable(game,'''#!/usr/bin/env python3
import os,signal,time
from pathlib import Path
Path(os.environ['TEST_TRACE']+'.game').write_text(str(os.getpid()))
while not Path(os.environ['TEST_TRACE']+'.quit').exists():time.sleep(.01)
''')
    p=subprocess.Popen([BIN],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env,start_new_session=True)
    try:
        game_marker=Path(str(trace)+'.game');deadline=time.monotonic()+8
        while not game_marker.exists() and time.monotonic()<deadline:time.sleep(.01)
        assert game_marker.exists()
        game_pid=int(game_marker.read_text());Path(str(trace)+'.exit').touch()
        deadline=time.monotonic()+8
        while time.monotonic()<deadline:
            if 'backend exited while the game was running' in (cache/'launcher.log').read_text():break
            time.sleep(.01)
        else:raise AssertionError('host exit not observed')
        assert p.poll() is None and Path(f'/proc/{game_pid}').exists()
        Path(str(trace)+'.quit').touch();assert p.wait(timeout=10)!=0
    finally:
        Path(str(trace)+'.quit').touch();Path(str(trace)+'.exit').touch()
        if p.poll() is None:p.send_signal(signal.SIGTERM);p.wait(timeout=15)
    print('Backend failure during gameplay is observed without killing the game: PASS',flush=True)

    config,cache,trace,env=fixture(tmp/'cancel-ready')
    runner=Path(env['IOQL_HOST_RUNNER'])
    runner.write_text(runner.read_text().replace("log('ready'); os.write(fd,b'R'); os.close(fd)", "while True: signal.pause()"))
    p=subprocess.Popen([BIN],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env,start_new_session=True)
    try:
        deadline=time.monotonic()+8
        while not events(trace) and time.monotonic()<deadline:time.sleep(.01)
        assert events(trace) and events(trace)[0]['event']=='host-start'
        start=time.monotonic();p.send_signal(signal.SIGTERM);assert p.wait(timeout=5)!=0
        assert time.monotonic()-start<5
        assert [x['event'] for x in events(trace)]==['host-start','host-stop']
    finally:
        if p.poll() is None:p.send_signal(signal.SIGTERM);p.wait(timeout=15)
    print('Cancellation interrupts pending readiness without launching the game: PASS',flush=True)

    # A failed runner can leave the write end inherited by a descendant.
    # Its leader's exit must wake the supervisor without waiting 105 seconds.
    config,cache,trace,env=fixture(tmp/'ready-writer-leak')
    runner=Path(env['IOQL_HOST_RUNNER'])
    runner.write_text(runner.read_text().replace("log('ready'); os.write(fd,b'R'); os.close(fd)\nwhile True: signal.pause()", """r,w=os.pipe()
pid=os.fork()
if pid==0:
    signal.signal(signal.SIGTERM,signal.SIG_DFL)
    os.close(r);os.write(w,b'R');os.close(w)
    while True: signal.pause()
os.close(w);assert os.read(r,1)==b'R';os.close(r)
log('writer-leak', pid=pid)
sys.exit(7)"""))
    start=time.monotonic()
    p=subprocess.Popen([BIN],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env,start_new_session=True)
    try:
        assert p.wait(timeout=6)!=0
        assert time.monotonic()-start<6
        e=events(trace);assert [x['event'] for x in e]==['host-start','writer-leak'],e
        leaked=e[1]['pid'];deadline=time.monotonic()+3
        while time.monotonic()<deadline:
            try: state=Path(f'/proc/{leaked}/stat').read_text().rsplit(')',1)[1].split()[0]
            except FileNotFoundError:break
            if state in ('Z','X'):break
            time.sleep(.02)
        else:raise AssertionError('failed runner left a live readiness writer')
    finally:
        if p.poll() is None:p.send_signal(signal.SIGTERM);p.wait(timeout=15)
    print('Runner exit with inherited readiness writer fails promptly and cleans group: PASS',flush=True)

    # A malformed readiness record is never a launch authorization.
    config,cache,trace,env=fixture(tmp/'invalid-ready')
    runner=Path(env['IOQL_HOST_RUNNER'])
    runner.write_text(runner.read_text().replace("os.write(fd,b'R')", "os.write(fd,b'X')"))
    headless(env,expected=1)
    assert not any(e['event']=='game' for e in events(trace))
    print('Invalid readiness record rejected without launching game: PASS',flush=True)

    # Bare command, no optimization options and no configured scheduling.
    config,cache,trace,env=fixture(tmp/'plain-defaults')
    config.write_text(f'game "{tmp / "plain-defaults" / "game"}"\naccount "mock-user"\n')
    headless(env)
    e=events(trace);assert e[0]['cpu']==CPUS and e[2]['cpu']==CPUS,e
    assert e[0]['nice']==0 and e[2]['nice']==0,e
    assert [x['event'] for x in e]==['host-start','ready','game','host-stop']
    print('Plain command preserves inherited CPU affinity and default niceness for both children: PASS',flush=True)
