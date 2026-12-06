// SPDX-License-Identifier: MIT
// Development-only, synthetic memory-policy fixture. No Steam code or data.
#ifdef IOQL_BENCH_BASELINE
#include "memory.hpp"
#else
#include "memory_benchmark.hpp"
#endif
#include <cassert>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sys/resource.h>
#include <sys/mman.h>
#include <fcntl.h>
#include <unistd.h>
#include <vector>
using namespace std::chrono;
namespace fs=std::filesystem;
struct Region {
    int fd=-1;unsigned char* p=nullptr;std::size_t bytes=0;
    Region(const fs::path& path,std::size_t mb,int prot,int flags):bytes(mb*1024*1024){
        fd=open(path.c_str(),O_RDWR|O_CREAT|O_EXCL|O_CLOEXEC,0600);assert(fd>=0);
        std::vector<unsigned char> data(65536,0x5a);
        for(std::size_t off=0;off<bytes;off+=data.size())assert(write(fd,data.data(),data.size())==static_cast<ssize_t>(data.size()));
        assert(fsync(fd)==0);
        void* m=mmap(nullptr,bytes,prot,flags,fd,0);assert(m!=MAP_FAILED);p=static_cast<unsigned char*>(m);
    }
    ~Region(){munmap(p,bytes);close(fd);}
    void touch() const {volatile unsigned sum=0;for(std::size_t off=0;off<bytes;off+=4096)sum+=p[off];assert(sum>0);}
};
static void phase(const char* name,double ms){
    struct rusage r{};getrusage(RUSAGE_SELF,&r);
    auto s=ioql::memory::stats();
    std::cout<<"{\"phase\":\""<<name<<"\",\"ms\":"<<ms<<",\"rss_kb\":"<<s.rss<<",\"pss_kb\":"<<s.pss<<",\"anonymous_kb\":"<<s.anonymous<<",\"minor_faults\":"<<r.ru_minflt<<",\"major_faults\":"<<r.ru_majflt<<"}\n";
}
template<class F> static double timed(F f){const auto t=steady_clock::now();f();return duration<double,std::milli>(steady_clock::now()-t).count();}
int main(int argc,char** argv){
    assert(argc==3);std::string mode=argv[1];fs::path root=argv[2];
    fs::create_directories(root);
    Region cold(root/"cold data.so",32,PROT_READ,MAP_SHARED),hot(root/"hot data.so",16,PROT_READ,MAP_SHARED),exec(root/"executable.so",8,PROT_READ|PROT_EXEC,MAP_PRIVATE),rw(root/"writable.so",4,PROT_READ|PROT_WRITE,MAP_SHARED),cow(root/"COW data.so",4,PROT_READ|PROT_WRITE,MAP_PRIVATE);
    cold.touch();hot.touch();exec.touch();rw.touch();cow.touch();rw.p[0]=1;cow.p[0]=2;assert(mprotect(cow.p,cow.bytes,PROT_READ)==0);
    // Simulate known-cold versus hot pages in this synthetic process only.
    std::ofstream refs("/proc/self/clear_refs");if(refs){refs<<"1\n";refs.close();}
    const bool cleared=bool(refs);hot.touch();exec.touch();
    std::cout<<"{\"mode\":\""<<mode<<"\",\"synthetic_refs_cleared\":"<<(cleared?"true":"false")<<"}\n";
    unsetenv("IOQL_NO_TRIM");unsetenv("IOQL_DEBUG_MEM");unsetenv("IOQL_TRIM_POLICY");
    auto trim=[&]{
        if(mode=="none")return;
        if(mode=="heap"){malloc_trim(0);return;}
        setenv("IOQL_TRIM_POLICY","startup-file",1);
        ioql::memory::release_idle_pages(root.string(),"");
    };
    phase("before",0);const auto trim_ms=timed(trim);phase("after_trim",trim_ms);
    const auto access=timed([&]{hot.touch();exec.touch();});phase("first_hot_access",access);
    if(mode=="periodic"){
        // Model a second advice cycle while hot pages are in use, without
        // waiting five minutes. This is not a real game-frame benchmark.
        phase("second_before",0);const auto again=timed(trim);phase("second_trim",again);
        const auto more=timed([&]{hot.touch();exec.touch();});phase("second_hot_access",more);
    }
    const auto cold_ms=timed([&]{cold.touch();});phase("cold_refault",cold_ms);
    assert(rw.p[0]==1&&cow.p[0]==2&&hot.p[0]==0x5a&&exec.p[0]==0x5a&&cold.p[0]==0x5a);
}
