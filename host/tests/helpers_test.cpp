// SPDX-License-Identifier: MIT
#include "../src/account.hpp"
#include "../src/proxy.hpp"
#include "../../src/settings_helpers.hpp"
#include <cassert>
#include <iostream>
#include <string>
int main(){
    using namespace ioql;
    assert(parse_id("76561198000000000")!=0);
    for(auto s:{"", "7656119800000000", "765611980000000000", "76561197960265728", "7656119800000000x", " 76561198000000000", "76561202255233025"})assert(!parse_id(s));
    assert(!individual(0));assert(!individual((2ull<<56)|(1ull<<52)|(1ull<<32)|1));
    auto ids=parse_cached_ids("\t\"76561198000000000\" {\r\n\"76561198000000001\"\n{\n\"76561198000000000\"\n\"76561198000000002\" \"token\"\n");
    assert(ids.size()==2);
    assert(parse_cached_ids(std::string(cached_ids_limit,' ')).empty());
    assert(parse_cached_ids(std::string(cached_ids_limit+1,' ')).empty());
    std::string long_line="\"76561198000000000\" {";long_line.resize(cached_ids_limit,' ');assert(parse_cached_ids(long_line).size()==1);
    auto mask=cpu_mask("0,2-4");assert(CPU_COUNT(&mask)==4&&CPU_ISSET(3,&mask));
    auto empty=cpu_mask("");assert(CPU_COUNT(&empty)==0);
    for(auto s:{"1-0","1,","-1","99999999999999"," 1","1,,2"}){bool rejected=false;try{(void)cpu_mask(s);}catch(const std::runtime_error&){rejected=true;}assert(rejected);}
    assert(parse_nice("-20")==-20&&parse_nice("19")==19);
    for(auto s:{"-21","20"," 1","1x",""}){bool rejected=false;try{(void)parse_nice(s);}catch(const std::runtime_error&){rejected=true;}assert(rejected);}
    unsigned char data[64]{};unsigned char t[]={0xc7,0x44,0x24,0x0c,0x78,0x56,0x34,0x12};unsigned char n[]={0x4c,0x8d,0x05,0xf0,0xff,0xff,0xff};
    std::memcpy(data+4,t,sizeof t);std::memcpy(data+20,n,sizeof n);
    assert(proxy_matches(data,sizeof data,100,104,0x12345678,120,111));
    assert(!proxy_matches(data,26,100,104,0x12345678,120,111));
    assert(!proxy_matches(data,sizeof data,100,104,0x12345679,120,111));
    assert(!proxy_matches(data,sizeof data,100,104,0x12345678,120,112));
    data[20]=0;assert(!proxy_matches(data,sizeof data,100,104,0x12345678,120,111));
    std::cout<<"Account, bounded VDF parser, scheduling and proxy helpers: PASS\n";
}
