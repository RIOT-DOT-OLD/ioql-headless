// SPDX-License-Identifier: MIT
#pragma once
#include "../host/src/proc_maps.hpp"
#include <cstdlib>
#include <fstream>
#include <filesystem>
#include <iostream>
#include <malloc.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <vector>
#include <utility>
#ifndef MADV_PAGEOUT
#define MADV_PAGEOUT 21
#endif
namespace ioql::memory {
struct Stats {long long rss=-1,pss=-1,anonymous=-1;};
inline Stats stats(){
    Stats s;std::ifstream f("/proc/self/smaps_rollup");std::string line;
    while(std::getline(f,line)){
        long long value=0;
        if(std::sscanf(line.c_str(),"Rss: %lld kB",&value)==1)s.rss=value;
        else if(std::sscanf(line.c_str(),"Pss: %lld kB",&value)==1)s.pss=value;
        else if(std::sscanf(line.c_str(),"Anonymous: %lld kB",&value)==1)s.anonymous=value;
    }
    return s;
}
inline bool flag(const char* name){const char* v=getenv(name);return v&&std::string_view(v)=="1";}
enum class Policy {none,heap,startup_file};
inline Policy policy(){
    if(flag("IOQL_NO_TRIM"))return Policy::none;
    const char* v=getenv("IOQL_TRIM_POLICY");
    // Heap only unless explicitly opted into the experimental file policy.
    return v&&std::string_view(v)=="startup-file"?Policy::startup_file:Policy::heap;
}
inline std::string canonical_or_empty(const std::string& path){
    if(path.empty())return {};
    std::error_code ec;auto p=std::filesystem::canonical(path,ec);return ec?std::string{}:p.string();
}
// Historical 0.1.2 policy: development fixtures only. Never linked into the host.
// smaps is a heuristic, not exclusive access or a reliable working-set oracle.
// Missing accounting fails closed; reference-bit clearing is fixture-only.
struct ColdMapping {
    Mapping map;
    long long referenced=-1,private_dirty=-1,shared_dirty=-1,anonymous=-1,swap=-1;
    bool clean_cold() const {return referenced==0&&private_dirty==0&&shared_dirty==0&&anonymous==0&&swap==0;}
    void field(const std::string& line){
        long long value=0;
        if(std::sscanf(line.c_str(),"Referenced: %lld kB",&value)==1)referenced=value;
        else if(std::sscanf(line.c_str(),"Private_Dirty: %lld kB",&value)==1)private_dirty=value;
        else if(std::sscanf(line.c_str(),"Shared_Dirty: %lld kB",&value)==1)shared_dirty=value;
        else if(std::sscanf(line.c_str(),"Anonymous: %lld kB",&value)==1)anonymous=value;
        else if(std::sscanf(line.c_str(),"Swap: %lld kB",&value)==1)swap=value;
    }
};
inline bool eligible(const ColdMapping& m,const std::string& root,const std::string& runtime){
    return m.clean_cold()&&m.map.inode&&(m.map.perms=="r--p"||m.map.perms=="r--s")&&
        (below(m.map.path,root)||below(m.map.path,runtime));
}
inline bool same_mapping(const Mapping& a,const Mapping& b){
    return a.start==b.start&&a.end==b.end&&a.offset==b.offset&&a.inode==b.inode&&
        a.major==b.major&&a.minor==b.minor&&a.perms==b.perms&&a.path==b.path;
}
inline std::vector<ColdMapping> candidates(std::istream& smaps,const std::string& root,const std::string& runtime){
    std::vector<ColdMapping> selected;ColdMapping current;std::string line;
    auto finish=[&]{if(eligible(current,root,runtime))selected.push_back(std::move(current));};
    while(std::getline(smaps,line)){
        Mapping m;
        if(parse_mapping(line,m)){finish();current=ColdMapping{};current.map=std::move(m);}
        else current.field(line);
    }
    if(smaps.bad())return {};
    finish();return selected;
}
inline bool still_file(const Mapping& m){
    struct stat st{};
    return stat(m.path.c_str(),&st)==0&&S_ISREG(st.st_mode)&&
        static_cast<unsigned long long>(st.st_ino)==m.inode&&major(st.st_dev)==m.major&&minor(st.st_dev)==m.minor;
}
inline bool still_cold(const ColdMapping& candidate,const std::string& root,const std::string& runtime){
    std::ifstream smaps("/proc/self/smaps");std::string line;ColdMapping current;bool found=false;
    // A fresh accounting snapshot avoids advising a mapping that visibly
    // changed since discovery. A concurrent remap can still race the advice.
    while(std::getline(smaps,line)){
        Mapping m;if(parse_mapping(line,m)){
            if(found)break;
            if(same_mapping(m,candidate.map)){current.map=std::move(m);found=true;}
        }else if(found)current.field(line);
    }
    return found&&!smaps.bad()&&eligible(current,root,runtime)&&still_file(current.map);
}
// Only explicit opt-in uses file advice, once at startup. Never advise an
// executable mapping, writable/dirty/COW/anonymous mapping, or unknown file.
// Even two snapshots cannot prevent concurrent Valve remaps/accesses. The
// kernel preserves contents; unsupported/failed advice is best effort.
// This historical experiment is not part of the production executable.
using PageAdvice=int(*)(void*,std::size_t,int);
inline void release_idle_pages(const std::string& root,const std::string& runtime,PageAdvice advise=madvise){
    const auto selected=policy();if(selected==Policy::none)return;
    const bool debug=flag("IOQL_DEBUG_MEM");Stats before;
    try{
        if(debug)before=stats();
        malloc_trim(0);
        if(selected==Policy::startup_file){
            std::ifstream smaps("/proc/self/smaps");
            for(const auto& c:candidates(smaps,root,runtime)){
                if(!still_cold(c,root,runtime))continue;
                (void)advise(reinterpret_cast<void*>(static_cast<std::uintptr_t>(c.map.start)),static_cast<std::size_t>(c.map.end-c.map.start),MADV_PAGEOUT);
            }
        }
        if(debug){
            auto after=stats();
            std::cout<<"Idle trim: Rss "<<before.rss<<" kB -> "<<after.rss<<" kB, Pss "<<after.pss<<" kB, Anonymous "<<after.anonymous<<" kB\n";
        }
    }catch(const std::exception&){if(debug)std::cout<<"Idle trim: memory accounting or page advice unavailable\n";}
}
}
