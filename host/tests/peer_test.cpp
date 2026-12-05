// SPDX-License-Identifier: MIT
#include "../src/peer_result.hpp"
#include <cstdlib>
#include <iostream>
using namespace std::chrono_literals;
int main(int argc,char** argv){
    if(argc==3){int fd=std::atoi(argv[2]);std::string mode=argv[1];if(mode=="--no-report"){close(fd);return 0;}return peer_result::report(fd,mode=="--pass"?0:1);}
    auto run=[](const char* mode){return peer_result::run(mode,2s,[]{},[]{return false;});};
    auto expect=[](bool ok,const char* name){std::cout<<name<<": "<<(ok?"PASS":"FAIL")<<'\n';if(!ok)std::exit(1);};
    signal(SIGCHLD,SIG_DFL);
    auto normal=run("--pass");expect(normal.passed&&normal.reaped,"Explicit report + normal child exit");
    auto fail=run("--fail");expect(!fail.passed,"Explicit failure rejected");
    auto missing=run("--no-report");expect(!missing.passed,"Exit without completion rejected");
    signal(SIGCHLD,SIG_IGN);
    auto ignored=run("--pass");expect(ignored.passed&&!ignored.reaped&&ignored.wait_error==ECHILD,"Explicit report + automatic child reaping");
    auto ignored_fail=run("--fail");expect(!ignored_fail.passed,"Auto-reaped explicit failure rejected");
    auto ignored_missing=run("--no-report");expect(!ignored_missing.passed,"Auto-reaped missing report rejected");
    signal(SIGCHLD,SIG_DFL);
}
