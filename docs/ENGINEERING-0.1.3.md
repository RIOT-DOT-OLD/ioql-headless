# IOQL Headless 0.1.3 — engineering report

## Scope and baseline

Exact published 0.1.2 source and binary archives were checked against their supplied SHA256SUMS. The source was extracted, built and tested before changes. The previous engineering report, raw benchmark results, review and tests were inspected. The development environment is Debian 13, GCC 14.2, Clang 17, glibc 2.41, Linux 6.18.64. The baseline normal suite emitted 62 PASS records. No Valve binaries, genuine Steam session, game or maintainer hardware are available here. All new measurements are offline or static; the previously reported ~11 MB host RSS is a maintainer observation, not a controlled measurement or a proven floor.

## Architecture and decisions

- `src/main.cpp` retains the settings TUI, persistent configuration, session lock, first-run preparation and blocking supervisor. The configured launch forks the runner and game in separately owned groups, checks the readiness record and supervises both. A dedicated supervisor executable, extra daemon or resident diagnostic thread would add complexity without evidence of benefit: the existing supervisor uses ~0.52 MiB PSS and showed no periodic activity in the sampled idle intervals.
- `host/run.sh` retains optional Conty import exclusively in preparation, read-only checks, the supported build selection, dependency validation and both full-file checksum passes. Each checksum pass now invokes the utility once for both files. No trust is transferred to cached success flags or metadata. With exact matching files of sizes C and S, the shell processes 2(C+S) logical input bytes and the host and independent peer each process C+S, total 4(C+S); equivalent verification/proof capture may perform additional I/O. This is a byte-count analysis, not a disk-read measurement. Physical reads depend on cache, filesystem and readahead.
- `host/src/main.cpp`, `integrity.hpp`, `sha256.hpp`, `build_profiles.hpp`, `proxy.hpp`, `compat_elf.hpp`, `proc_maps.hpp`, `account.hpp`, and `inventory.hpp` were reviewed. The initialization-only verification descriptors already have appropriate lifetimes after 0.1.2. ABI patterns, hashes, profile, proof reconstruction, loader identity, account validation, authentication, ownership and callback calls remain as before. The dynamic loader and unpinned transitive libraries remain outside the hash-pin boundary; the existing check/use gap is not eliminated. No proprietary libraries are shipped.
- `peer_result.hpp` retains the explicit post-cleanup record, EOF, exit-status and ECHILD rules. A completion pipe and optional pidfd wake the existing startup wait promptly. Timeout remains bounded by the existing maximum 50 ms callback interval and overall deadline. When both descriptors cease providing events, bounded waiting is used; no busy wait or new resident resource. Fallback test compiles with pidfd syscall availability disabled. Actual Valve reaping behavior still needs live confirmation.
- Shutdown waits for blocked SIGCHLD rather than the next polling tick while a leader is alive, then checks its group. Descendants that outlive the leader retain the bounded group scan because reparented processes do not send SIGCHLD to the supervisor. Leader remains waitable until group cleanup; deadline and TERM/KILL escalation unchanged. A failed readiness leader is rejected promptly even when a descendant holds the write descriptor open. No new polling during normal play.
- Valve callbacks remain at approximately 250 ms. No supported event notification or validated lower-frequency callback policy was established. No attempt to suppress or suspend Valve threads. The actual cost of the Valve loop and its background threads cannot be quantified offline.
- Production explicit reclamation is removed, including heap trimming, file advice, procfs scans for reclaim and project-specific allocator/trim selectors. The historical helper is moved to a development fixture, preserving the existing memory eligibility/opt-out tests in that context. Normal glibc/Linux memory management is sufficient and avoids intentionally creating refaults during gameplay. Diagnostic mapping inspection is on-demand only.
- Default two arenas, fixed 128 KiB glibc threshold, normal tcache remain. Standard inherited allocator environment values are honored, not required. IOQL injects defaults only in the host runner, never in the independent game child. No production IOQL-specific tuning switches. Existing configs, first-run preparation and explicit repair command remain compatible. A configured launch with missing libraries fails closed with a preparation hint, rather than starting Conty unexpectedly.
- Build remains portable x86-64, launcher -Os, host -O2, function/data sections and linker GC. Both normal executables remain dynamically linked, PIE and RELRO as observed in this environment; BIND_NOW was not present in either baseline or candidate. No security flags intentionally disabled. Existing release workflow/pins retained. No new runtime dependency.

## Before/after measurements

Medians unless specified. Linux procfs kB are KiB (1024 bytes). PSS apportions shared pages, USS is private resident pages. Neither equals virtual address space. Timing includes the harness and is sensitive to scheduler noise. Measurements cannot establish real input latency.

| Metric | 0.1.2 | 0.1.3 | Change | Relative | Method/status |
|---|---:|---:|---:|---:|---|
| Supervisor RSS, kB | 1816 | 1816 | 0 | 0% | Synthetic fake child supervision, 3 × 3 s |
| Supervisor PSS, kB | 536 | 536 | 0 | 0% | Same |
| Supervisor USS, kB | 360 | 360 | 0 | 0% | Same |
| Supervisor anonymous, kB | 220 | 220 | 0 | 0% | Same |
| Combined frontend PSS, kB | 671 | 671 | 0 | 0% | Supervisor + harmless fake host, game excluded |
| Combined frontend USS, kB | 472 | 472 | 0 | 0% | Same |
| Supervisor CPU ticks, idle delta | 0 | 0 | 0 | — | Same; 100 ticks/s, finite resolution |
| Supervisor context switches, idle delta | 0 | 0 | 0 | — | Same, both types |
| Supervisor faults, idle delta | 0 | 0 | 0 | — | Same, minor and major |
| Supervisor threads / FDs | 1 / 4 | 1 / 4 | 0 / 0 | 0% | Same |
| Clean group shutdown, ms | 52.612 | 2.147 | -50.465 | -95.9% | Synthetic promptly exiting children; observed by harness, not Valve teardown |
| Game marker startup, ms | 5.305 | 4.938 | -0.367 | -6.9% | Same fixture; small difference/noise |
| Peer completion, ms | 50.379 | 1.180 | -49.199 | -97.7% | 30 timed self-exec completion fixtures after warmup; candidate before final sub-ms timeout rounding fix |
| Shell preflight, ms | 94.727 | 92.571 | -2.156 | -2.3% | Seven harmless 32+8 MiB ELF fixture runs; overlapping timing ranges |
| Instrumented external commands | 13 | 11 | -2 | -15.4% | Same mock wrapper inventory, not syscall count |
| Shell checksum subprocesses | 4 | 2 | -2 | -50% | Same fixture; all four full-file hashes retained |
| Static ELF report peak RSS, kB | 1800 | 1800 | 0 | 0% | 128 MiB synthetic image |
| Static ELF report time, ms | 24.030 | 26.512 | +2.482 | +10.3% | Same, noisy; no claimed improvement |
| Stripped launcher, B | 77160 | 77168 | +8 | +0.01% | Static ELF measurement |
| Stripped host, B | 142624 | 130320 | -12304 | -8.63% | Static ELF measurement |
| Combined stripped executables, B | 219784 | 207488 | -12296 | -5.59% | Static ELF measurement |
| Post-policy mapping fixture PSS, kB | 66079 | 66139 | +60 | +0.09% | 5 runs; 0.1.2 heap-only vs 0.1.3 natural management |
| Post-policy mapping fixture anonymous, kB | 216 | 276 | +60 | +27.8% | Same, tiny absolute difference |
| Actual Steam-session PSS/RSS, CPU, faults, startup | Unknown | Unknown | — | — | NEEDS LIVE TEST |
| Actual game frame-time percentiles/input latency | Unknown | Unknown | — | — | NEEDS LIVE TEST |

Full JSON samples accompany the release externally. `perf` and `strace` were unavailable in the development environment, so actual syscall totals, scheduler wakeups, cache misses and migrations are not measured. Zero observed idle context switches/CPU ticks is not a scheduler-trace measurement. No full Valve initialization or memory ownership breakdown is available. The on-demand memcheck utility reports extended tree and map accounting; anonymous memory cannot reliably be attributed to a particular Valve allocation or thread from procfs alone. No additional monitoring runs during gameplay.

### Memory policy experiments

The historical 0.1.2 header was built directly in the synthetic fixture. Five runs per policy, fixed hot/cold mappings and reference-bit clearing confined to the fixture. This is intentionally not a genuine Valve heap or workload. PSS before access is a transient observation; page advice is advisory.

| Policy | PSS after policy, kB | PSS after cold access, kB | First hot access, ms | Cold access, ms | Median major faults after cold access |
|---|---:|---:|---:|---:|---:|
| 0.1.2 heap-only | 66079 | 66080 | 0.056 | 1.090 | 0 |
| 0.1.2 experimental file | 33346 | 66114 | 0.063 | 8.588 | 1 |
| 0.1.3 none | 66139 | 66139 | 0.053 | 1.059 | 0 |

Selective reclamation recovered ~32 MiB temporarily, then the cold access incurred extra faults and restored nearly all the residency. Heap-only trim costs ~0.016 ms in this small fixture and saves only 60 kB PSS; it can have a different effect in a large fragmented multithreaded heap. No live benefit establishes a justification for the explicit production call, especially while Valve-owned threads may use the allocator. 0.1.1's broad periodic policy had previously demonstrated hot-page refault costs; neither aggressive nor selective mapping reclamation is retained in production. The maintainer's earlier ~11 MB RSS may increase under 0.1.3. The real active working set and irreducible Valve memory remain unknown. Do not treat a higher RSS as proof of worse latency or a lower one as proof of improvement.

### Allocator experiments

Five runs of the same synthetic multithreaded allocator workload per configuration, medians. Retained free memory is measured while worker threads remain alive. These tests intentionally exercise allocator contention and fragmentation; absolute latencies are not game latency. Explicit trim in the allocator fixture is diagnostic only.

| Policy | Wall ms | CPU ms | Batch P99 us | Freed PSS kB |
|---|---:|---:|---:|---:|
| glibc-default | 29.628 | 114.786 | 4148.68 | 27525 |
| two-arenas | 26.890 | 60.888 | 2590.56 | 23793 |
| two-arenas-adaptive-threshold | 24.950 | 58.376 | 2169.54 | 23665 |
| one-arena | 49.510 | 120.183 | 3954.86 | 21021 |
| auto-arenas | 33.815 | 131.852 | 4274.82 | 27521 |
| trim-64k | 25.105 | 69.999 | 3632.49 | 22105 |
| trim-1m | 27.209 | 67.623 | 2830.54 | 23505 |
| tcache-off | 77.167 | 162.112 | 3241.77 | 1381 |
| tcache-four | 27.137 | 63.738 | 3133.82 | 23613 |
| tunable-arena-one | 46.467 | 102.568 | 3738.67 | 22445 |

One arena and disabled tcache reduce retained free memory at the cost of substantially worse allocation throughput and/or CPU cost. Adaptive threshold two-arenas results are slightly faster in this run but overlap the fixed-threshold results; allocations are largely below the threshold and this is not sufficient evidence for changing the existing production default. Keep two arenas and normal tcache. This is the best-supported conservative configuration, not a mathematically proven optimum for Valve's proprietary workload.

### Build and dependency decisions

Prior 0.1.2 compiler matrix was examined rather than repeating every exploratory combination. Its smaller -Os host traded off SHA throughput (~223 vs ~247 MiB/s for -O2); static libstdc++ approximately doubled the launcher PSS (~537 to 1072 kB); LTO gave mixed results. The code is still dominated by external Valve library work, not IOQL's compiled hot loop. The 0.1.3 GCC and Clang builds and tests validate the retained flags; a complete new optimization-level matrix was not rerun. Native-only flags, static linking, LTO changes, new compiler-specific layouts and an extra supervisor executable were rejected as insufficiently supported.

Both locally compiled executables list direct DT_NEEDED dependencies libstdc++.so.6, libgcc_s.so.1 and libc.so.6 (glibc 2.41 folds libdl/pthread into libc). The installed Steam/runtime dependencies vary with the supported machine and are not measured as actual loaded objects offline. Compatible native libraries remain preferred, optional imports remain limited to preparation, and no change to the game loader environment was introduced. Runtime ABI requirements of the local binary archive are GLIBC_2.38, GLIBCXX_3.4.26 and CXXABI_1.3.13; build from source on older systems. Hosted Ubuntu build and provenance remain unexecuted.

## Validation

Original source baseline: `make clean && make -j2 && make test`, exit 0 (62 PASS records). Candidate final checks:

```
make clean
make -j2
make test
python3 scripts/bench_offline.py --baseline /tmp/ioql013/ioql-headless-0.1.2 --seconds 3 --output /tmp/ioql013/bench/offline.json
python3 scripts/bench_preflight.py --baseline /tmp/ioql013/ioql-headless-0.1.2 --output /tmp/ioql013/bench/preflight.json
python3 scripts/bench_memory.py --baseline /tmp/ioql013/ioql-headless-0.1.2 --repeats 5 --output /tmp/ioql013/bench/memory.json
make clean
make -j2 CXX=clang++
make test CXX=clang++
make asan
make fuzz
make clean
make -j2
```

All above exited 0. GCC normal suite emitted 81 PASS records, Clang and sanitizer suites 82 each (counts are messages, not independent test-case totals). No compiler warnings or sanitizer diagnostics were reported in the final checks log. Fuzz seed 65553, 10,000 iterations, exits 0: 5779, exits 3: 4221; no other exit codes. The original tests are retained; the previous memory-policy tests run against the preserved standalone development fixture. Legacy IOQL-specific optimization variable expectations changed only for the intentional production removal, while generic allocator overrides and isolation remain tested. The first readiness fixture had an unintended inherited mock signal handler; it was fixed to exercise normal descendant termination. An initial benchmark failed because the procfs child-list file was unavailable; the harness now scans proc stat and the complete benchmark rerun passed. These were development fixture failures, not live results. The full final commands and outputs accompany the release.

The test suite includes plain configured launch through the real shell runner to harmless fixture executables, defaults isolation, missing dependencies, unsupported build rejection, proof corruption, changed files during preflight, independent integrity tests, multi-account parsing/settings, process shutdown, signal races, no-pidfd fallback, concurrent launch refusal, installation/upgrade and packaging safety. It does not test actual Valve behavior. The 0.1.3 production binary has no dynamic malloc_trim/madvise imports or legacy optimization policy selectors; test-only fixtures retain historical experiments.

## Remaining gates — NEEDS LIVE TEST

Follow BENCHMARKING.md: same legitimate Steam installation, saved account, game binary, settings and repeatable workload; install each release in turn and use plain `ioql`. Verify genuine sign-in, ownership, IPC, loader/ABI checks, multiple accounts and existing settings; first-run/prepare, missing dependency fail-fast, concurrent launch refusal, check/settings during session, normal exit, signal/group cleanup and backend failure. Compare at least three 30-minute runs per release with unchanged scheduling and collect whole frontend PSS/USS/anonymous, CPU and fault/context switch deltas, frame intervals and P95/P99/P99.9; use optional tracing only on separate diagnostic runs. No claims about actual FPS, input latency, hardware performance, real Steam memory floor or anti-cheat compatibility. Hosted release CI/provenance is also outstanding. Stop if integrity or session checks fail; reinstall the previous release normally to roll back. No GitHub push, user-system changes, or Valve binary redistribution.
