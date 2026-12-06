#!/usr/bin/env python3
"""Exercise /proc memory reporting with a harmless process named like the host."""
from pathlib import Path
import subprocess
import tempfile

ROOT=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix='ioql-memcheck-') as tmp:
    exe=Path(tmp)/'ioql-native-host'
    subprocess.run(['cc','-x','c','-o',str(exe),'-'],input='#include <unistd.h>\nint main(void){for(;;)pause();}\n',text=True,check=True)
    p=subprocess.Popen([exe])
    try:
        r=subprocess.run([ROOT/'scripts/memcheck.sh'],capture_output=True,text=True,timeout=10)
        assert r.returncode==0 and f'PID: {p.pid}' in r.stdout,(r.stdout,r.stderr)
        for field in ('Rss','Pss','Anonymous','Private_Clean','Private_Dirty','Shared_Clean','Threads'):
            assert field+':' in r.stdout,r.stdout
    finally:
        p.terminate();p.wait(timeout=5)
    print('Memory measurement script reports all seven fields for the native host: PASS')

# Real executable names, nested children and a shared read-only mapping.
# No Valve library or saved account is involved. The launcher and host share
# pages, so PSS (not RSS) must be used when adding the frontend processes.
import csv
import os
import signal
import time
with tempfile.TemporaryDirectory(prefix='ioql-tree-') as tmp:
    root=Path(tmp); source=root/'fixture.c'; binary=root/'ioql'
    source.write_text(r'''
#include <sys/mman.h>
#include <sys/wait.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static void quit(int sig){(void)sig;_exit(0);}
int main(int argc,char **argv){
    if(argc!=2)return 2;
    signal(SIGTERM,quit);signal(SIGCHLD,SIG_IGN);
    int fd=open("shared file",O_RDONLY);if(fd<0)return 3;
    char *mem=mmap(NULL,8*1024*1024,PROT_READ,MAP_SHARED,fd,0);if(mem==MAP_FAILED)return 4;
    volatile unsigned n=0;for(size_t i=0;i<8*1024*1024;i+=4096)n+=(unsigned char)mem[i];(void)n;
    if(!strcmp(argv[1],"launcher")){
        pid_t host=fork();if(host==0){setpgid(0,0);execl("./ioql-native-host","ioql-native-host","host",NULL);_exit(5);}
        pid_t game=fork();if(game==0){setpgid(0,0);execl("./ioquakelive-vulkan.x86_64","ioquakelive-vulkan.x86_64","game",NULL);_exit(5);}
        printf("leaders %ld %ld\n",(long)host,(long)game);fflush(stdout);
    }else if(!strcmp(argv[1],"host")){
        pid_t h=fork();if(h==0){execl("./helper","helper","helper",NULL);_exit(5);}
        printf("helper %ld\n",(long)h);fflush(stdout);
    }
    while(1)pause();
}''')
    subprocess.run(['cc',source,'-o',binary],check=True)
    for name in ('ioql-native-host','ioquakelive-vulkan.x86_64','helper'):
        (root/name).hardlink_to(binary)
    (root/'shared file').write_bytes(b'x'*(8*1024*1024))
    p=subprocess.Popen([binary,'launcher'],cwd=root,stdout=subprocess.PIPE,start_new_session=True)
    host=game=None
    try:
        # The kernel need not expose /proc/PID/task/TID/children.
        import select
        records={};buf=b'';deadline=time.monotonic()+5
        while len(records)<2 and time.monotonic()<deadline:
            ready,_,_=select.select([p.stdout],[],[],max(0,deadline-time.monotonic()))
            if not ready:break
            part=os.read(p.stdout.fileno(),4096)
            if not part:break
            buf+=part
            while b'\n' in buf:
                line,buf=buf.split(b'\n',1);row=line.decode().split();records[row[0]]=list(map(int,row[1:]))
                if row[0]=='leaders':host,game=records['leaders']
        assert len(records)==2,records
        host,game=records['leaders'];helper,=records['helper']
        deadline=time.monotonic()+5
        while time.monotonic()<deadline:
            try:
                if all(Path(f'/proc/{pid}/exe').resolve(strict=True).name==name for pid,name in ((host,'ioql-native-host'),(game,'ioquakelive-vulkan.x86_64'),(helper,'helper'))):break
            except FileNotFoundError:pass
            time.sleep(.02)
        else: raise AssertionError('mock children did not exec')
        r=subprocess.run([ROOT/'scripts/memcheck.sh','--tsv'],capture_output=True,text=True,timeout=15,check=True)
        rows={int(row['PID']):row for row in csv.DictReader(r.stdout.splitlines(),delimiter='\t')}
        assert rows[p.pid]['Class']=='frontend' and rows[host]['Class']=='frontend' and rows[helper]['Class']=='frontend'
        assert rows[game]['Class']=='game'
        for pid in (p.pid,host,game,helper):
            row=rows[pid]
            assert int(row['Pss'])<=int(row['Rss']) and int(row['USS'])==int(row['Private_Clean'])+int(row['Private_Dirty']),row
            assert int(row['Threads'])>=1 and int(row['FDs'])>=3 and int(row['MinFlt'])>=0,row
            assert int(row['ClockTicksPerSecond'])>0,row
        r=subprocess.run([ROOT/'scripts/memcheck.sh','--maps'],capture_output=True,text=True,timeout=15,check=True)
        assert 'frontend totals' in r.stdout and 'game totals' in r.stdout and str(root/'shared file') in r.stdout
        print('Whole frontend/game tree, PSS/USS, per-mapping paths and extended process accounting: PASS')
    finally:
        for pid in (host,game):
            if pid:
                try:os.killpg(pid,signal.SIGTERM)
                except ProcessLookupError:pass
        p.terminate();p.wait(timeout=5)
