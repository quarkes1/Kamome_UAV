"""A target is introduced only through rendered pixels. No initial fix."""
import cmath
import math
from marker import detect
from scene import render
from pattern import Search, wrap

def trial(z,a,delayed):
    s=Search()
    assert abs(z-.0808-.0024j)>.4
    # Pixel check of the 0 m start independent of the detector height gate.
    image=render(z,a,0.)
    assert not (image[:,:,0].astype(float)-image[:,:,2]>20).any()
    first=None
    lock=None
    for i in range(1201):
        t=i/10
        seen=detect(render((z-s.xy)*cmath.exp(-1j*s.yaw),a-s.yaw,s.height),s.height)
        # One scenario simulates an occluded marker until the search sweep.
        if delayed and t<7:seen=None
        if seen and first is None:first=t
        s.update(t,s.xy,s.yaw,s.height,(t,*seen) if seen else None,
                 path_clear=True,site_clear=True,below_clear=True)
        if lock is None and s.phase=='align':lock=t
        if s.phase=='land':
            return first,lock,t,s.landed_on,round(abs(z-s.xy),3),round(math.degrees(wrap(a-s.yaw)),2)
    raise AssertionError(s.phase)

if __name__=='__main__':
    for z in [.78+.72j,-.79+.64j,.72-.76j,-.72-.78j]:
        for deg in [-140,-35,65,150]:
            result=trial(z,math.radians(deg),deg==150)
            print(z,deg,*result,flush=True)
            assert result[3]=="book" and result[4]<.045
    for z in (1.18+1.18j, 1.18-1.18j, -1.18+1.18j, -1.18-1.18j):
        result = trial(z, math.radians(65), False)
        print(z, 65, *result, flush=True)
        assert result[3] == 'book' and result[4] < .045
