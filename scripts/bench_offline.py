#!/usr/bin/env python3
"""Repeatable offline compiler, supervisor and shell-preflight measurements.

Never executes or loads Steam libraries, reads real account data, or modifies a
real installation. Python and development compilers are optional bench tools.
Use an otherwise idle machine; do not interpret these timings as game latency.
"""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import signal
import statistics
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
COMMON = ['-std=c++17', '-Wall', '-Wextra', '-Wpedantic']
ENV = {k: v for k, v in os.environ.items() if k not in ('LD_PRELOAD', 'LD_AUDIT', 'LD_LIBRARY_PATH')}
FIXTURE = r'''
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static void done(int n){(void)n;_exit(0);}
int main(int argc,char **argv){
    signal(SIGTERM,done);signal(SIGINT,done);
    if(argc==3&&!strcmp(argv[1],"--managed")){
        char c;while(read(0,&c,1)>0){};
        int fd=atoi(argv[2]);if(write(fd,"R",1)!=1)return 1;close(fd);
    }else{
        /* A harmless game child, not a Valve authentication mock library. */
        const char *path=getenv("BENCH_READY");
        if(!path)return 1;
        FILE *f=fopen(path,"w");if(!f)return 1;
        fprintf(f,"%ld\n",(long)getpid());fclose(f);
    }
    while(1)pause();
}
'''.replace('#include <signal.h>', '#include <signal.h>\n#include <stdio.h>')
SHA_BENCH = r'''
#include "sha256.hpp"
#include <chrono>
#include <iostream>
#include <vector>
int main(){
    const size_t bytes=64*1024*1024;
    std::vector<unsigned char> data(bytes,0x5a);
    const auto start=std::chrono::steady_clock::now();
    ioql::Sha256 h;for(int i=0;i<4;i++)h.update(data.data(),data.size());
    double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-start).count();
    std::cout<<h.hex()<<" "<<ms<<"\n";
}
'''

def run(cmd, **kwargs):
    return subprocess.run([str(x) for x in cmd], check=True, env=ENV, **kwargs)


def samples(cmd, n=21):
    run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    result=[]
    for _ in range(n):
        start=time.perf_counter_ns()
        run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        result.append((time.perf_counter_ns()-start)/1e6)
    return {'median_ms':statistics.median(result), 'min_ms':min(result), 'p95_ms':sorted(result)[int(.95*(n-1))], 'samples_ms':result}


def read_fields(path):
    out={}
    for row in path.read_text().splitlines():
        fields=row.split()
        if len(fields)>=2 and fields[0].endswith(':') and fields[1].isdigit():out[fields[0][:-1]]=int(fields[1])
    return out


def snapshot(pid):
    proc=Path('/proc')/str(pid)
    stats=read_fields(proc/'smaps_rollup');status=read_fields(proc/'status')
    st=(proc/'stat').read_text().rsplit(')',1)[1].split()
    return dict(stats, USS=stats['Private_Clean']+stats['Private_Dirty'], Threads=status['Threads'],
                FDs=len(list((proc/'fd').iterdir())), MinFlt=int(st[7]), MajFlt=int(st[9]),
                UserTicks=int(st[11]), SystemTicks=int(st[12]), VoluntaryCS=status['voluntary_ctxt_switches'],
                InvoluntaryCS=status['nonvoluntary_ctxt_switches'])


def supervisor(binary, parent, fixture, seconds=2.0):
    with tempfile.TemporaryDirectory(dir=parent,prefix='session-') as tmp:
        base=Path(tmp);game=base/'game';game.mkdir();cfg=base/'config/ioql-headless';cfg.mkdir(parents=True)
        shutil.copy2(fixture,game/'ioquakelive-vulkan.x86_64')
        runner=base/'mock-host';shutil.copy2(fixture,runner)
        (cfg/'config').write_text(f'game "{game}"\naccount "synthetic-only"\n')
        env=dict(ENV,HOME=str(base),XDG_CONFIG_HOME=str(base/'config'),XDG_CACHE_HOME=str(base/'cache'),XDG_DATA_HOME=str(base/'data'),
                 IOQL_HOST_RUNNER=str(runner),BENCH_READY=str(base/'ready'))
        for key in ('IOQL_STEAM_ROOT','IOQL_RUNTIME_DIR'):env.pop(key,None)
        start=time.perf_counter_ns()
        p=subprocess.Popen([binary],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env=env,start_new_session=True)
        try:
            deadline=time.monotonic()+10
            while not (base/'ready').exists() or not (base/'ready').stat().st_size:
                if p.poll() is not None or time.monotonic()>deadline:raise RuntimeError('synthetic launch failed')
                time.sleep(.001)
            startup_ms=(time.perf_counter_ns()-start)/1e6
            time.sleep(.05)
            before=snapshot(p.pid)
            # /proc/PID/task/TID/children is not enabled on every kernel.
            # Find immediate children from their stat records instead.
            children=[]
            for proc in Path('/proc').iterdir():
                if not proc.name.isdecimal():continue
                try: stat=(proc/'stat').read_text().rsplit(')',1)[1].split()
                except (OSError,IndexError):continue
                if len(stat)>1 and int(stat[1])==p.pid:children.append(int(proc.name))
            game_pid=int((base/'ready').read_text())
            hosts=[pid for pid in children if pid!=game_pid]
            assert len(hosts)==1, children
            fake_host_before=snapshot(hosts[0]);game_before=snapshot(game_pid)
            time.sleep(seconds);after=snapshot(p.pid)
            delta={k:after[k]-before[k] for k in ('UserTicks','SystemTicks','VoluntaryCS','InvoluntaryCS','MinFlt','MajFlt')}
            # The child exits normally, exercising production shutdown logic.
            shutdown_start=time.perf_counter_ns()
            os.kill(game_pid,signal.SIGTERM)
            # Poll in the benchmark only; avoid Popen.wait(timeout)'s up to
            # 50 ms exponential polling quantization hiding real differences.
            deadline=time.monotonic()+15
            while p.poll() is None:
                if time.monotonic()>deadline:raise RuntimeError('synthetic shutdown timeout')
                time.sleep(.0005)
            if p.returncode!=0:raise RuntimeError('synthetic session cleanup failed')
            shutdown_ms=(time.perf_counter_ns()-shutdown_start)/1e6
            return {'startup_ms_observed':startup_ms,'shutdown_ms_observed':shutdown_ms,'sample_seconds':seconds,'memory_kb':before,'idle_delta':delta,
                    'fake_host_memory_kb':fake_host_before,'fake_game_memory_kb':game_before,
                    'synthetic_frontend_pss_kb':before['Pss']+fake_host_before['Pss'],
                    'synthetic_frontend_uss_kb':before['USS']+fake_host_before['USS']}
        finally:
            if p.poll() is None:
                p.send_signal(signal.SIGTERM)
                try:p.wait(timeout=15)
                except subprocess.TimeoutExpired:p.kill();p.wait()


def metadata(binary):
    with tempfile.TemporaryDirectory() as d:
        stripped=Path(d)/'binary';shutil.copy2(binary,stripped);run(['strip','--strip-unneeded',stripped])
        dynamic=run(['readelf','-d',stripped],capture_output=True,text=True).stdout
        version=run(['readelf','--version-info',stripped],capture_output=True,text=True).stdout
        hdr=run(['readelf','-h',stripped],capture_output=True,text=True).stdout
        phdr=run(['readelf','-W','-l',stripped],capture_output=True,text=True).stdout
        requirements={}
        for abi in ('GLIBC','GLIBCXX','CXXABI'):
            matches=re.findall(r'\b'+abi+r'_([0-9.]+)',version)
            requirements[abi]=max(matches,key=lambda a:tuple(map(int,a.split('.')))) if matches else None
        return {'bytes':binary.stat().st_size,'stripped_bytes':stripped.stat().st_size,
                'needed':re.findall(r'Shared library: \[([^\]]+)\]',dynamic),'abi':requirements,
                'pie':bool(re.search(r'Type:\s+DYN',hdr)), 'relro':'GNU_RELRO' in phdr,
                'bind_now':'BIND_NOW' in dynamic or 'FLAGS' in dynamic and 'NOW' in dynamic}


def compiler_matrix(tree, work, fixture):
    version=(tree/'VERSION').read_text().strip();results=[]
    configs=[('gcc-Os','g++',['-Os']),('gcc-O2','g++',['-O2']),('gcc-O3','g++',['-O3']),('gcc-Oz','g++',['-Oz']),
             ('gcc-Os-gc','g++',['-Os','-ffunction-sections','-fdata-sections','-Wl,--gc-sections']),
             ('gcc-O2-lto','g++',['-O2','-flto']),('gcc-Os-lto-gc','g++',['-Os','-flto','-ffunction-sections','-fdata-sections','-Wl,--gc-sections']),
             ('clang-O2','clang++',['-O2']),('clang-Os','clang++',['-Os']),('clang-Oz','clang++',['-Oz']),
             ('gcc-Os-static-launcher','g++',['-Os','-static-libstdc++','-static-libgcc'])]
    import hashlib
    expected=hashlib.sha256();chunk=b'Z'*(1024*1024)
    for _ in range(256):expected.update(chunk)
    for name,compiler,flags in configs:
        if not shutil.which(compiler):continue
        path=work/name;path.mkdir();launcher=path/'ioql-headless';host=path/'ioql-native-host';sha=path/'sha-bench'
        info={'name':name,'compiler':run([compiler,'--version'],capture_output=True,text=True).stdout.splitlines()[0],'flags':flags}
        try:
            run([compiler,*COMMON,*flags,f'-DIOQL_VERSION="{version}"',tree/'src/main.cpp','-o',launcher,'-pthread'],capture_output=True,text=True)
            info['launcher']=dict(metadata(launcher),short_cli=samples([launcher,'--version']),supervisor=supervisor(launcher,path,fixture,.5))
            if 'static-launcher' not in name:
                run([compiler,*COMMON,*flags,tree/'host/src/main.cpp','-o',host,'-ldl','-pthread'],capture_output=True,text=True)
                info['host']=dict(metadata(host),short_cli=samples([host,'--list-builds']))
                source=path/'sha.cpp';source.write_text(SHA_BENCH)
                run([compiler,*COMMON,*flags,'-I',tree/'host/src',source,'-o',sha],capture_output=True,text=True)
                times=[]
                for _ in range(3):
                    digest,ms=run([sha],capture_output=True,text=True).stdout.split();assert digest==expected.hexdigest()
                    times.append(float(ms))
                info['sha256_256MiB_ms']=times;info['sha256_median_MiB_s']=256000/statistics.median(times)
        except (subprocess.CalledProcessError,RuntimeError) as e:
            info['error']=str(e);info['stderr']=getattr(e,'stderr',None)
        results.append(info);print('matrix:',name,info.get('error','done'),flush=True)
    return results


def main():
    p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,required=True);p.add_argument('--candidate',type=Path,default=ROOT)
    p.add_argument('--matrix',action='store_true');p.add_argument('--seconds',type=float,default=5.0);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result={'method':'offline synthetic process supervision; no Steam or game libraries','kernel':os.uname().release,'clock_ticks':os.sysconf('SC_CLK_TCK')}
    with tempfile.TemporaryDirectory(prefix='ioql-bench-') as tmp:
        work=Path(tmp);c=work/'fixture.c';c.write_text(FIXTURE);fixture=work/'fixture';run(['cc','-O2',c,'-o',fixture])
        for label,tree in [('baseline',a.baseline.resolve()),('candidate',a.candidate.resolve())]:
            launcher=tree/'ioql-headless';host=tree/'host/ioql-native-host'
            result[label]={'launcher':metadata(launcher),'host':metadata(host),
                           'launcher_cli':samples([launcher,'--version']),'host_cli':samples([host,'--list-builds']),
                           'supervisor':[supervisor(launcher,work,fixture,a.seconds) for _ in range(3)]}
        if a.matrix:result['matrix']=compiler_matrix(a.candidate.resolve(),work,fixture)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print('Wrote',a.output,flush=True)


if __name__=='__main__':main()
