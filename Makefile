CXX ?= c++
CXXFLAGS ?= -Os
CXXFLAGS += -std=c++17 -Wall -Wextra -Wpedantic
PREFIX ?= /usr/local
.PHONY: all host clean install uninstall test
all: ioql-headless host
ioql-headless: src/main.cpp
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) $(LDFLAGS) -o $@ $< -pthread
host:
	$(MAKE) -C host
install: all
	DESTDIR="$(DESTDIR)" PREFIX="$(PREFIX)" ./install.sh --files-only
uninstall:
	rm -f "$(DESTDIR)$(PREFIX)/bin/ioql-headless" "$(DESTDIR)$(PREFIX)/bin/ioql-session" "$(DESTDIR)$(PREFIX)/bin/ioql" "$(DESTDIR)$(PREFIX)/libexec/ioql-native-host/ioql-native-host" "$(DESTDIR)$(PREFIX)/libexec/ioql-native-host/run.sh"
test: all
	$(MAKE) -C host test
	python3 tests/supervisor_test.py
	python3 tests/preflight_test.py
	python3 tests/compat_test.py
	python3 tests/install_test.py
	python3 tests/clean_install_test.py
clean:
	rm -f ioql-headless
	$(MAKE) -C host clean
