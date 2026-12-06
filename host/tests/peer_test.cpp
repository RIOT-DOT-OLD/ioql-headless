// SPDX-License-Identifier: MIT
#ifdef IOQL_TEST_NO_PIDFD
// Compile the same implementation against its pre-pidfd fallback path.
#include <sys/syscall.h>
#undef SYS_pidfd_open
#undef SYS_pidfd_send_signal
#endif
#include "../src/peer_result.hpp"
#include <cstdlib>
#include <iostream>
using namespace std::chrono_literals;
int main(int argc,char** argv){
    if(argc==3){
        int fd=std::atoi(argv[2]);std::string mode=argv[1];
        if(mode=="--no-report"){close(fd);return 0;}
        if(mode=="--duplicate"){if(write(fd,"PP",2)!=2)return 3;close(fd);return 0;}
        if(mode=="--invalid"){if(write(fd,"X",1)!=1)return 3;close(fd);return 0;}
        if(mode=="--late-fail"){(void)peer_result::report(fd,0);return 7;}
        if(mode=="--early-report"){(void)peer_result::report(fd,0);std::this_thread::sleep_for(150ms);return 0;}
        return peer_result::report(fd,mode=="--pass"?0:1);
    }
    auto run=[](const char* mode){return peer_result::run(mode,2s,[]{},[]{return false;});};
    auto expect=[](bool ok,const char* name){std::cout<<name<<": "<<(ok?"PASS":"FAIL")<<'\n';if(!ok)std::exit(1);};
    signal(SIGCHLD,SIG_DFL);
    auto normal=run("--pass");expect(normal.passed&&normal.reaped,"Explicit report + normal child exit");
    auto fail=run("--fail");expect(!fail.passed,"Explicit failure rejected");
    auto missing=run("--no-report");expect(!missing.passed,"Exit without completion rejected");
    expect(!run("--duplicate").passed,"Duplicate completion rejected");
    expect(!run("--invalid").passed,"Invalid completion rejected");
    expect(!run("--late-fail").passed,"Successful record followed by nonzero exit rejected");
    unsigned pumps=0;auto start=std::chrono::steady_clock::now();
    auto early=peer_result::run("--early-report",2s,[&]{++pumps;},[]{return false;});
    expect(early.passed&&early.reaped&&std::chrono::steady_clock::now()-start>=150ms&&pumps<40,
           "Early EOF waits for real completion without spinning");
    signal(SIGCHLD,SIG_IGN);
    auto ignored=run("--pass");expect(ignored.passed&&!ignored.reaped&&ignored.wait_error==ECHILD,"Explicit report + automatic child reaping");
    auto ignored_fail=run("--fail");expect(!ignored_fail.passed,"Auto-reaped explicit failure rejected");
    auto ignored_missing=run("--no-report");expect(!ignored_missing.passed,"Auto-reaped missing report rejected");
    signal(SIGCHLD,SIG_DFL);
}
