// SPDX-License-Identifier: MIT
#include "../src/session_signals.hpp"
#include <cassert>
#include <sys/wait.h>
#include <iostream>
static volatile sig_atomic_t cancelled=0;
static void stop(int){cancelled=1;}
int main(){
    struct sigaction action{};action.sa_handler=stop;sigemptyset(&action.sa_mask);
    assert(sigaction(SIGTERM,&action,nullptr)==0);
    alarm(5); // every race test must finish without periodic polling
    {
        ioql::SessionSignals signals;
        assert(!signals.cancelled());
        // Deliver cancellation in the check-to-wait window.
        assert(kill(getpid(),SIGTERM)==0&&signals.cancelled()&&!cancelled);
        signals.wait_event();assert(cancelled);
    }
    cancelled=0;
    {
        ioql::SessionSignals signals;int pipefd[2];assert(pipe(pipefd)==0);
        assert(!signals.cancelled());assert(kill(getpid(),SIGTERM)==0);
        pollfd fd{pipefd[0],POLLIN,0};timespec timeout{2,0};
        assert(signals.ready(fd,timeout)==-1&&errno==EINTR&&cancelled);
        close(pipefd[0]);close(pipefd[1]);
    }
    for(int i=0;i<32;i++){
        ioql::SessionSignals signals;pid_t pid=fork();assert(pid>=0);
        if(pid==0){signals.restore_child();sigset_t mask{};assert(sigprocmask(SIG_SETMASK,nullptr,&mask)==0&&sigismember(&mask,SIGTERM)==0);_exit(0);}
        siginfo_t info{};
        // SIGCHLD may arrive before this test or exactly before sigsuspend.
        while(true){assert(waitid(P_PID,static_cast<id_t>(pid),&info,WEXITED|WNOWAIT|WNOHANG)==0);if(info.si_pid==pid)break;signals.wait_event();}
        int status=0;assert(waitpid(pid,&status,0)==pid&&WIFEXITED(status)&&WEXITSTATUS(status)==0);
    }
    for(int i=0;i<32;i++){
        ioql::SessionSignals signals;pid_t pid=fork();assert(pid>=0);
        if(pid==0){signals.restore_child();_exit(0);}
        // A SIGCHLD may already be pending, or arrive during the timed wait.
        siginfo_t info{};
        while(true){
            assert(waitid(P_PID,static_cast<id_t>(pid),&info,WEXITED|WNOWAIT|WNOHANG)==0);
            if(info.si_pid==pid)break;
            timespec timeout{1,0};const int result=signals.wait_child(timeout);
            assert(result==SIGCHLD||(result<0&&errno==EINTR));
        }
        int status=0;assert(waitpid(pid,&status,0)==pid&&WIFEXITED(status)&&WEXITSTATUS(status)==0);
    }
    alarm(0);std::cout<<"Atomic cancellation/child-exit waits and restored child signal masks: PASS\n";
}
