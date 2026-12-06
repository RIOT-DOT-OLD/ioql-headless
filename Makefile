CXX ?= c++
CXXFLAGS ?= -Os
CXXFLAGS += -std=c++17 -Wall -Wextra -Wpedantic -ffunction-sections -fdata-sections
LDFLAGS += -Wl,--gc-sections
PREFIX ?= /usr/local
.PHONY: all host clean install uninstall test asan fuzz
all: ioql-headless host
ioql-headless: src/main.cpp src/settings_helpers.hpp src/session_signals.hpp host/src/account.hpp host/src/file.hpp VERSION
	$(CXX) $(CPPFLAGS) -DIOQL_VERSION='"$(shell cat VERSION)"' $(CXXFLAGS) $(LDFLAGS) -o $@ $< -pthread
host:
	$(MAKE) -C host
install: all
	DESTDIR="$(DESTDIR)" PREFIX="$(PREFIX)" ./install.sh --files-only
uninstall:
	rm -f "$(DESTDIR)$(PREFIX)/bin/ioql-headless" "$(DESTDIR)$(PREFIX)/bin/ioql-session" "$(DESTDIR)$(PREFIX)/bin/ioql" "$(DESTDIR)$(PREFIX)/libexec/ioql-native-host/ioql-native-host" "$(DESTDIR)$(PREFIX)/libexec/ioql-native-host/run.sh"
test: all
	$(MAKE) -C host test
	$(CXX) $(CXXFLAGS) $(LDFLAGS) -o session-signals-test tests/session_signals_test.cpp
	./session-signals-test
	python3 tests/supervisor_test.py
	python3 tests/preflight_test.py
	python3 tests/production_policy_test.py
	python3 tests/compat_test.py
	python3 tests/report_stream_test.py
	python3 tests/integrity_test.py
	python3 tests/memcheck_test.py
	python3 tests/install_test.py
	python3 tests/clean_install_test.py
	python3 tests/package_test.py
SAN_CXXFLAGS = -O1 -g -std=c++17 -Wall -Wextra -Wpedantic -fsanitize=address,undefined -fno-omit-frame-pointer -fno-sanitize-recover=all -fno-pie
SAN_LDFLAGS = -fsanitize=address,undefined -no-pie
# Non-PIE is for sanitizer builds only, avoiding ASan shadow/ASLR conflicts.
asan:
	$(MAKE) clean
	ASAN_OPTIONS=halt_on_error=1:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 IOQL_TEST_CXXFLAGS='$(SAN_CXXFLAGS) $(SAN_LDFLAGS)' $(MAKE) CXXFLAGS='$(SAN_CXXFLAGS)' LDFLAGS='$(SAN_LDFLAGS)' test
	sha256sum ioql-headless host/ioql-native-host > .asan-build
fuzz:
	@if ! sha256sum -c .asan-build >/dev/null 2>&1; then $(MAKE) asan; fi
	python3 scripts/fuzz_elf.py --iterations 10000
clean:
	rm -f ioql-headless session-signals-test .asan-build fuzz-failure.elf
	$(MAKE) -C host clean
