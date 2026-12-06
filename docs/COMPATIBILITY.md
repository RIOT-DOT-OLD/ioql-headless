# Compatibility

IOQL uses unmodified Valve client and service libraries from an existing Steam installation. The private ABI is build-specific. The current registry (`host/src/build_profiles.hpp`) contains one Linux x86-64 build pair. Authentication, game ownership, IPC, an online connection and shutdown were tested on Gentoo for 0.1. The 0.1.3 candidate has not been independently live-validated; a maintainer reported lower 0.1.1 RSS, without an allocation breakdown. Wider distribution and anti-cheat compatibility have not been established. Windows is not supported in this release.

## Steam updates

```sh
ioql --prepare
ioql --check
```

Preparation records a local proof of the supported build. Exact SHA-256 matches are accepted. For different hashes, IOQL can verify that all ELF headers, program segments and file-backed mapped pages are unchanged by reconstructing the approved file hash from the candidate's protected prefix and the locally saved original tail. Changes to executable code, mapped data or ABI require a new verified profile. Missing or corrupt proofs cannot authorize new binaries.

If Steam updates to an unsupported build, run:

```sh
ioql --compat-report > steam-compat.txt
```

The report contains hashes, ELF metadata, interface/export names, static library candidates or an observed live host mapping snapshot, and the current informational `libvideo.so` hash. It does not load the libraries or run `ldd` on an unsupported build. A report is sufficient for initial triage; do not attach Steam binaries, session caches or account logs.

### Maintaining profiles

Verify new library hashes, private interface layouts, and service entry points against the installed build. Validate native loading, cached login, ownership, game IPC, normal security checks and session shutdown before adding a profile. Offline tests check the resolver and lifecycle; they do not replace live compatibility tests. Do not update Steam while IOQL is running.

## Native dependencies

Valve's libraries require the normal Linux runtime and may require audio, video and network-management client libraries even without the desktop interface. `ioql --check` lists missing SONAMEs. The optional Conty importer handles these known dependencies:

```
libpulse.so.0             libpulsecommon-17.0.so
libnm.so.0                libsndfile.so.1
libsystemd.so.0           libasyncns.so.0
libFLAC.so.12             libopus.so.0
libmpg123.so.0            libmp3lame.so.0
libva.so.2
```

The importer copies only missing x86-64 ELF shared objects and does not overwrite existing files. System packages are preferred on standard distributions. Imported libraries must be compatible with the host system; they need maintenance when their upstream packages change.

## Integrity boundary

The compiled-in client and service SHA-256 values remain the only trust anchors. In 0.1.1, the host independently opens both canonical targets with `O_NOFOLLOW`, records their device/inode, size, mtime and ctime, and hashes bounded open descriptors. The shell's `equivalent` status only allows the host to attempt independent reconstruction of the original digest from the protected prefix and private proof tail. It cannot authorize a new digest. Exact matches need no proof. The existing private instruction, RVA, slot and neighboring-method checks are unchanged.

Before each explicit library load, the host checks that the verified descriptors and canonical paths still match the recorded metadata. It then checks the dynamic loader's object identity and the device/inode of the actual file-backed `PT_DYNAMIC` mapping in `/proc/self/maps`. The service is opened by its verified absolute path, and its original base-namespace/name-residency check is retained. A synthetic ELF test demonstrates that a later client `DT_NEEDED=steamservice.so` resolves to the already loaded SONAME object even when a different service is earlier in the search path. The real Valve service's behavior remains **NEEDS LIVE TEST**.

This reduces but does not eliminate the check/use gap. The loader opens by path; constructors and relocation/IFUNC resolution can run before post-load validation. Concurrent same-user edits or mapping changes, including in-place modification, may race the checks. File metadata is not a cryptographic measurement of already mapped bytes. Same-user attackers are out of scope; do not run with untrusted environment settings, runtime libraries or a concurrently modified Steam tree. Only the two pinned Valve libraries are covered. `libvideo.so` has an optional informational registry field, initially null; its digest is reported but never enforced. System and Conty-imported dependencies are unpinned.

During a session both reports may read the locked host PID's `/proc` mappings without creating state or contacting Steam; the pin labels describe policy, not a new measurement of memory. With no readable active host, `--check` reports `ldd` resolution (not a guarantee of later `dlopen` behavior) and `--compat-report` lists static candidate files. The initial process loader, later dynamically loaded libraries, and mappings outside the selected roots are not covered by those inventories. Unsupported builds are never loaded for inventory.

Verification descriptors are now scoped to initialization and closed once the final library-load and mapped-identity checks complete. Loaded module handles remain alive, and the independently executed IPC peer retains its own verification. This does not enlarge the scope of the existing trust model: descriptors were not protection against concurrent same-user in-place writes.

In 0.1.3 the two shell passes each hash both pinned files in one checksum invocation. The preflight, post-dependency check, independent host verification and independent peer verification all remain necessary and are retained. Failed or malformed checksum output fails closed.

The IPC peer must complete and be reaped (directly or by the existing library-owned reaper) before the hold loop begins. Event-driven peer waiting retains the existing completion record, EOF, exit-status and maximum callback-wait requirements; older kernels without pidfd use bounded waiting. Startup and cleanup deadlines are unchanged.

The production host does not explicitly reclaim memory: no `malloc_trim`, `MADV_PAGEOUT` or mapping-based memory advice. Linux and glibc manage memory normally. Historical memory-policy experiments are development fixtures only. Two host allocator arenas and normal thread-local caches are the defaults. The separate game environment is not modified by host defaults. The effect on actual Valve memory use and gameplay is **NEEDS LIVE TEST**.
