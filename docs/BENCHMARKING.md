# Benchmarking IOQL 0.1.3

## Safety and repeatability

No Valve binaries, credentials, anti-cheat changes or privileged tuning are needed for offline tests. Keep the same authenticated Steam library build, game executable, configuration, map/demo, display mode, FPS cap, network conditions, kernel, CPU affinities and niceness for live comparisons. Do not run two sessions simultaneously. Shut down the game and host before swapping versions. Use the usual legitimate session; stop if verification fails. Do not force a memory limit, clear caches, change governors or modify Valve libraries. Record the machine/kernel, compiler, both version strings, and build identifiers (not tokens). Repeat at least three runs per condition, alternate condition order, and separately measure warm and cold launches. Do not infer input latency from FPS or frame times.

## Offline reproduction

Extract original 0.1.2 source into a separate directory and build both normal versions. From 0.1.3:

```sh
make clean
make -j2
make test
make asan
make fuzz
make clean
make -j2
python3 scripts/bench_offline.py --baseline /path/to/0.1.2 --seconds 3 --output offline.json
python3 scripts/bench_offline.py --baseline /path/to/0.1.2 --matrix --seconds 2 --output compiler-matrix.json
python3 scripts/bench_memory.py --baseline /path/to/0.1.2 --repeats 5 --output memory.json
python3 scripts/bench_preflight.py --baseline /path/to/0.1.2 --output preflight.json
```

To reproduce the independent peer-completion fixture (adjust the baseline path):

```sh
g++ -std=c++17 -O2 -I/path/to/0.1.2/host/src scripts/bench_peer.cpp -pthread -o /tmp/peer-baseline
g++ -std=c++17 -O2 -Ihost/src scripts/bench_peer.cpp -pthread -o /tmp/peer-candidate
/tmp/peer-baseline
/tmp/peer-candidate
```

Optional benchmark tools require Python 3, native development compilers, GNU binutils and GNU time. The compiler and memory fixtures use harmless generated data and fake child processes; no authentication mock is installed. The memory fixture clears reference bits in its own synthetic process to establish a controlled cold/hot distinction, never in production or a real Steam session. Kernel reclaim is advisory. A synthetic workload is not a Valve workload.

## Live A/B — NEEDS LIVE TEST

Preserve settings, saved proofs and runtime. Verify `ioql --version` and `ioql --check` after each install. Compare the original 0.1.2 default with the 0.1.3 default by installing each release in turn and running the same command, `ioql`, in the same environment. Do not activate old experimental overrides. There are no production performance modes in 0.1.3. No tuning is required.

At startup, 1 minute, just before/after 5 and 10 minutes, and 30 minutes, run the *same 0.1.3 diagnostic* for each condition, from another terminal:

```sh
./scripts/memcheck.sh --tsv > baseline-run1-1min.tsv
./scripts/memcheck.sh --maps > baseline-run1-1min-maps.txt
```

Use unique filenames for each time point. Sum PSS and USS of `frontend` rows, not RSS; separately report `game` rows. Compute CPU seconds from changes in `(UserTicks+SystemTicks)/ClockTicksPerSecond` for unchanged `PID` and `StartTicks`; divide by elapsed wall time for CPU fraction. Compare fault and context-switch counter deltas. Thread context switches only cover readable live threads, so exits may make deltas incomplete. Report missing fields rather than treating them as zero. Record active session memory after warmup, not only immediately after reclaim. Inspect mapping categories, including library names and anonymous segments; smaps cannot resolve individual anonymous allocation owners or all thread stacks. Do not publish diagnostic paths/logs containing personal information.

Optional development tools, on separate diagnostic runs (not the untraced headline runs), can attribute scheduler wakeups, cache misses and syscalls. Use the PIDs identified by memcheck; where permitted:

```sh
perf stat -p HOST_PID -e task-clock,context-switches,cpu-migrations,page-faults,minor-faults,major-faults,cache-misses -- sleep 60
strace -c -f -p HOST_PID -o host-syscalls.txt
```

Stop strace from its terminal after a bounded sample. Tracing can perturb timing; do not change permissions to make it work. A scheduler trace, if supported by the existing system permissions, can measure wakeups. CPU time, context switches and wakeups are different metrics. `perf`/`strace` are optional, not installed by IOQL. A live full startup breakdown requires observing file reads, hash time, dependency checks, loader initialization and session readiness with a trusted measurement setup; physical disk bytes differ from logical input bytes due to cache/readahead.

Use the game's approved frame-time recording/benchmark facilities if available; otherwise record that frame-time data is unavailable. Capture actual frame intervals, not a sampled FPS counter, over a repeatable workload and at least 30 minutes to observe steady state. Use identical tooling for all conditions. Report frame count, total elapsed time, average FPS (frames / seconds), median and P95/P99/P99.9 frame time, 1% and 0.1% lows (1000 / mean of the slowest ceil(1% or 0.1%) frame intervals in ms), and spike count using a predeclared threshold. Report the run-to-run spread. Correlate backend activity and frame-time spikes using a shared time origin in optional diagnostic runs. The 0.1.2 default explicitly trims once after readiness; 0.1.3 does not. Do not modify game binaries, anti-cheat, scheduling or rendering to obtain a favorable result. Compare untraced runs first. Reject a policy that reduces RSS at the cost of sustained faults, swapping, CPU, PSS, session stability, or repeatable frame-time regressions.

## Installation and rollback

Close active sessions. Extract the candidate, `make -j2 && make test`, then `./install.sh` as the normal user. This preserves config, private runtime and proofs. Use `./install.sh --clean` only for deliberate first-run testing after backing up private settings/proofs, and restore the previous data if needed. For rollback, extract the verified 0.1.2 archive and run its normal installer (or build then install). Do not clean away runtime/proofs simply to roll back. Verify the version and `ioql --check`. No game or Steam files are replaced. Test first-run setup separately with a supported Steam build.

Live gates: cached sign-in and ownership; multi-account selection; real verified load and peer completion; first-run/preparation and missing-library fast failure; stable game launch and multiplayer; no second session; settings/check during play; normal and signal-driven group cleanup; backend failure reporting; memory/CPU/frame-time A/B; hosted release CI and provenance verification. Anti-cheat compatibility remains unestablished.
