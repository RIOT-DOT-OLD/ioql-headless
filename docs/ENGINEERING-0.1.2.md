# IOQL Headless 0.1.2 — engineering report

Status: offline-validated release candidate, not a live-validated Valve release. The original 0.1.1 archive and binary archive were verified against their supplied SHA256SUMS; the source was extracted into an unchanged baseline and a separate Git worktree. The original review, tests and compatibility constraints were reviewed. The maintainer's approximately 75 MB to 11 MB observation is not a controlled measurement or a breakdown of the remaining allocations. No actual Valve libraries, real Steam login, game instance or GPU benchmark were available in this environment.

## 1. Architecture and actual resource ownership

The launcher is already a small C++17 process. Settings/preparation are transient, followed by a detached supervisor holding the session lock. It starts a native shell runner and then the real host, sends the selected account through an anonymous pipe, waits for the readiness byte, and starts the game in its own process group. It supervises the two child leaders and cleans up their groups. The host loads the verified Valve service and client libraries, establishes the genuine cached global user/pipe, checks identity/ownership/private ABI and independently verifies the peer completion protocol. The exec'd peer temporarily loads the client again and is reaped before the managed session becomes active. In steady state there is no shell runner, peer, Conty process, polling supervisor timer or extra IOQL-owned monitoring thread. The host calls the existing callback pump and connection checks, then sleeps for 250 ms; this corresponds to about four main-loop iterations/second plus call time, not an actual scheduler wakeup measurement. The libraries can create other threads and wakeups. No supported event notification contract was established from the supplied source; keep cadence/liveness intact rather than invent one.

| Ownership/category | Evidence and control |
|---|---|
| Launcher/supervisor | Measured in a fake child session: ~0.52 MiB PSS, one thread, no sampled idle CPU/fault/context-switch deltas. Under the target already. |
| Host-owned code | Stripped host binary measured below; ELF code/data size is not its live RSS. Offline helpers can be measured independently, not a live host floor. |
| Valve libraries | Not present here. Read-only segments may be reclaimable by Linux; executable and live data are not necessarily cold. Mapped paths and PSS available from the new tool in a real session. |
| Valve heap | Unknown live allocations, fragmentation and allocator caches; no reliable allocation-owner attribution from procfs. Only free pages/retained arenas can be reclaimed safely; no allocator interposition or library patches. |
| Thread stacks | Visible labeled stack mappings where kernel exposes labels; other anonymous mappings may contain thread stacks/TLS and cannot be identified precisely by name. Virtual reservation is not physical residency. |
| Loader and relocation state | Named ld-linux and ELF segments can be attributed, but private relocation/TLS/heap state is not fully separable without intrusive instrumentation. |
| System libraries | Named file mappings can be accounted for with PSS; compatible system copies can share physical pages with other processes. |
| Reclaimable file-backed data | Synthetic experiment below establishes a mechanism and trade-off, not the amount available in a live Valve session. |

Consequently the irreducible live 4–8 MiB target cannot be proved or disproved offline. For a real floor, capture combined frontend PSS, USS, Pss_Anon/Pss_File/Pss_Shmem and mapping data after warmup, compare no-trim vs startup trim and check stability. Do not attribute anonymous bytes to Valve or IOQL solely based on a `[heap]` label. A loader or debug CLI is not a stand-in for an authenticated host. Summed PSS apportions shared pages across their actual mappers; summed RSS is non-unique. USS is private clean+dirty. Neither substitutes for allocation ownership. No attempt was made to reduce address-space reservations simply to report smaller virtual memory.

## 2. Measurement environment and comparison

Debian 13, x86-64, Linux 6.18.64, GCC 14.2.0, Clang 17.0.0, glibc 2.41; container 4 CPU quota and five permitted logical CPUs. The benchmark fixtures are generated, offline, and do not perform Valve authentication. Timings are short-run wall-clock medians, affected by filesystem cache, instrumentation and scheduler noise; some exploratory measurements overlapped other build work. They are not hardware latency guarantees. Final supervisor comparison was run after compilation, with three five-second idle samples per version; separate 21-invocation CLI samples. Sizes use `strip --strip-unneeded`. Kernel kB counters are KiB. The original binary files are not used as a fair compiler benchmark; both source trees were built locally with their defaults.

| Metric | 0.1.1 | 0.1.2 | Absolute change | Relative change | Method / status |
|---|---:|---:|---:|---:|---|
| Launcher stripped bytes | 73,016 | 77,160 | +4,144 | +5.68% | Final GCC builds / measured |
| Host stripped bytes | 134,456 | 142,624 | +8,168 | +6.07% | Final GCC builds / measured |
| Supervisor PSS, kB | 533 | 533 | 0 | 0% | Median, synthetic session / measured |
| Supervisor RSS, kB | 1,808 | 1,812 | +4 | +0.22% | Same / measured |
| Supervisor USS, kB | 356 | 356 | 0 | 0% | Same / measured |
| Supervisor Anonymous, kB | 220 | 216 | -4 | -1.82% | Same / measured; page-sized noise |
| Supervisor threads / FDs | 1 / 4 | 1 / 4 | 0 / 0 | 0% | Same / measured |
| Supervisor swap, kB | 0 | 0 | 0 | n/a | Same / measured |
| Idle CPU ticks, CS and minor/major faults | 0 each | 0 each | 0 | n/a | All three 5 s samples; not a lifetime guarantee |
| Synthetic game-child readiness, ms | 3.804 | 5.083 | +1.279 | +33.6% | Fake child startup, 3 runs; 1 ms observation resolution/noisy; not faster |
| Launcher `--version`, ms | 1.353 | 1.264 | -0.089 | -6.6% | 21 CLI invocations / measured |
| Host `--list-builds`, ms | 1.293 | 1.265 | -0.028 | -2.2% | 21 CLI invocations / measured |
| Exact-path shell orchestration, ms | 108.866 | 97.776 | -11.090 | -10.19% | 7 synthetic DSO preflights, tracing wrappers; indicative |
| Instrumented shell external command calls | 19 | 13 | -6 | -31.58% | Includes final mock exec / measured |
| Shell full-file hash passes | 4 | 4 | 0 | 0% | 2 files x 2 passes; exact fixture |
| Shell logical hash input, MiB | 80 | 80 | 0 | 0% | 32+8 MiB DSOs x 2; physical reads unknown |
| Loader inspections | 3 | 3 | 0 | 0% | real ldd on synthetic files |
| 128 MiB ELF report peak RSS, kB | 132,744 | 1,800 | -130,944 | -98.64% | GNU time, same report bytes / measured |
| ELF report median wall, ms | 328.805 | 23.366 | -305.439 | -92.89% | 3 runs; static fixture / measured |
| Host verification FDs after checks | 2 | 0 | -2 | -100% | RAII lifetime / source inspection, real process NEEDS LIVE TEST |
| Scheduled file-reclaim events after startup | 1/5 min | 0 | -1/5 min | -100% | Static hold-loop inspection |
| Real host RSS | ~11 MB (maintainer) | unknown | n/a | n/a | NEEDS LIVE TEST; not controlled |
| Real combined frontend PSS/USS, anonymous, CPU, faults, FPS/percentiles | unknown | unknown | n/a | n/a | NEEDS LIVE TEST |

The slight code size increase pays for explicit event handling, memory-policy validation and bounded reporting. Neither executable is statically linked. The supervisor's target (<1 MiB PSS) is met offline before and after; an additional minimal supervisor binary would add build/IPC and maintenance complexity for no demonstrated aggregate benefit. No extra resident frontend process/thread is introduced. Direct NEEDED dependencies of both binaries are unchanged: `libstdc++.so.6`, `libgcc_s.so.1`, `libc.so.6`; indirect `libm.so.6` and the glibc dynamic loader; libdl/pthread are integrated into this glibc, older distributions may show separate DSOs. All normal compiler variants here retained PIE and RELRO; no security flag was disabled, BIND_NOW was absent in baseline and remains absent. Sanitizer non-PIE is test-only. Locally built ABI requirements: GLIBC 2.38, GLIBCXX 3.4.26 (previously 3.4.32), CXXABI 1.3.13 (combined). Hosted Ubuntu 22.04 packaging remains the older target environment and is not run here. No `-march=native` portable default.

## 3. Reclamation: measured trade-off

Fixture: 64 MiB files (32 cold, 16 hot, 8 executable, 4 writable, 4 private COW read-only). Touch pages, clear synthetic process reference bits only for the experiment, touch hot and executable pages again, then apply the selected policy and touch hot/cold data. Three repetitions per policy, median per phase. This simulates re-access, not game frame timing. Kernel reference accounting and reclaim effectiveness vary; all contents remain intact. No exact reclaim amount is required by tests. Major-fault counts below are cumulative from this fixture, not Valve or GPU faults.

| Policy | Immediate RSS kB | Immediate PSS kB | First hot access ms | Major faults after hot access | PSS after subsequent cold access kB |
|---|---:|---:|---:|---:|---:|
| No explicit reclaim | 67,484 | 66,129 | 0.049 | 0 | 66,129 |
| 0.1.2 heap-only default | 67,440 | 66,081 | 0.056 | 0 | 66,082 |
| 0.1.1 startup file reclaim | 6,032 | 4,660 | 8.304 | 2 | 62,004 |
| 0.1.1 recurring reclaim simulation | 6,028 | 4,656 | 7.087 | 2 | 62,000 |
| 0.1.2 experimental startup-file | 34,728 | 33,352 | 0.071 | 0 | 66,120 |

The legacy periodic simulation additionally evicted the already-refaulted pages a second time: median trim 1.810 ms, hot re-access 7.207 ms and two more major faults (four cumulative). In this fixture the new default's immediate PSS is 61,421 kB higher than legacy startup (about +1,318%); hot re-access is 8.248 ms faster (~99.3%). Selective startup-file PSS is 28,692 kB higher than legacy startup (~616%), but retains hot/executable pages in this experiment. It reclaims ~32 MiB cold data, and cold re-access still incurred one major fault (6.957 ms median). These numbers establish why lowering immediate RSS alone is insufficient; the no-trim and heap-only policies avoid induced file faults, but retain potentially reclaimable pages. In the heap-only run, Anonymous fell from 272 to 216 kB. The amount of useful free heap in a real host is unknown. The default prioritizes predictable gameplay and may increase the maintainer's measured RSS substantially. It must be compared on the real machine before deciding to publish.

The old broad mapping scan could include executable mappings, read-only COW pages and recently referenced data. The optional new policy observes smaps fields, permits only clean unreferenced read-only non-executable file mappings with no anonymous/dirty/swap accounting, confirms a canonical-root boundary and regular file device/inode, and rechecks the mapping and accounting before each advice. It does not assume an immutable mapping snapshot. Kernel advisory errors are ignored; no production reference-bit clearing, forced swapping, periodic scans, adaptive monitor or hard limits. The default has no mapping advice at all. A concurrent same-process remap or access can still race the opt-in advice; no claim of guaranteed coldness or exclusivity. One startup heap trim is after readiness: allocator lock waits cannot be bounded from outside Valve, so moving it before readiness could invalidate the 105 s gate. Startup overlap and heap-trim contention NEEDS LIVE TEST. Disable with `IOQL_NO_TRIM=1`.

## 4. Allocator experiments

Eight threads allocate/free varying sizes in 100 batches of 128 allocations per thread; threads stay alive during measurements. The workload intentionally exercises retained free memory and contention, not real session allocation. Three runs per environment, median. PSS includes process mappings; no live allocation owner inference. `CPU ms` sums process CPU, `p99` is batch duration, not per-allocation or gaming latency. Default glibc used nine arenas in the fixture, capped variants use one/two.

| Variant | Wall ms | CPU ms | Batch p99 us | Freed PSS kB | After explicit trim PSS kB |
|---|---:|---:|---:|---:|---:|
| glibc default | 31.91 | 113.11 | 4,365.91 | 27,527 | 3,092 |
| Two arenas / 128 KiB threshold (retained) | 24.07 | 58.41 | 2,012.90 | 23,175 | 2,404 |
| One arena | 47.45 | 106.67 | 3,041.99 | 21,583 | 2,428 |
| Automatic arenas (0) | 29.42 | 96.59 | 4,114.01 | 27,523 | 3,088 |
| Two arenas / 64 KiB | 32.66 | 90.45 | 2,153.73 | 23,111 | 2,296 |
| Two arenas / 1 MiB | 25.16 | 51.34 | 1,685.40 | 23,763 | 2,760 |
| Two arenas / tcache disabled | 80.63 | 194.59 | 3,553.12 | 1,515 | 752 |
| Two arenas / tcache count 4 | 28.44 | 59.84 | 2,443.97 | 22,607 | 2,336 |
| Tunable arena_max=1 | 54.10 | 123.18 | 2,824.88 | 22,983 | 2,508 |

One arena saved 1,592 kB before trim but lost that advantage after trim, and nearly doubled wall time. Disabling tcache made the retained PSS much smaller but wall and CPU time over three times the two-arena case. Threshold and tcache-count changes yield mixed trade-offs; no robust justification to change production defaults. Keep `MALLOC_ARENA_MAX=2`, `MALLOC_TRIM_THRESHOLD_=131072`, and tcache defaults. Host-specific overrides permit controlled real comparisons without modifying the game's allocator environment. Existing explicit traditional env overrides continue to work. No alternate allocator, interposition, global settings, or privileged tuning.

## 5. Startup, cryptography and dependency work

The shell checks both full hashes before deciding a profile, resolves dependencies with three ldd inspections, and rehashes both files before execution. The host independently hashes both descriptors before library loads; the peer separately hashes both on exec. Exact match path therefore has eight full-file hash passes across the normal parent/peer flow (four shell, two main host, two peer). Equivalent builds add reconstruction; proof seeding is explicit preparation only. A 40 MiB pair would supply 160 MiB logical hash input on that exact path, of which the shell fixture directly measures 80 MiB. Do not equate that with physical disk reads; the rest of startup and genuine Valve calls are not measurable here. None of the independent checks is removed. No cache authorizes a build by metadata or prior success; hashes, proof reconstruction, metadata and loaded mapping identity checks and private calls remain unchanged. No new profile or hash. The descriptors are scoped across all load/check operations then closed, including peer path; module handles remain. The change is resource-lifetime cleanup, not a change to the security boundary. Compare source byte-for-byte against baseline for build_profiles.hpp, integrity.hpp, sha256.hpp, proxy.hpp, and peer_result.hpp.

The shell now does a single awk pass per ldd output for version failures and missing names and only sorts a nonempty missing list. Mixed version/missing errors still fail closed; no Conty on ordinary launch. Static ELF reporting scans 64 KiB chunks with a 64-byte overlap and exact NUL-terminated matching, instead of allocating an entire protected prefix; the section/export inspection still uses bounded existing table allocations. Not part of trusted ELF equivalence. Byte-identical diagnostic fixture and boundary/truncation regressions pass. A rejected experiment unrolled the SHA message schedule, with identical digest on 256 MiB buffers; GCC -O2 median improved 928.459→918.777 ms (~1.0%), GCC -O3 worsened 880.392→903.916 ms (~2.7%), Clang -O2 950.008→921.246 (~3.0%), Clang -O3 essentially flat. No production cryptographic code changed; keep the simpler tested implementation. SHA-NI/multithreading not adopted: no portable measured advantage or independent optimized implementation validated. Full startup phase measurements, read bytes and genuine session latency need live tracing, not inference from the fixture.

Dependencies: direct native ELF imports above; POSIX shell/GNU coreutils and existing system `ldd`/text tools during startup/preparation; existing optional Conty importer only on `--prepare`; Python/compilers/binutils/GNU time for tests/benchmark/package only. No new resident library requirements. `steamclient.so`/`steamservice.so` pinned; `libvideo.so` and other resolved Valve/runtime dependencies unpinned. Prefer compatible distribution libraries instead of importing duplicate copies. We do not reorder the established validated runtime search policy, replace any Valve binaries or assume a library is dispensable because few pages are resident. The actual transitive Valve graph and mapping residency require a supported live session (`--check`, `--compat-report`, `memcheck --maps`). Existing dynamic-loader check/use gap and same-user trust boundary documented in COMPATIBILITY.md.

## 6. Compiler decisions

Local compiler matrix (interim candidate, before final diagnostic streaming; final default sizes in section 2). Representative rows, raw JSON includes 11 variants, CLI timing, ABI, NEEDED, resident supervisor sample and SHA throughput. LTO results are an experiment; compiler wrapper emitted a serial LTRANS note/warning, and no complete live integration result. Avoid an additional dependency on LTO plugins or changing build portability for unproven live gains. Host speed flags are chosen for existing full-file hashes, not blindly maximal compiler aggressiveness. Use `-Os` launcher and `-O2` host; function/data sections and linker GC slightly remove unused sections and in this environment lower the required libstdc++ symbol version. User overrides remain supported. No exceptions/RTTI/security changes.

| Compiler/flags | Launcher stripped bytes | Host stripped bytes | Supervisor PSS kB | SHA throughput MiB/s |
|---|---:|---:|---:|---:|
| GCC -Os | 77,168 | 97,640 | 537 | 223.3 |
| GCC -O2 | 109,984 | 142,616 | 559 | 247.0 |
| GCC -O3 | 114,072 | 142,608 | 559 | 259.2 |
| GCC -Oz | 77,168 | 97,640 | 537 | 219.8 |
| GCC -Os + GC | 77,160 | 97,640 | 537 | 230.3 |
| GCC -O2 + LTO | 105,904 | 122,152 | 559 | 266.4 |
| GCC -Os + LTO + GC | 77,168 | 89,456 | 537 | 237.9 |
| Clang -O2 | 118,072 | 146,672 | 563 | 234.3 |
| Clang -Os | 97,680 | 122,152 | 554 | 241.4 |
| Clang -Oz | 89,528 | 113,960 | 550 | 253.7 |
| GCC -Os static libstdc++/libgcc (launcher only) | 1,286,640 | n/a | 1,072 | n/a |

Static linking launcher more than doubled its synthetic PSS and increased file size enormously, despite unchanged GLIBC floor; rejected. Never static-link host. Separate debug symbols could be useful for development but no shipping memory savings compared with already stripped releases; no extra debug artifacts included. Native CPU optimization and forced architectural changes not evaluated as portable defaults. Local ABI inspection and reproducible packaging are validated; hosted CI and real loader behavior remain unverified.

## 7. Supervisor, IPC and tests

Original `waitid` blocked after checking the interruption flag, leaving a signal-before-wait race; readiness `poll` had a similar gap. Block only relevant signals in single-threaded supervision/preparation, atomically release them in `ppoll`/`sigsuspend`, check pending cancellation and `waitid(...WNOHANG|WNOWAIT)` before sleeping. Restore child masks and handlers before exec. No permanent extra descriptor, timer or thread; group leader retained until cleanup and SIGTERM/10s/SIGKILL semantics unchanged. Shutdown polling remains bounded and only runs during termination. Host failure leaves game running to allow normal exit, reports failure; no anti-cheat or network manipulation. pidfd/signalfd/epoll were considered but no need to require newer kernels or add a state machine for a supervisor already below target. The existing peer result handshake remains unchanged and tested; no duplicate long-running peer. No change to callback cadence, startup readiness deadline, game priority or affinity, first-run setup, config/locks/proofs, or legitimate auth checks.

New tests cover pending signal before wait, child exit before sleep, child mask restoration, host failure during game and cancellation while awaiting readiness; memory opt-out, dirty/cold/executable/changed map eligibility, unsupported advice, refault and outside/writable mapping protection; independent in-process integrity, static ELF report chunk/NUL semantics; preflight command behavior and host-only overrides; process tree and library mapping accounting. All previous tests retained (memory regression generalized for advisory kernel behavior). Final GCC normal suite and Clang normal suite each emitted 62 PASS records, baseline 55. ASan/UBSan suite 62 PASS records; sanitizer packaging test rejects instrumented artifacts instead of testing normal release packaging. Fuzz seed 65553, 10,000 mutations: exit 0=5779, exit 3=4221; no unexpected exit or sanitizer diagnostic. No compiler warnings in final normal GCC/Clang and ASan/UBSan builds. Commands and raw logs accompany release; see BENCHMARKING.md. `perf` and `strace` were unavailable here; no live syscall, cache miss, scheduler wakeup, game frame-time, input latency or sustained Valve PSS/CPU claim. No new actions or unverifiable pins. Existing hosted reproducibility/provenance and sanitizer CI retained; local Clang tests passed, hosted jobs not run.

## 8. Release recommendation and remaining limitations

This candidate makes real improvements to idle behavior, failure robustness, startup utility count and large-ELF diagnostic peak allocation. The requested 4–8 MB live host RSS is not established; even the 11 MB observation may not be reproducible with the less aggressive default. Neither real aggregate PSS nor gameplay timing is verified. The alternative startup-file policy is explicitly experimental and may have a higher startup cost, different effects on real mapped files, and concurrent mapping races. Do not impose a hard limit to achieve a target. Full live A/B in BENCHMARKING.md is the acceptance gate: keep the candidate only if legitimate session and gameplay stability, PSS, CPU and faults are acceptable compared to 0.1.1. Test rollback before publication. Real login, owner/session/IPC and anti-cheat compatibility remain NEEDS LIVE TEST; anti-cheat behavior is not established. No external repo push or real installation modification was performed. No Valve binary is shipped.
