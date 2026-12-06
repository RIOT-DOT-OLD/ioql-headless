#!/usr/bin/env python3
"""Reproducible archive metadata and integrity of normal/sanitized packaging."""
import hashlib
import os
from pathlib import Path
import subprocess
import tarfile
import tempfile

ROOT=Path(__file__).resolve().parents[1]
version=(ROOT/'VERSION').read_text().strip()
name='ioql-headless-'+version
with tempfile.TemporaryDirectory(prefix='ioql-package-') as tmp:
    p=Path(tmp)
    env=dict(os.environ,SOURCE_DATE_EPOCH='1700000000')
    def package(out):
        return subprocess.run([ROOT/'scripts/package.sh',out],env=env,capture_output=True,text=True,timeout=30)
    if os.environ.get('IOQL_TEST_CXXFLAGS'):
        r=package(p/'sanitized');assert r.returncode!=0 and 'normal release binaries' in r.stderr,(r.stdout,r.stderr)
        print('Sanitizer binaries cannot accidentally be packaged for release: PASS')
    else:
        for out in (p/'one',p/'two'):
            r=package(out);assert r.returncode==0,(r.stdout,r.stderr)
        for filename in (name+'-source.tar.gz',name+'-linux-x86_64.tar.gz',name+'-SHA256SUMS'):
            a=p/'one'/filename;b=p/'two'/filename
            assert a.read_bytes()==b.read_bytes(),filename
            if filename.endswith('.tar.gz'):
                assert a.read_bytes()[4:8]==b'\0'*4 # gzip -n
                with tarfile.open(a) as tar:
                    members=tar.getmembers();assert members
                    assert all(m.uid==m.gid==0 and m.mtime==1700000000 for m in members)
                    assert all('__pycache__' not in m.name for m in members)
                    if 'linux-x86_64' in filename:
                        assert tar.getmember(name+'-linux-x86_64/scripts/memcheck.sh').mode&0o111
                        assert b'GLIBC_' in tar.extractfile(name+'-linux-x86_64/BINARY-REQUIREMENTS.txt').read()
        for row in (p/'one'/(name+'-SHA256SUMS')).read_text().splitlines():
            digest,filename=row.split();assert hashlib.sha256((p/'one'/filename).read_bytes()).hexdigest()==digest
        print('Release archives byte-identical at fixed epoch, normalized metadata, ABI report and checksums: PASS')
