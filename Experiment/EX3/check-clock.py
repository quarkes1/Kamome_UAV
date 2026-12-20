"""Exercise the built driver's fallback clock code with simulated wall-clock steps."""
from pathlib import Path
import subprocess,tempfile
source=(Path.home()/'uav/lidar_clock_ws/src/livox_ros_driver2/src/comm/pub_handler.cpp').read_text()
body=source.split('// Anchor once',1)[1].split('\n',1)[1].split('\n}',1)[0]
assert 'steady_clock' in body and 'system_clock' in body
harness=r'''
#include <chrono>
#include <cassert>
#include <cstdint>
using ns=std::chrono::nanoseconds;
static int64_t wall=1750000000000000000LL, mono=0;
struct SimWall { static auto now(){return std::chrono::system_clock::time_point(ns(wall));} };
struct SimSteady { static auto now(){return std::chrono::steady_clock::time_point(ns(mono));} };
uint64_t stamp(){
BODY
}
int main(){
auto start=stamp();
for(int i=1;i<=2000;++i){
    mono+=5000000;
    wall+=5000000;
    if(i==400) wall-=1000000000LL;
    if(i==1200) wall+=86400000000000LL;
    assert(stamp()==start+mono);
}
}
'''
body=body.replace('system_clock::','SimWall::').replace('steady_clock::','SimSteady::')
with tempfile.TemporaryDirectory(dir=Path.home()/'uav/temp') as d:
    exe=d+'/test-clock'
    subprocess.run(['g++','-std=c++17','-x','c++','-','-o',exe],input=harness.replace('BODY',body),text=True,check=True)
    subprocess.run([exe],check=True)
print('2000 timestamps passed: -1s / +24h')
