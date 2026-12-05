CXX ?= c++
CXXFLAGS ?= -O2
CXXFLAGS += -std=c++17 -Wall -Wextra -Wpedantic
.PHONY: all clean test
all: ioql-native-host
ioql-native-host: src/main.cpp src/peer_result.hpp src/build_profiles.hpp src/compat_elf.hpp
	$(CXX) $(CXXFLAGS) $(LDFLAGS) -o $@ $< -ldl -pthread
test: tests/peer_test.cpp src/peer_result.hpp
	$(CXX) $(CXXFLAGS) $(LDFLAGS) -o peer-test tests/peer_test.cpp -pthread
	./peer-test
clean:
	rm -f ioql-native-host peer-test
