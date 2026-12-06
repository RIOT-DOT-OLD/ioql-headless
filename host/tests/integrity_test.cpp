// SPDX-License-Identifier: MIT
#include "../src/integrity.hpp"
#include <cassert>
#include <iostream>
#include <string_view>
using namespace ioql;
namespace fs=std::filesystem;
static void vector(std::string_view input,const char* expected){
    Sha256 h;
    for(char c:input)h.update(&c,1);
    assert(h.hex()==expected);
    Sha256 whole;whole.update(input.data(),input.size());assert(whole.hex()==expected);
}
template<class F> static void rejected(F f){bool failed=false;try{f();}catch(const std::exception&){failed=true;}assert(failed);}
int main(int argc,char** argv){
    if(argc==1){
        vector("","e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855");
        vector("abc","ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad");
        vector("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq","248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1");
        vector(std::string(1000000,'a'),"cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0");
        Mapping m;assert(parse_mapping("1000-2000 r--p 00000000 08:02 123 /Steam root/lib x.so",m));
        assert(m.path=="/Steam root/lib x.so"&&m.major==8&&m.minor==2&&m.inode==123);
        assert(below(m.path,"/Steam root")&&!below(m.path,"/Steam")&&!below("/Steam root-other/x","/Steam root"));
        std::cout<<"SHA-256 published vectors and maps path boundaries: PASS\n";return 0;
    }
    // Fixture hashes are computed by Python from the generated ELF files. The
    // production profile registry is not modified by these tests.
    assert(argc==7);
    fs::path root=argv[2],proof=argv[5];const std::string mode=argv[1];
    auto make_pair=[&](bool allow){return integrity::Pair(root,argv[3],argv[4],allow,proof);};
    if(mode=="reject"){rejected([&]{(void)make_pair(true);});return 0;}
    if(mode=="equivalent"){
        rejected([&]{(void)make_pair(false);});auto pair=make_pair(true);pair.unchanged();return 0;
    }
    // The descriptor ownership is scoped to verification and loading.
    int client_fd=-1,service_fd=-1;
    {auto scoped=make_pair(false);client_fd=scoped.client.file.fd;service_fd=scoped.service.file.fd;
        assert(fcntl(client_fd,F_GETFD)&FD_CLOEXEC);assert(fcntl(service_fd,F_GETFD)&FD_CLOEXEC);}
    assert(fcntl(client_fd,F_GETFD)==-1&&errno==EBADF);
    assert(fcntl(service_fd,F_GETFD)==-1&&errno==EBADF);
    auto pair=make_pair(false);
    if(mode=="replace"){
        // An identical byte-for-byte replacement still changes inode.
        fs::path saved=pair.client.path.string()+".saved";fs::rename(pair.client.path,saved);
        fs::copy_file(saved,pair.client.path);rejected([&]{pair.unchanged();});
        fs::remove(pair.client.path);fs::rename(saved,pair.client.path);return 0;
    }
    if(mode=="modify"){
        std::ofstream f(pair.client.path,std::ios::app|std::ios::binary);f<<'x';f.close();
        rejected([&]{pair.unchanged();});return 0;
    }
    assert(mode=="load");
    // A different steamservice.so in LD_LIBRARY_PATH must not be loaded in
    // place of the previously loaded, verified SONAME object.
    void* service=dlopen(pair.service.path.c_str(),RTLD_NOW|RTLD_LOCAL);assert(service);
    pair.loaded(service,pair.service);
    void* by_name=dlmopen(LM_ID_BASE,"steamservice.so",RTLD_NOW|RTLD_NOLOAD|RTLD_LOCAL);
    assert(by_name==service);dlclose(by_name);
    void* client=dlopen(pair.client.path.c_str(),RTLD_NOW|RTLD_LOCAL);assert(client);
    pair.loaded(client,pair.client);
    auto addr=reinterpret_cast<void*(*)()>(dlsym(client,"service_address"));
    assert(addr&&addr()==dlsym(service,"fixture_service"));
    // Checking another inode/path, even if it exports the same symbol, fails.
    void* wrong=dlopen(argv[6],RTLD_NOW|RTLD_LOCAL);assert(wrong&&wrong!=service);
    rejected([&]{pair.service.loaded(wrong);});
    dlclose(wrong);
    // A mapped old inode can survive a path replacement; a fresh verified
    // descriptor for the replacement must not authorize the old mapping.
    auto saved=pair.service.path.string()+".saved";
    fs::rename(pair.service.path,saved);fs::copy_file(saved,pair.service.path);
    integrity::Verified replacement(pair.service.path,argv[4],false,proof/"service");
    rejected([&]{replacement.loaded(service);});
    fs::remove(pair.service.path);fs::rename(saved,pair.service.path);
    dlclose(client);dlclose(service);
    std::cout<<"Verified absolute service load, later DT_NEEDED SONAME identity and rejection of a different object: PASS\n";
}
