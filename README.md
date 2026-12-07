# IOQL Headless (Developed by AI)

**I am not responsible if this causes VAC bans**

**ME:**
Disclaimer: This project is **developed by ai** and the **documentation is written by ai**. This is because I don't care enough to write it myself, and I'm hoping this will be merged into ioquakelive by the devs there.
**"What's Conty"**? In short it's a way to launch programs in a minimal arch container that require multilib on nomultilib linux operating systems. See: https://github.com/kron4ek/conty

From here on out, **CLANKER:**
A lightweight native Steam frontend for ioQuakeLive on Linux x86-64. IOQL runs the locally installed Valve client libraries without starting the Steam desktop client or SteamWebHelper.

- Cached Steam sign-in and automatic session management.
- Independent, persistent CPU affinity and niceness settings.
- Native Vulkan or OpenGL game launch. No external server browser or background updater.
- Optional Conty library import for minimal Linux installations.

## Requirements

- Linux x86-64, glibc, libstdc++, POSIX threads, shell and GNU coreutils. See the release's ABI requirements for precompiled binaries.
- An existing Steam installation with a saved sign-in for an account that owns Quake Live.
- [ioQuakeLive (Splicho)](https://github.com/Splicho/ioquakelive) with its game assets.
- A supported Steam library build; see [compatibility](docs/COMPATIBILITY.md).

## Install

Close Steam, IOQL and ioQuakeLive before installation.

### Binary release

```sh
tar -xzf ioql-headless-0.1.3-linux-x86_64.tar.gz
cd ioql-headless-0.1.3-linux-x86_64
./install.sh
```

### Build from source

GCC or Clang with C++17 support and GNU Make are required. Python 3 is used for tests and optional offline benchmarks, not at runtime.

```sh
make -j2
make test
./install.sh
```

The installer replaces older IOQL executables and installs `ioql` in `/usr/local/bin` and the host in `/usr/local/libexec/ioql-native-host`. It uses `doas` or `sudo` if necessary. Settings and runtime libraries are retained by default.

For a fresh setup, run `./install.sh --clean` as the normal user. This removes previous IOQL settings, logs, private runtime and compatibility proofs. Steam, ioQuakeLive, Conty and source directories are not removed. If the installed Steam build relies on an existing equivalence proof, retain that proof by using the normal installer instead.

## Usage

For ordinary configured launches, simply run `ioql`. The other commands are for settings, diagnostics and maintenance, not performance tuning.

```sh
ioql                  # Launch
ioql --settings       # Edit settings
ioql --prepare        # Prepare dependencies and compatibility data
ioql --check          # Check the current installation
ioql --compat-report  # Report Steam binary compatibility
ioql --version
```

The first launch opens the terminal setup. Enter the Steam login name and choose the installation directories and scheduling settings. No password or token is stored by IOQL. Use the account's existing saved sign-in. If it expires, sign in through Steam again.

| Setting | Default |
|---|---|
| Steam root | `~/.steam/root` |
| ioQuakeLive directory | `~/Games/ioquakelive` |
| Conty script | Unset |
| SteamID64 (`account_id`) | Blank = auto |
| Renderer (`renderer`) | `vulkan` (`opengl` also supported) |
| Game CPU affinity | Inherit |
| Game niceness | 0 |
| Backend CPU affinity | Inherit |
| Backend niceness | 0 |

Use Up/Down to select, Enter to edit, Ctrl+U to clear, S to save and Esc to cancel. First-run save prepares the runtime and launches the game. Subsequent launches can run directly from dmenu without a terminal. Negative nice values require scheduling permission. Settings and checks remain available during an active session; a second launch is refused. If a configuration cannot be loaded, `ioql --settings` opens with defaults and an error message so it can be repaired.

### Multiple cached accounts

When Steam has more than one cached account in `config/loginusers.vdf` under the Steam root, enter the corresponding 17-digit individual SteamID64 in the **SteamID64 (blank = auto)** row. Keep the login name and ID for the same account. Blank is accepted only when the host finds exactly one valid cached account. Changing the login name to a different value clears the saved ID; editing unrelated settings does not. IOQL does not print cached sign-in tokens.

### Dependencies

Most native Steam installations can use their system libraries directly. If `ioql --check` reports missing libraries, install the corresponding distribution packages or configure a trusted Conty executable in settings. On minimal systems, for example, enter `~/conty_lite.sh` and run `ioql --prepare`. IOQL imports supported missing libraries into `~/.local/share/ioql-headless/runtime`. Conty is only executed by `ioql --prepare` (including the first-run setup preparation). An ordinary launch with missing dependencies fails with a preparation hint; it never starts Conty. `--check` is read-only. The host readiness timeout is 105 seconds.

Run `ioql --prepare` before updating Steam to capture compatibility data from the supported build. After updating, run `ioql --check`; if the build is unsupported, use `ioql --compat-report` and wait for a supported profile. Do not update Steam while IOQL is running. New Steam builds that change the loaded ELF image require a compatible IOQL release.

`--check` reports prospective dependency resolution through `ldd`. `--compat-report` performs static inspection, even on unsupported builds. Both show an observed active host mapping snapshot if available; otherwise they clearly distinguish prospective dependencies/static candidates from actual loaded objects. `libvideo.so` and other dependencies are unpinned.

## Threat model and compatibility

IOQL verifies `steamclient.so` and `steamservice.so` against compiled-in SHA-256 values or reconstructs those values using the protected-prefix proof. The host independently verifies open file descriptors, checks file metadata and loaded mapping identity, and retains the existing private ABI checks. It is not a sandbox. Same-user attackers, the environment's initial dynamic loader, other unpinned libraries and malicious system packages are outside the protection boundary. A check/use gap remains between shell preflight and dynamic loading, including constructors and concurrent in-place edits. See [compatibility](docs/COMPATIBILITY.md).

Anti-cheat compatibility is not established. Using Valve's client libraries without its desktop client may conflict with Valve's terms; users accept that risk. This release does not bypass or emulate security or ownership checks. Version 0.1.3 requires live validation on a supported installation.

## Memory

RSS counts shared and reclaimable pages; PSS apportions shared pages, and USS counts private resident pages. Neither virtual address space nor a smaller RSS alone establishes lower memory cost or lower gaming latency. Prefer compatible distribution libraries over private Conty copies to share system mappings.

IOQL has one automatic runtime configuration. The host uses normal glibc allocation with a default of two arenas and a 128 KiB trim threshold, retaining normal thread-local caches. These defaults are scoped to the host and do not change the game's environment. As with other glibc applications, explicitly inherited standard allocator settings are respected; no IOQL-specific performance switches are needed or supported.

The production host never explicitly trims the heap or pages out mappings. Linux and glibc manage residency naturally. The callback/connection loop retains its existing 250 ms cadence; the launcher blocks on child/signal events during play. The old experimental trim and allocator options have been removed from the production path. Compared with older releases, RSS may be higher without indicating a larger active working set. Real Steam-session PSS and gameplay latency are **NEEDS LIVE TEST**.

Run `./scripts/memcheck.sh` from either extracted archive at one and thirty minutes into a session. `--tsv` gives per-process machine-readable counters; `--maps` adds per-process mapping attribution. The frontend total excludes the game and its descendants. PSS/USS are preferable to sums of RSS, which double-count shared pages. The tool is external and runs only when invoked, needs no extra runtime service, does not read argv or environment, and never signals the session. Its snapshots are not atomic; missing fields are reported as unavailable, and path-based attribution cannot establish who owns anonymous allocations.

See [benchmarking](docs/BENCHMARKING.md) for controlled memory and frame-time comparisons, and [engineering results](docs/ENGINEERING-0.1.3.md) for measured offline results, rejected optimizations, and outstanding live tests. Do not impose a hard `MemoryMax`: killing the host would drop the session. No memory limit or system-wide tuning is required.

## Verifying a release

Download the archives and matching `SHA256SUMS` from the release page. From their directory:

```sh
sha256sum -c ioql-headless-0.1.3-SHA256SUMS
gh attestation verify ioql-headless-0.1.3-linux-x86_64.tar.gz -R RIOT-DOT-OLD/ioql-headless
gh attestation verify ioql-headless-0.1.3-source.tar.gz -R RIOT-DOT-OLD/ioql-headless
```

Checksums detect corruption, but an attacker able to replace an archive could also replace its checksum file. A verified provenance attestation binds the artifact digest to the expected repository/workflow and build identity; a separately trusted maintainer signature, if added, can provide another authenticity check. Neither establishes source-code correctness. Review the attestation's source tag and commit. GitHub CLI is optional verification tooling, not a runtime dependency.

To package locally, build normal binaries and run `SOURCE_DATE_EPOCH=$(git log -1 --format=%ct) ./scripts/package.sh`. Packaging uses normalized archive timestamps, ownership and ordering, plus gzip without timestamp metadata. Without Git, supply `SOURCE_DATE_EPOCH` explicitly (the deterministic fallback is zero). Identical compiled inputs produce reproducible archives; this is not a guarantee of identical compiler output on different systems. `BINARY-REQUIREMENTS.txt` lists the compiled ABI requirements. `make asan` runs the offline suite with ASan/UBSan; `make fuzz` runs 10,000 deterministic ELF mutations using the sanitized binaries. Use `make clean && make -j2 CXX=clang++ && make test CXX=clang++` to check Clang compatibility. Run `make clean && make` before installing or packaging a normal release.

## Files

| Path | Purpose |
|---|---|
| `~/.config/ioql-headless/config` | Settings |
| `~/.cache/ioql-headless/` | Session logs and session/host locks |
| `~/.local/share/ioql-headless/` | Optional private runtime and compatibility proofs |

XDG directory overrides are supported. To remove installed program files, use `sudo make uninstall` from the source tree or remove the installed `ioql` and `ioql-native-host` files.

## License

MIT. Valve binaries and game assets are not included.
