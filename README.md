# IOQL Headless

A lightweight native Steam frontend for ioQuakeLive on Linux x86-64. IOQL runs the locally installed Valve client libraries without starting the Steam desktop client or SteamWebHelper.

- Cached Steam sign-in and automatic session management.
- Independent, persistent CPU affinity and niceness settings.
- Native Vulkan game launch. No external server browser or background updater.
- Optional Conty library import for minimal Linux installations.

## Requirements

- Linux x86-64, glibc, libstdc++, POSIX threads, shell and GNU coreutils. See the release's ABI requirements for precompiled binaries.
- An existing Steam installation with a saved sign-in for one account that owns Quake Live.
- [ioQuakeLive (Splicho)](https://github.com/Splicho/ioquakelive) with its game assets.
- A supported Steam library build; see [compatibility](docs/COMPATIBILITY.md).

## Install

Close Steam, IOQL and ioQuakeLive before installation.

### Binary release

```sh
tar -xzf ioql-headless-0.1-linux-x86_64.tar.gz
cd ioql-headless-0.1-linux-x86_64
./install.sh
```

### Build from source

GCC or Clang with C++17 support and GNU Make are required. Python 3 is used for tests only.

```sh
make -j2
make test
./install.sh
```

The installer replaces older IOQL executables and installs `ioql` in `/usr/local/bin` and the host in `/usr/local/libexec/ioql-native-host`. It uses `doas` or `sudo` if necessary. Settings and runtime libraries are retained by default.

For a fresh setup, run `./install.sh --clean` as the normal user. This removes previous IOQL settings, logs, private runtime and compatibility proofs. Steam, ioQuakeLive, Conty and source directories are not removed. If the installed Steam build relies on an existing equivalence proof, retain that proof by using the normal installer instead.

## Usage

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
| Game CPU affinity | Inherit |
| Game niceness | 0 |
| Backend CPU affinity | Inherit |
| Backend niceness | 0 |

Use Up/Down to select, Enter to edit, Ctrl+U to clear, S to save and Esc to cancel. First-run save prepares the runtime and launches the game. Subsequent launches can run directly from dmenu without a terminal. Negative nice values require scheduling permission.

### Dependencies

Most native Steam installations can use their system libraries directly. If `ioql --check` reports missing libraries, install the corresponding distribution packages or configure a trusted Conty executable in settings. On minimal systems, for example, enter `~/conty_lite.sh` and run `ioql --prepare`. IOQL imports supported missing libraries into `~/.local/share/ioql-headless/runtime`. Conty is not used during gameplay.

Run `ioql --prepare` before updating Steam. New Steam builds that change the loaded ELF image require a compatible IOQL release.

## Files

| Path | Purpose |
|---|---|
| `~/.config/ioql-headless/config` | Settings |
| `~/.cache/ioql-headless/` | Session logs |
| `~/.local/share/ioql-headless/` | Optional private runtime and compatibility proofs |

XDG directory overrides are supported. To remove installed program files, use `sudo make uninstall` from the source tree or remove the installed `ioql` and `ioql-native-host` files.

## License

MIT. Valve binaries and game assets are not included.
