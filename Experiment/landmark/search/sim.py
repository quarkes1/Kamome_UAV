"""Install a camera-in-the-loop scenario in a disposable EX6 SITL copy."""
import sys
from pathlib import Path
p=Path(sys.argv[1])/'taskmgr/sitl.py'
s=p.read_text().replace('    heading0 = true_yaw()', '''    from pattern import Search, bound
    from scene import render
    from marker import detect
    search=Search()
    target=-.84+.37j
    desired=math.radians(-117)
    blackout=0.
    first_seen=False
    seen=False
    assert detect(render(target,desired,0.),0.) is None
    last_phase=None
    heading0 = true_yaw()''')
s=s.replace('            x,y,angle = route.target','''            visible=detect(render((target-p)*cmath.exp(-1j*psi),desired-psi,h),h)
            if bool(visible)!=seen:
                seen=bool(visible)
                g.log(f'camera visible={seen} z={h:.3f} at={p.real:.2f},{p.imag:.2f}')
                first_seen |= seen
            if route.index==1 and c.phase=='route':
                assert bound(p)<1 and h<1.6
                if search.phase=='descend' and not search.losses and h<1.12:
                    blackout=now+2.0
                    g.log('simulated occlusion for 2 seconds')
                result=None if now<blackout else visible
                obs=(now,*result) if result else None
                measured=(complex(*g.local[:2])-complex(*origin[:2]))*cmath.exp(-1j*route.initial)
                search.update(now,measured,wrap(g.yaw-route.initial),h,obs,path_clear=True,site_clear=True,below_clear=True)
                if last_phase!=search.phase:
                    g.log(f'search {search.phase} elapsed={now-search.start:.3f} result={search.landed_on} active_s={search.search_time:.3f}')
                    last_phase=search.phase
                assert search.phase!='takeover'
                route.xy,route.yaw,route.height=search.xy,search.yaw,search.height
                ref=route.height+route.bias
                if search.phase=='land':
                    assert search.landed_on=='book'
                    c.phase='land'
            x,y,angle = route.target''')
s=s.replace('math.dist(start_xy,g.pose[:2])','abs((complex(*g.pose[:2])-complex(*start_xy))*cmath.exp(-1j*heading0)-target)')
s=s.replace("    g.log(f'lock height", """    assert search.losses>=1 and first_seen and search.landed_on=='book'
    g.log(f'final yaw error={math.degrees(wrap(true_yaw()-heading0-desired)):.2f}')
    assert abs(wrap(true_yaw()-heading0-desired))<math.radians(8)
    g.log(f'lock height""")
if '--in-place' in sys.argv:
    s=s.replace('blackout=now+2.0','blackout=math.inf').replace('occlusion for 2 seconds','persistent occlusion')
    s=s.replace("search.landed_on=='book'", "search.landed_on=='in_place'")
    s=s.replace("                    last_phase=search.phase",'''                    if search.phase=='settle':
                        assert 30<=search.search_time<30.45 and abs(p)>.3
                        target=p
                        desired=psi
                        g.log(f'fallback hold at {p.real:.3f},{p.imag:.3f}')
                    last_phase=search.phase''')
p.write_text(s)
p=p.with_name('route.py')
s=p.read_text().replace("        if name == 'altitude_to':","        if self.index==1: return\n        if name == 'altitude_to':")
s=s.replace("timeout = 165 if name == 'orbit_front'", "timeout = 150 if self.index==1 or name == 'orbit_front'")
p.write_text(s)
