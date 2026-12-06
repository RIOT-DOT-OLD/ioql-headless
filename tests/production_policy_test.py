#!/usr/bin/env python3
"""Explicit reclamation is development-only, not a production strategy."""
from pathlib import Path
import subprocess
import re

ROOT = Path(__file__).resolve().parents[1]
for binary in (ROOT/'ioql-headless', ROOT/'host/ioql-native-host'):
    symbols = subprocess.check_output(['readelf','-Ws',binary], text=True)
    # No direct or imported calls to explicit reclaim, including in sanitized builds.
    for symbol in ('malloc_trim', 'madvise'):
        assert not re.search(r'\b'+symbol+r'(?:@[^\s]+)?(?:\s|$)',symbols), (binary,symbol)
    data = binary.read_bytes()
    for marker in (b'IOQL_NO_TRIM', b'IOQL_TRIM_POLICY', b'IOQL_DEBUG_MEM', b'Idle trim:'):
        assert marker not in data, (binary,marker)
runner=(ROOT/'host/run.sh').read_text()
for marker in ('IOQL_HOST_MALLOC_ARENA_MAX','IOQL_HOST_MALLOC_TRIM_THRESHOLD_','IOQL_HOST_GLIBC_TUNABLES'):
    assert marker not in runner, marker
print('Production binaries contain no explicit reclaim calls or experimental policy selectors: PASS')
