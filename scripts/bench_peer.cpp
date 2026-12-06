// SPDX-License-Identifier: MIT
// Harmless offline fixture for the completion protocol's scheduling latency.
#include "peer_result.hpp"
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <vector>
int main(int argc,char** argv){
    using namespace std::chrono;
    if(argc==3)return peer_result::report(std::atoi(argv[2]),0);
    std::vector<double> samples;
    for(int i=0;i<31;++i){
        const auto start=steady_clock::now();
        auto r=peer_result::run("--peer",seconds(2),[]{},[]{return false;});
        assert(r.passed&&r.reaped);
        const auto ms=duration<double,std::milli>(steady_clock::now()-start).count();
        if(i)samples.push_back(ms);
    }
    std::sort(samples.begin(),samples.end());
    std::cout<<"{\"median_ms\":"<<(samples[14]+samples[15])/2<<",\"samples_ms\":[";
    for(std::size_t i=0;i<samples.size();++i)std::cout<<(i?",":"")<<samples[i];
    std::cout<<"]}\n";
}
