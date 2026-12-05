# Compatibility

IOQL uses unmodified Valve client and service libraries from an existing Steam installation. The private ABI is build-specific. The current registry (`host/src/build_profiles.hpp`) contains one Linux x86-64 build pair. Authentication, game ownership, IPC, an online connection and shutdown have been tested on Gentoo. Wider distribution and anti-cheat compatibility have not been established. Windows is not supported in this release.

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

The report contains hashes, ELF metadata and interface/export names. It does not load the libraries. A report is sufficient for initial triage; do not attach Steam binaries, session caches or account logs.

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
