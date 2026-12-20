// Short-lived world voxel evidence after IMU deskew. Only affects LIO features.
#include <unordered_map>
#include <cstdint>
namespace kamome {
struct Cell {
    unsigned last_free=0, last_surface=0, votes=0;
};
struct FreeSpace {
    std::unordered_map<uint64_t, Cell> cells;
    unsigned frame=0;
    double last=-1;
    static uint64_t key(double x,double y,double z) {
        auto bin=[](double x){return uint64_t(int64_t(std::floor(x*5))) & 0x1fffff;};
        return (bin(x)<<42)|(bin(y)<<21)|bin(z);
    }
    void begin(double stamp) {
        if (!(stamp>last && stamp-last<.35) || cells.size()>150000) cells.clear();
        last=stamp;
        ++frame;
        if (frame%10==0) {
            for(auto it=cells.begin();it!=cells.end();) {
                if(frame-std::max(it->second.last_free,it->second.last_surface)>20) it=cells.erase(it);
                else ++it;
            }
        }
    }
    bool suspect(uint64_t id) const {
        auto it=cells.find(id);
        if(it==cells.end()) return false;
        const auto &c=it->second;
        return c.votes>=4 && frame-c.last_free<=12 &&
               (!c.last_surface || frame-c.last_surface>12);
    }
    void ray(double x,double y,double z,double dx,double dy,double dz) {
        double d=std::sqrt(dx*dx+dy*dy+dz*dz);
        if(!std::isfinite(d) || d<.5) return;
        for(double r=.45;r<std::min(6.,d-.45);r+=.16) {
            auto &c=cells[key(x+dx*r/d,y+dy*r/d,z+dz*r/d)];
            if(c.last_free==frame) continue;
            c.votes=(frame-c.last_free<=4)? std::min(8u,c.votes+1):1;
            c.last_free=frame;
        }
    }
};
}
