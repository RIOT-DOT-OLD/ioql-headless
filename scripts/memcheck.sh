#!/bin/sh
# On-demand, same-UID /proc accounting; no signal delivery, argv or environment reads.
set -eu
umask 077
format=text
maps=0
for arg in "$@"; do
    case "$arg" in --tsv) format=tsv;; --maps) maps=1;; --help) echo 'Usage: memcheck.sh [--tsv] [--maps]'; exit 0;; *) echo 'Unknown option (see --help)' >&2; exit 2;; esac
done
[ "$format" != tsv ] || [ "$maps" = 0 ] || { echo '--maps and --tsv are separate reports.' >&2; exit 2; }
uid=$(id -u)
hz=$(getconf CLK_TCK)
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
trap 'exit 1' HUP INT TERM
# stat fields after the final ") " are unambiguous even if comm contains spaces
# or parentheses. Start time (ticks) is used to reject a reused PID.
proc_stat() {
    awk '{sub(/^.*\) /, ""); if(NF>=21) print $2, $3, $20, $8, $10, $12, $13, $21}' "$1/stat" 2>/dev/null
}
: > "$work/tree"
for proc in /proc/[0-9]*; do
    [ "$(stat -c %u -- "$proc" 2>/dev/null || :)" = "$uid" ] || continue
    line=$(proc_stat "$proc") || continue
    [ -n "$line" ] || continue
    set -- $line
    parent=$1 group=$2 born=$3
    exe=$(readlink -- "$proc/exe" 2>/dev/null || :)
    name=${exe##*/}; name=${name%' (deleted)'}
    case "$name" in ioql|ioql-headless) kind=launcher;; ioql-native-host) kind=host;; ioquakelive*.x86_64) kind=game;; *) kind=other;; esac
    printf '%s %s %s %s %s\n' "${proc##*/}" "$parent" "$group" "$born" "$kind" >> "$work/tree"
done
# Discover sessions by ancestry, not a broad name match for all launchers.
# Group matching includes ordinary reparented descendants of a live leader.
# If the leader and its ancestry are gone we cannot reconstruct that session.
awk '
{p[$1]=$2; g[$1]=$3; born[$1]=$4; kind[$1]=$5}
function launcher(i,  j,n) {
    for(j=p[i]; j in p && n++<1024; j=p[j]) if(kind[j]=="launcher") return j
    return 0
}
END {
    for(i in p) if(kind[i]=="host" || kind[i]=="game") {
        root=launcher(i)
        if(kind[i]=="host" || root) {
            cls[i]=(kind[i]=="game" ? "game" : "frontend")
            if(root) cls[root]="frontend"
            if(g[i]==i) groups[i]=cls[i]
        }
    }
    for(i in p) if(!(i in cls)) {
        n=0; for(j=i; j in p && n++<1024; j=p[j]) {
            if(j in cls) {cls[i]=cls[j]; break}
            if(g[j] in groups) {cls[i]=groups[g[j]]; break}
        }
    }
    for(i in cls) print i, born[i], cls[i], kind[i]
}' "$work/tree" > "$work/unsorted"
sort -n "$work/unsorted" > "$work/selected"
# Snapshot fields. Missing kernel fields and denied reads remain NA, not zero.
fields='Rss Pss USS Pss_Anon Pss_File Pss_Shmem Anonymous Private_Clean Private_Dirty Shared_Clean Shared_Dirty Swap SwapPss VmSize Threads FDs MinFlt MajFlt UserTicks SystemTicks VoluntaryCS InvoluntaryCS'
printf 'PID\tStartTicks\tClass\tRole\tClockTicksPerSecond' > "$work/rows"
for field in $fields; do printf '\t%s' "$field" >> "$work/rows"; done
printf '\n' >> "$work/rows"
: > "$work/maps"
partial=0
while read -r pid born class role; do
    proc=/proc/$pid
    line=$(proc_stat "$proc") || { partial=1; continue; }
    set -- $line
    [ "$#" -eq 8 ] && [ "$3" = "$born" ] || { partial=1; continue; }
    # Values are from a non-atomic sample. Capture process start time again
    # after sampling so a disappeared or reused PID is not attributed twice.
    minflt=$4 majflt=$5 ut=$6 st=$7 vsize=$8
    if ! cat "$proc/smaps_rollup" > "$work/rollup" 2>/dev/null; then
        partial=1; : > "$work/rollup"
    fi
    if ! cat "$proc/status" > "$work/status" 2>/dev/null; then partial=1; : > "$work/status"; fi
    if find "$proc/fd" -mindepth 1 -maxdepth 1 -printf '.' > "$work/fds" 2>/dev/null; then fdcount=$(wc -c < "$work/fds"); else fdcount=NA; partial=1; fi
    # /proc/PID/status reports only the thread-group leader's context switches.
    # Sum readable live TIDs (exited threads cannot be recovered from procfs).
    cs=$(awk '
        /^voluntary_ctxt_switches:/ {v+=$2; nv++}
        /^nonvoluntary_ctxt_switches:/ {iv+=$2; ni++}
        END {if(nv&&nv==ni) printf "%.0f %.0f\n",v,iv; else print "NA NA"}
    ' "$proc"/task/*/status 2>/dev/null) || { cs='NA NA'; partial=1; }
    set -- $cs
    if [ "$#" -eq 2 ]; then voluntary=$1 involuntary=$2; else voluntary=NA involuntary=NA; partial=1; fi
    if [ "$maps" = 1 ]; then
        if ! cat "$proc/smaps" > "$work/smaps" 2>/dev/null; then partial=1; : > "$work/smaps"; fi
    fi
    end=$(proc_stat "$proc") || { partial=1; continue; }
    set -- $end
    [ "$#" -eq 8 ] && [ "$3" = "$born" ] || { partial=1; continue; }
    awk -v pid="$pid" -v born="$born" -v class="$class" -v role="$role" -v hz="$hz" \
        -v voluntary="$voluntary" -v involuntary="$involuntary" -v fields="$fields" -v minflt="$minflt" -v majflt="$majflt" -v ut="$ut" -v st="$st" -v vs="$vsize" -v fds="$fdcount" '
        {key=$1; sub(/:$/, "", key); if($1~/:$/ && $2~/^[0-9]+$/) values[key]=$2}
        END {
            if("Private_Clean" in values && "Private_Dirty" in values) values["USS"]=values["Private_Clean"]+values["Private_Dirty"]
            # smaps/status use kB; stat vsize is bytes.
            values["VmSize"]=int(vs/1024); values["FDs"]=fds; values["MinFlt"]=minflt; values["MajFlt"]=majflt; values["UserTicks"]=ut; values["SystemTicks"]=st
            values["VoluntaryCS"]=voluntary; values["InvoluntaryCS"]=involuntary
            printf "%s\t%s\t%s\t%s\t%s",pid,born,class,role,hz
            n=split(fields,f," "); for(i=1;i<=n;i++) printf "\t%s",(f[i] in values ? values[f[i]] : "NA")
            print ""
        }' "$work/rollup" "$work/status" >> "$work/rows"
    if [ "$maps" = 1 ]; then
        awk -v pid="$pid" -v class="$class" '
        /^[0-9a-f]+-[0-9a-f]+ / {
            # The pathname is the rest of the line after the five fixed fields.
            path=$0; for(i=1;i<=5;i++) sub(/^[[:space:]]*[^[:space:]]+/, "", path)
            sub(/^[[:space:]]+/, "", path); gsub(/[[:cntrl:]]/,"?",path)
            if(path=="") path="[anonymous/unlabelled]"
            label="other-file-or-special"
            if(path=="[heap]") label="heap (owner unknown)"
            else if(path~/^\[stack/) label="labelled stack"
            else if(path~/^\[anon/ || path~/^\/memfd:/) label="anonymous/shmem (owner unknown)"
            else if(path~/\/(steamclient|steamservice)\.so( \(deleted\))?$/) label="Valve pin target (name only)"
            else if(path~/\/(ioql|ioql-headless|ioql-native-host)( \(deleted\))?$/) label="IOQL executable (name only)"
            else if(path~/^\/(usr\/)?lib(64)?\//) label="system library/file"
            keys[path]=label; next
        }
        /^Rss:/ {rss[path]+=$2} /^Pss:/ {pss[path]+=$2}
        /^Private_Clean:/ {uss[path]+=$2} /^Private_Dirty:/ {uss[path]+=$2}
        /^Anonymous:/ {anon[path]+=$2} /^Swap:/ {sw[path]+=$2}
        END {for(path in keys) printf "%s\t%s\t%d\t%d\t%d\t%d\t%d\t%s\t%s\n",pid,class,rss[path],pss[path],uss[path],anon[path],sw[path],keys[path],path}' "$work/smaps" >> "$work/maps"
    fi
done < "$work/selected"
if [ "$(wc -l < "$work/rows")" -le 1 ]; then
    echo 'No readable IOQL session process found.' >&2; exit 1
fi
if [ "$partial" = 1 ]; then echo 'Warning: incomplete snapshot; some processes or fields unavailable.' >&2; fi
if [ "$format" = tsv ]; then cat "$work/rows"; exit 0; fi
awk -F '\t' '
NR==1 {columns=NF; for(i=1;i<=NF;i++) h[i]=$i; next}
{
    printf "PID: %s (%s, %s; start ticks %s)\n",$1,$3,$4,$2
    print "ClockTicksPerSecond: " $5
    for(i=6;i<=NF;i++) {
        unit=(i<=19 ? " kB" : ""); printf "%s: %s%s\n",h[i],$i,($i=="NA" ? "" : unit)
        if($i=="NA") missing[$3,i]=1; else totals[$3,i]+=$i
    }
    classes[$3]++; print ""
}
END {
    for(c in classes) {
        printf "%s totals (%d processes; PSS/USS preferred, RSS sum not unique):\n",c,classes[c]
        for(i=6;i<=columns;i++) printf "%s: %s%s\n",h[i],(missing[c,i]?"NA (partial)":sprintf("%.0f",totals[c,i])),(i<=19&&!missing[c,i]?" kB":"")
    }
}' "$work/rows"
if [ "$maps" = 1 ]; then
    printf '\nMapping breakdown (kB; names are not proof of allocation ownership):\nPID\tClass\tRss\tPss\tUSS\tAnonymous\tSwap\tCategory\tPath\n'
    sort -t "$(printf '\t')" -k4,4nr "$work/maps"
fi
