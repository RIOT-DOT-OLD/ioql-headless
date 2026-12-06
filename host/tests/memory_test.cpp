// SPDX-License-Identifier: MIT
#include "../../scripts/memory_benchmark.hpp"
#include "../src/inventory.hpp"
#include "../src/account.hpp"
#include <cassert>
#include <chrono>
#include <filesystem>
#include <sstream>
#include <sys/wait.h>
#include <thread>
using namespace ioql;
namespace fs=std::filesystem;
struct Temp {
    std::string path;
    Temp(){char t[]="/tmp/ioql memory-XXXXXX";auto p=mkdtemp(t);assert(p);path=p;}
    ~Temp(){std::error_code ec;fs::remove_all(path,ec);}
};
static std::vector<std::uintptr_t> advice_addresses;
static int record_advice(void* addr,std::size_t n,int kind){
    assert(kind==MADV_PAGEOUT&&n>0);advice_addresses.push_back(reinterpret_cast<std::uintptr_t>(addr));return madvise(addr,n,kind);
}
static int unsupported_advice(void* addr,std::size_t n,int kind){
    assert(kind==MADV_PAGEOUT&&n>0);advice_addresses.push_back(reinterpret_cast<std::uintptr_t>(addr));errno=EINVAL;return -1;
}
static long long mapping_rss(const std::string& path){
    std::ifstream f("/proc/self/smaps");std::string line;bool current=false;long long result=0;
    while(std::getline(f,line)){
        Mapping m;if(parse_mapping(line,m)){current=m.path==path;continue;}
        long long n=0;if(current&&std::sscanf(line.c_str(),"Rss: %lld kB",&n)==1)result+=n;
    }
    return result;
}
int main(){
    Temp t;auto root=t.path+"/Steam root",runtime=t.path+"/runtime space",other=root+"-other";
    fs::create_directories(root);fs::create_directories(runtime);fs::create_directories(other);
    const size_t length=60*1024*1024,small=4*1024*1024;
    auto make_file=[](const std::string& path,size_t bytes){
        File f(open(path.c_str(),O_RDWR|O_CREAT|O_EXCL|O_CLOEXEC,0600));
        std::string buf(65536,'x');size_t done=0;
        while(done<bytes){auto n=std::min(bytes-done,buf.size());auto w=write(f.fd,buf.data(),n);assert(w==static_cast<ssize_t>(n));done+=n;}
        assert(fsync(f.fd)==0);return f;
    };
    auto ro_path=root+"/steamclient.so",rw_path=runtime+"/writable.so",outside_path=other+"/outside.so",runtime_path=runtime+"/read only.so";
    auto ro=make_file(ro_path,length),rw=make_file(rw_path,small),outside=make_file(outside_path,small),rt=make_file(runtime_path,small);
    auto map=[](int fd,size_t n,int prot){void* p=mmap(nullptr,n,prot,MAP_SHARED,fd,0);assert(p!=MAP_FAILED);return static_cast<unsigned char*>(p);};
    auto* r=map(ro.fd,length,PROT_READ),*w=map(rw.fd,small,PROT_READ|PROT_WRITE),*o=map(outside.fd,small,PROT_READ),*q=map(rt.fd,small,PROT_READ);
    auto touch=[](const unsigned char* p,size_t n){volatile unsigned sum=0;for(size_t i=0;i<n;i+=4096)sum+=p[i];assert(sum>0);};
    touch(r,length);touch(w,small);touch(o,small);touch(q,small);w[0]='y';
    // Age the synthetic clean mapping without dropping its resident PTEs.
    const auto r0=mapping_rss(ro_path),w0=mapping_rss(rw_path),o0=mapping_rss(outside_path),q0=mapping_rss(runtime_path);
    assert(r0>=50*1024&&w0>=3*1024&&o0>=3*1024&&q0>=3*1024);
    auto objects=inventory::mapped_objects("/proc/self/maps",root,runtime);
    assert(objects.count(ro_path)&&objects.count(rw_path)&&objects.count(runtime_path)&&!objects.count(outside_path));
    // Read-only active host snapshot via an actual locked PID record.
    setenv("HOME",t.path.c_str(),1);setenv("XDG_CACHE_HOME",(t.path+"/cache").c_str(),1);
    auto dir=inventory::cache_dir();fs::create_directories(dir);chmod(dir.c_str(),0700);
    auto lock_path=dir/"host.lock";File lock(open(lock_path.c_str(),O_RDWR|O_CREAT|O_CLOEXEC|O_NOFOLLOW,0600));
    assert(flock(lock.fd,LOCK_EX|LOCK_NB)==0);inventory::record_pid(lock.fd);
    std::set<std::string> observed;assert(inventory::live_objects(root,runtime,observed)&&observed.count(ro_path));
    assert(flock(lock.fd,LOCK_UN)==0);assert(!inventory::live_objects(root,runtime,observed));
    // Actual 1 MiB VDF file, including a long single line and cap enforcement.
    auto vdf=t.path+"/loginusers.vdf";
    std::string long_line="\"76561198000000000\" {";long_line.resize(cached_ids_limit,' ');
    {std::ofstream f(vdf);f<<long_line;}assert(cached_ids_from_file(vdf).size()==1);
    {std::ofstream f(vdf,std::ios::app);f<<' ';}assert(cached_ids_from_file(vdf).empty());
    // Historical 0.1.2 development policy is heap-only. Its experimental branch only considers clean,
    // unreferenced non-executable file-backed mappings. Exercise both policies.
    unsetenv("IOQL_NO_TRIM");unsetenv("IOQL_TRIM_POLICY");unsetenv("IOQL_DEBUG_MEM");
    assert(memory::policy()==memory::Policy::heap);
    memory::release_idle_pages(root,runtime,record_advice);
    assert(advice_addresses.empty());
    memory::ColdMapping candidate;assert(parse_mapping("1000-2000 r--p 00000000 08:02 1 /Steam root/clean.so",candidate.map));
    assert(!memory::eligible(candidate,"/Steam root","")); // unavailable fields
    for(auto field:{"Referenced: 0 kB","Private_Dirty: 0 kB","Shared_Dirty: 0 kB","Anonymous: 0 kB","Swap: 0 kB"})candidate.field(field);
    assert(memory::eligible(candidate,"/Steam root",""));
    candidate.map.perms="r-xp";assert(!memory::eligible(candidate,"/Steam root",""));
    candidate.map.perms="rw-p";assert(!memory::eligible(candidate,"/Steam root",""));
    candidate.map.perms="r--p";candidate.referenced=4;assert(!memory::eligible(candidate,"/Steam root",""));
    candidate.referenced=0;candidate.anonymous=4;assert(!memory::eligible(candidate,"/Steam root",""));
    candidate.anonymous=0;candidate.private_dirty=4;assert(!memory::eligible(candidate,"/Steam root",""));
    candidate.private_dirty=0;candidate.shared_dirty=4;assert(!memory::eligible(candidate,"/Steam root",""));
    candidate.shared_dirty=0;candidate.swap=4;assert(!memory::eligible(candidate,"/Steam root",""));
    candidate.swap=0;auto changed=candidate.map;changed.inode++;assert(!memory::same_mapping(candidate.map,changed));
    changed=candidate.map;changed.perms="rw-p";assert(!memory::same_mapping(candidate.map,changed));
    assert(!memory::still_file(candidate.map));
    // Only this synthetic process clears its reference bits to model cold data.
    // The kernel need not reclaim a specified number of pages.
    {std::ofstream f("/proc/self/clear_refs");if(f)f<<"1\n";}
    setenv("IOQL_TRIM_POLICY","startup-file",1);
    assert(memory::policy()==memory::Policy::startup_file);
    // The disabled path must not page out or log.
    setenv("IOQL_NO_TRIM","1",1);setenv("IOQL_DEBUG_MEM","1",1);
    std::ostringstream log;auto* saved=std::cout.rdbuf(log.rdbuf());
    memory::release_idle_pages(root,runtime,record_advice);assert(log.str().empty()&&advice_addresses.empty());
    unsetenv("IOQL_NO_TRIM");
    const auto before=memory::stats();
    // EINVAL models a kernel without PAGEOUT. The policy must stay best effort.
    memory::release_idle_pages(root,runtime,unsupported_advice);
    assert(r[0]=='x'&&q[0]=='x'&&w[0]=='y');
    // Re-age just the synthetic fixture after testing fallback. No clear_refs
    // writes occur in the production implementation.
    {std::ofstream f("/proc/self/clear_refs");if(f)f<<"1\n";}
    advice_addresses.clear();log.str("");
    memory::release_idle_pages(root,runtime,record_advice);
    for(auto address:advice_addresses){
        assert(address==reinterpret_cast<std::uintptr_t>(r)||address==reinterpret_cast<std::uintptr_t>(q));
    }
    std::cout.rdbuf(saved);
    const auto after=memory::stats();
    const auto r1=mapping_rss(ro_path),q1=mapping_rss(runtime_path);
    std::cout<<"Synthetic idle mapping Rss: "<<r0<<" -> "<<r1<<" kB; runtime: "<<q0<<" -> "<<q1<<" kB\n";
    std::cout<<"Process Rss: "<<before.rss<<" -> "<<after.rss<<" kB; Pss: "<<before.pss<<" -> "<<after.pss<<" kB\n";
    assert(r1<=r0&&q1<=q0); // PAGEOUT is best effort, including unsupported kernels.
    assert(w[0]=='y'&&o[0]=='x'); // exact residency of other mappings is a kernel decision
    const auto logged=log.str();assert(logged.find("Idle trim: Rss ")==0&&std::count(logged.begin(),logged.end(),'\n')==1);
    touch(r,length);touch(q,small);assert(r[0]=='x'&&q[small-1]=='x');
    unsetenv("IOQL_DEBUG_MEM");log.str("");saved=std::cout.rdbuf(log.rdbuf());memory::release_idle_pages(root,runtime);std::cout.rdbuf(saved);assert(log.str().empty());
    // An observed file candidate cannot authorize a changed mapping.
    {std::ofstream f("/proc/self/clear_refs");if(f)f<<"1\n";}
    {std::ifstream f("/proc/self/smaps");auto selected=memory::candidates(f,root,runtime);
        for(const auto& c:selected)if(c.map.path==ro_path){
            assert(mprotect(r,length,PROT_READ|PROT_WRITE)==0);
            assert(!memory::still_cold(c,root,runtime));
            assert(mprotect(r,length,PROT_READ)==0);
            fs::rename(ro_path,ro_path+".old");fs::copy_file(ro_path+".old",ro_path);
            assert(!memory::still_file(c.map));
            fs::remove(ro_path);fs::rename(ro_path+".old",ro_path);break;
        }
    }
    assert(munmap(r,length)==0&&munmap(w,small)==0&&munmap(o,small)==0&&munmap(q,small)==0);
    std::cout<<"Startup-only trim policy, refault, cold/dirty/exec eligibility, writable/outside mapping protection, read-only inventory and bounded VDF file: PASS\n";
}
