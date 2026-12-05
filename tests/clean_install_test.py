#!/usr/bin/env python3
import os
import pwd
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='ioql-clean-install-') as tmp:
    base = Path(tmp)
    home = base/'home'
    prefix = base/'prefix with spaces'
    for directory in (home, prefix/'bin', prefix/'libexec/ioql-native-host'):
        directory.mkdir(parents=True)
    removed = [home/'.config/ioql-headless', home/'.cache/ioql-headless',
               home/'.cache/ioql-native-host', home/'.local/share/ioql-headless',
               home/'misc/ioql-host/runtime']
    preserved = [home/'.steam/root', home/'Games/ioquakelive', home/'misc/ioql-host/src']
    for directory in removed+preserved:
        directory.mkdir(parents=True)
        (directory/'marker').write_text('marker')
    (prefix/'bin/ioql-headless').write_text('old launcher')
    (prefix/'bin/ioql-session').write_text('old session')
    (prefix/'bin/ioql').symlink_to('ioql-headless')
    (prefix/'bin/unrelated').write_text('keep')
    (home/'conty_lite.sh').write_text('keep')
    env = {k:v for k,v in os.environ.items() if not k.startswith(('XDG_', 'IOQL_')) and k not in ('DESTDIR','PREFIX')}
    env.update(HOME=str(home), PREFIX=str(prefix))
    drop = None
    if os.getuid() == 0:
        nobody = pwd.getpwnam('nobody')
        for p in [base,*base.rglob('*')]:
            os.chown(p,nobody.pw_uid,nobody.pw_gid,follow_symlinks=False)
        def drop():
            os.setgroups([])
            os.setgid(nobody.pw_gid)
            os.setuid(nobody.pw_uid)
    def install(*args):
        r=subprocess.run([root/'install.sh',*args],env=env,preexec_fn=drop,capture_output=True,text=True,timeout=15)
        assert r.returncode==0,(r.stdout,r.stderr)
    install()
    assert all(p.exists() for p in removed+preserved)
    assert not (prefix/'bin/ioql-headless').exists() and not (prefix/'bin/ioql-session').exists()
    assert not (prefix/'bin/ioql').is_symlink()
    assert (prefix/'bin/unrelated').read_text()=='keep'
    assert subprocess.check_output([prefix/'bin/ioql','--version'],env=env,preexec_fn=drop,text=True).strip()=='IOQL 0.1'
    print('Upgrade removes obsolete executables and retains user state: PASS')
    install('--clean')
    assert not any(p.exists() for p in removed)
    assert all((p/'marker').read_text()=='marker' for p in preserved)
    assert (home/'conty_lite.sh').read_text()=='keep'
    assert (prefix/'bin/unrelated').read_text()=='keep'
    assert (prefix/'bin/ioql').is_file()
    print('Clean install resets IOQL state only: PASS')
