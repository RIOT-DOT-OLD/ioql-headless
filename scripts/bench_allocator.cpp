// SPDX-License-Identifier: MIT
// Development-only: compare glibc policies on a fixed synthetic workload.
#include <algorithm>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <malloc.h>
#include <mutex>
#include <string>
#include <string_view>
#include <sys/resource.h>
#include <thread>
#include <vector>
using namespace std::chrono;
static void stats(const char* label){
    std::ifstream f("/proc/self/smaps_rollup");std::string line;
    long long rss=-1,pss=-1,anon=-1;
    while(std::getline(f,line)){
        long long n=0;if(std::sscanf(line.c_str(),"Rss: %lld kB",&n)==1)rss=n;
        else if(std::sscanf(line.c_str(),"Pss: %lld kB",&n)==1)pss=n;
        else if(std::sscanf(line.c_str(),"Anonymous: %lld kB",&n)==1)anon=n;
    }
    FILE* xml=tmpfile();assert(xml);assert(malloc_info(0,xml)==0);rewind(xml);unsigned arenas=0;char b[4096];
    while(fgets(b,sizeof b,xml))if(std::string_view(b).find("<heap nr=")!=std::string_view::npos)++arenas;
    fclose(xml);
    std::cout<<"{\"phase\":\""<<label<<"\",\"rss_kb\":"<<rss<<",\"pss_kb\":"<<pss<<",\"anonymous_kb\":"<<anon<<",\"arenas\":"<<arenas<<"}\n";
}
static double cpu_ms(){struct rusage r{};getrusage(RUSAGE_SELF,&r);return (r.ru_utime.tv_sec+r.ru_stime.tv_sec)*1000.0+(r.ru_utime.tv_usec+r.ru_stime.tv_usec)/1000.0;}
int main(){
    constexpr unsigned threads=8,batch=128,rounds=100;
    std::mutex m;std::condition_variable cv;unsigned ready=0,finished=0;bool start=false,exit=false;
    std::vector<std::vector<double>> durations(threads);std::vector<std::thread> workers;workers.reserve(threads);
    for(unsigned tid=0;tid<threads;++tid){workers.emplace_back([&,tid]{
        auto& samples=durations[tid];samples.reserve(rounds);{std::unique_lock<std::mutex> lock(m);++ready;cv.notify_all();cv.wait(lock,[&]{return start;});}
        std::vector<void*> live;live.reserve(batch);unsigned seed=0x9e3779b9u+tid;
        for(unsigned round=0;round<rounds;++round){
            const auto begin=steady_clock::now();
            for(unsigned i=0;i<batch;++i){
                seed=seed*1664525u+1013904223u;
                const std::size_t size=i%4==0?32+seed%1024:4096+seed%65536;
                auto* p=static_cast<volatile unsigned char*>(malloc(size));assert(p);
                for(std::size_t off=0;off<size;off+=4096)p[off]=static_cast<unsigned char>(tid+round);
                live.push_back(const_cast<unsigned char*>(p));
            }
            // Deterministic shuffled release order and mixed size classes.
            std::rotate(live.begin(),live.begin()+(seed%batch),live.end());
            for(void* p:live)free(p);
            live.clear();samples.push_back(duration<double,std::micro>(steady_clock::now()-begin).count());
        }
        {std::unique_lock<std::mutex> lock(m);++finished;cv.notify_all();cv.wait(lock,[&]{return exit;});}
    });}
    std::unique_lock<std::mutex> lock(m);cv.wait(lock,[&]{return ready==threads;});
    const auto begin=steady_clock::now();const auto cpu_begin=cpu_ms();start=true;cv.notify_all();cv.wait(lock,[&]{return finished==threads;});
    const double wall=duration<double,std::milli>(steady_clock::now()-begin).count(),cpu=cpu_ms()-cpu_begin;
    std::vector<double> all;for(auto& d:durations)all.insert(all.end(),d.begin(),d.end());std::sort(all.begin(),all.end());
    std::cout<<"{\"phase\":\"workload\",\"wall_ms\":"<<wall<<",\"cpu_ms\":"<<cpu<<",\"batch_p50_us\":"<<all[all.size()/2]<<",\"batch_p99_us\":"<<all[(all.size()-1)*99/100]<<"}\n";
    stats("freed_threads_alive");const auto trim=steady_clock::now();malloc_trim(0);
    std::cout<<"{\"phase\":\"trim\",\"ms\":"<<duration<double,std::milli>(steady_clock::now()-trim).count()<<"}\n";
    stats("trimmed_threads_alive");exit=true;cv.notify_all();lock.unlock();for(auto& t:workers)t.join();
}
