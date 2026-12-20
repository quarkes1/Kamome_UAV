#include <cmath>
#include <cassert>
#include <algorithm>
#include "free_space.hpp"
int main() {
    kamome::FreeSpace grid;
    auto incoming=grid.key(2.05,0.,1.);
    auto surface=grid.key(4.,0.,1.);
    for(int i=0;i<4;i++) {
        grid.begin(1+i*.1);
        for(int j=0;j<100;j++) grid.ray(0,0,1,4,0,0);
        if(i<3) assert(!grid.suspect(incoming));
        assert(!grid.suspect(surface));
    }
    grid.begin(1.4);
    assert(grid.suspect(incoming));
    grid.cells[incoming].last_surface=grid.frame;
    assert(!grid.suspect(incoming));
    grid.begin(.1);
    assert(grid.cells.empty());
    for(int i=0;i<6;++i) {
        grid.begin(.2+i*.1);
        grid.ray(.1*i,0,1,4-.1*i,0,0);
    }
    assert(grid.suspect(incoming));
    assert(!grid.suspect(surface));
    for(int i=0;i<15;++i) grid.begin(.8+i*.1);
    assert(!grid.suspect(incoming));
}
