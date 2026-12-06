# Changelog

## 0.1.3

- Use one production configuration: natural kernel/glibc memory management, two default host allocator arenas, normal thread caches and no explicit heap trim or file pageout. Remove IOQL-specific optimization switches; keep historical experiments in development fixtures only.
- Wake on IPC peer completion and exit events with a bounded fallback on older kernels; retain the existing completion record, EOF, status and callback guarantees.
- Replace clean shutdown polling with signal-driven child waiting; detect an exited host leader even if a descendant retains its readiness pipe. Keep bounded group cleanup and the 105-second startup deadline.
- Hash both pinned files in each shell verification pass using one checksum subprocess; retain both passes and independent host/peer verification. Reject failed or malformed checksum output.
- Retain the portable build configuration, blocking supervisor, 250 ms callback cadence, persistent settings, and existing trust anchors.
- Add plain-launch allocator isolation, readiness, shutdown, peer fallback and production policy regressions. Include reproducible offline performance comparisons. Real Steam and gameplay validation remain outstanding.

## 0.1.2

- Close the launcher signal-before-blocking-wait race without adding a timer, thread, or event descriptor; retain process-group supervision and the readiness deadline.
- Release library-verification descriptors when initialization checks finish. No changes to the trust anchors, private ABI checks, independent peer verification or authentication.
- Replace recurring file pageout with a single heap trim after readiness. Add an experimental startup-only conservative file policy; keep the trim opt-out and logging. Default RSS may be higher than 0.1.1.
- Retain two allocator arenas and the 128 KiB trim threshold; add host-only overrides for controlled experiments.
- Consolidate shell dependency parsing and stream static ELF interface-name inspection using a bounded buffer.
- Expand on-demand procfs process-tree and mapping accounting, including PSS/USS, CPU, fault and thread counters, and provide offline benchmarking tools.
- Keep the portable size-optimized launcher and speed-optimized host, with function/data sections and linker garbage collection; no static runtime linking or mandatory new dependencies.
- Extend lifecycle, memory, startup integrity and diagnostic tests. Real Steam-session and gameplay measurements remain outstanding.

## 0.1.1

- Restrict Conty to explicit preparation and first-run preparation; fixed 105-second readiness timeout.
- Add SteamID64 and renderer settings, malformed-config recovery and consistent XDG host lock location.
- Shut down host/game process groups with bounded TERM/KILL escalation.
- Independently verify pinned ELF descriptors and equivalent-image proofs before loading; check the mapped object identity and use the verified absolute service path.
- Report pinned/unpinned dependency inventory and the informational libvideo digest.
- Cap allocator arenas by default, add opt-out idle page reclaim and memory accounting tooling.
- Embed VERSION, normalize archive metadata, add pinned release provenance actions and sanitizer/fuzz tests.
- Real Valve-session validation of this release remains outstanding.

## 0.1

- Native Linux x86-64 launcher and Steam library host.
- Monochrome setup with persistent scheduling and installation paths.
- Optional Conty dependency importer.
- Exact-build and equivalent-ELF compatibility checks.
- Source and binary installers with legacy file cleanup.
