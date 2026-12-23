"""Hamburg seen from the Elbe, drawn as SVG: landmarks, brick warehouses, rail bridge, train."""
import math
FOG,FOG2='#B9C9CB','#A3B7BB'
BRICK,BRICK_D,BRICK_L='#A5412D','#84301F','#C0634B'
COPPER,COPPER_D='#5E9C89','#457D6D'
STONE,GLASS,STEEL='#E9E1D3','#8FB3BC','#1D3A42'
def R(x,y,w,h,f,extra=''): return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="{f}" {extra}/>'
def P(d,f='none',s=None,w=1): return f'<path d="{d}" fill="{f}"'+(f' stroke="{s}" stroke-width="{w}" stroke-linejoin="round" stroke-linecap="round"' if s else '')+'/>'
G=300 # ground line of the skyline
def spire(x,w,top,shoulder,body=BRICK,roof=COPPER):
    o=R(x,shoulder,w,G-shoulder,body)+R(x+w*.62,shoulder,w*.38,G-shoulder,BRICK_D if body==BRICK else '#D3C9B8')
    o+=P(f'M{x-2},{shoulder}L{x+w/2},{top}L{x+w+2},{shoulder}Z',roof)+P(f'M{x+w/2},{top}L{x+w+2},{shoulder}H{x+w*.6}Z',COPPER_D)
    for y in range(int(shoulder)+12,G-20,26): o+=R(x+w*.28,y,w*.18,13,BRICK_D if body==BRICK else '#B7AB97')
    return o
def tv(x):
    return (P(f'M{x-7},{G}L{x-3},120H{x+3}L{x+7},{G}Z',FOG2)+R(x-2,30,4,90,FOG2)+R(x-1,4,2,30,FOG2)
     +P(f'M{x-25},112L{x-19},102H{x+19}L{x+25},112L{x+17},124H{x-17}Z',FOG2)+P(f'M{x-17},140H{x+17}L{x+12},148H{x-12}Z',FOG2)+R(x-12,86,24,4,FOG2)+R(x-9,72,18,3,FOG2))
def michel(x):
    o=R(x-24,180,48,120,BRICK)+R(x+8,180,16,120,BRICK_D)+R(x-27,176,54,6,STONE)
    o+=f'<circle cx="{x}" cy="204" r="14" fill="{STEEL}"/><circle cx="{x}" cy="204" r="11.5" fill="{STONE}"/>'+P(f'M{x},204V196M{x},204L{x+6},207',s=STEEL,w=1.8)
    o+=R(x-23,168,46,8,COPPER)
    for i in range(6): o+=R(x-19+i*7.2,138,3,30,STONE)
    o+=R(x-15,140,30,28,STEEL,'opacity=".55"')+''.join(R(x-19+i*7.2,138,3.2,30,STONE) for i in range(6))+R(x-23,132,46,6,COPPER)
    o+=P(f'M{x-20},132C{x-20},116 {x-9},112 {x-7},102H{x+7}C{x+9},112 {x+20},116 {x+20},132Z',COPPER)+P(f'M{x+3},102H{x+7}C{x+9},112 {x+20},116 {x+20},132H{x+6}Z',COPPER_D)
    o+=R(x-6,88,12,14,STONE)+P(f'M{x-8},88C{x-7},78 {x-2},76 {x},58C{x+2},76 {x+7},78 {x+8},88Z',COPPER)+R(x-.8,44,1.6,16,STEEL)
    return P(f'M{x+24},300V236L{x+38},214H{x+96}L{x+110},236V300Z',BRICK)+P(f'M{x+22},236L{x+38},212H{x+97}L{x+112},236Z',COPPER)+''.join(R(x+36+i*20,250,8,30,BRICK_D) for i in range(4))+o
def rathaus(x):
    o=R(x-90,232,180,68,STONE)+P(f'M{x-94},232L{x-80},204H{x+80}L{x+94},232Z',COPPER)
    for i in range(11): o+=R(x-84+i*16,244,7,18,'#9C917E')+R(x-84+i*16,272,7,18,'#9C917E')
    for d in(-62,-34,34,62): o+=P(f'M{x+d-9},232V214L{x+d},198L{x+d+9},214V232Z',STONE)
    o+=R(x-15,160,30,140,STONE)+R(x+5,160,10,140,'#D3C9B8')+f'<circle cx="{x}" cy="182" r="8" fill="{STEEL}"/><circle cx="{x}" cy="182" r="6" fill="#fff"/>'
    o+=P(f'M{x-18},160L{x-9},136H{x+9}L{x+18},160Z',COPPER)+R(x-6,122,12,14,STONE)+P(f'M{x-8},122L{x},76L{x+8},122Z',COPPER)
    for i in range(3): o+=R(x-10+i*8,212,4,40,'#9C917E')
    return o
def elphi(x, cid_name="e"):
    # brick warehouse below, glass above with its wave roof
    top=[(0,150),(12,126),(34,158),(58,140),(82,164),(110,132),(146,160),(178,112)]
    d=f'M{x},226V{top[0][1]}'
    for (a,b),(c,e) in zip(top,top[1:]): d+=f'Q{x+(a+c)/2:.0f},{max(b,e)+8:.0f} {x+c},{e}'
    d+=f'V226Z'
    o=P(d,GLASS)
    cid=f'<clipPath id="{cid_name}"><path d="{d}"/></clipPath>'
    g=''
    for i in range(23): g+=R(x+i*8,100,1,130,'#6E98A3')
    for y in range(126,226,11): g+=R(x,y,180,1,'#6E98A3')
    for i,(a,b) in enumerate([(3,14),(5,12),(9,15),(12,17),(16,13),(18,16),(20,10),(7,17),(14,11),(2,17),(19,14)]): g+=R(x+a*8+1,49+b*11-0,7,10,'#E4EEF0' if i%2 else '#C9DCE0')
    o+=cid+f'<g clip-path="url(#{cid_name})">{g}</g>'+R(x,226,178,5,STONE)+R(x,231,178,69,BRICK)
    for r in range(3):
        for i in range(13): o+=R(x+8+i*13,239+r*20,5,9,BRICK_D)
    return o
def speicher(x,n):
    o=''; w=46
    for i in range(n):
        a=x+i*w; h=(222,214,226)[i%3]; f=(BRICK,BRICK_L,BRICK)[i%3]
        o+=R(a,h,w,G-h,f)
        if i%3==1: o+=P(f'M{a},{h}V{h-10}H{a+8}V{h-20}H{a+15}V{h-30}H{a+31}V{h-20}H{a+38}V{h-10}H{a+w}V{h}Z',f)+R(a+19,h-20,8,12,BRICK_D)
        else: o+=P(f'M{a-1},{h}L{a+9},{h-22}H{a+w-9}L{a+w+1},{h}Z',COPPER)+P(f'M{a+16},{h}V{h-17}L{a+23},{h-27}L{a+30},{h-17}V{h}Z',f)
        for r in range(4):
            for k in range(4):
                if k==1 and i%3==1: continue
                o+=P(f'M{a+6+k*10},{h+20+r*19}v-9a2.5,2.5 0 0 1 5,0v9Z',BRICK_D)
        if i%3==1: o+=R(a+15,h+8,7,78,STONE,'opacity=".7"')
    return o
def crane(x,s=1,c=FOG2):
    q=lambda a,b:(x+a*s,b)
    return P(f'M{x-16*s},{G}L{x-9*s},206H{x+9*s}L{x+16*s},{G}M{x-13*s},262H{x+13*s}M{x-36*s},206H{x+62*s}M{x},206V170L{x+58*s},204M{x},170L{x-32*s},204',s=c,w=4)
def bridge(x0,span,n,deck,rise):
    back=front=''
    for k in range(n):
        a=x0+k*span; b=a+span; N=14
        up=lambda t,o=0: deck-8-(rise-o)*4*t*(1-t)
        pts=[(a+10+(span-20)*i/40,up(i/40)) for i in range(41)]; low=[(a+10+(span-20)*i/40,up(i/40,17)) for i in range(41)]
        path=lambda p:'M'+' L'.join(f'{u:.1f},{v:.1f}' for u,v in p)
        front+=P(path(pts),s=STEEL,w=6)
        m=[p for p in low if p[1]<deck-8]; front+=P(path(m),s=STEEL,w=3)
        for i in range(1,N):
            t=i/N; X=a+10+(span-20)*t; front+=P(f'M{X:.1f},{up(t):.1f}V{deck}',s=STEEL,w=2)
            t2=(i+1)/N
            if i<N-1: front+=P(f'M{X:.1f},{min(deck,up(t,17)):.1f}L{a+10+(span-20)*t2:.1f},{up(t2):.1f}',s=STEEL,w=1.4)
    for k in range(n+1):
        a=x0+k*span; front+=P(f'M{a-17},{deck+12}H{a+17}L{a+21},400H{a-21}Z',BRICK)+P(f'M{a+5},{deck+12}H{a+17}L{a+21},400H{a+8}Z',BRICK_D)+R(a-21,deck+8,42,7,STONE)
    return front
def train(x,deck,cars=4,L=158):
    o='';h=44;y=deck-h-3; RED='#D8201F'; D='#A81515'
    for i in range(cars):
        a=x+i*(L+4); first,last=i==0,i==cars-1
        if first: d=f'M{a+22},{y}H{a+L}V{y+h}H{a+2}C{a},{y+h-14} {a+6},{y+8} {a+22},{y}Z'
        elif last: d=f'M{a},{y}H{a+L-22}C{a+L-6},{y+8} {a+L},{y+h-14} {a+L-2},{y+h}H{a}Z'
        else: d=f'M{a},{y}H{a+L}V{y+h}H{a}Z'
        o+=P(d,RED)+R(a+(4 if first else 0),y+h-8,L-(4 if first else 0)-(4 if last else 0),8,D)
        l,r=a+(30 if first else 6),a+L-(30 if last else 6)
        o+=R(l,y+10,r-l,15,'#16272C')
        for k in range(1,4):
            X=l+(r-l)*k/4-9; o+=R(X,y+6,18,h-12,'#F4F1EA')+R(X+2,y+10,6.3,15,'#16272C')+R(X+9.7,y+10,6.3,15,'#16272C')
        if first: o+=P(f'M{a+9},{y+24}L{a+17},{y+9}H{a+24}V{y+24}Z','#16272C')+f'<circle cx="{a+7}" cy="{y+33}" r="2.6" fill="#FFF3C4"/>'
        if last: o+=P(f'M{a+L-9},{y+24}L{a+L-17},{y+9}H{a+L-24}V{y+24}Z','#16272C')
        for w in(18,34,L-36,L-20): o+=f'<circle cx="{a+w}" cy="{y+h+1}" r="4.5" fill="#16272C"/>'
        if not last: o+=R(a+L,y+4,4,h-6,'#16272C')
    return o
def scene(phone=False):
    deck=338
    s=''.join(crane(x,k) for x,k in((1418,.8),(40,.9),(118,1.1)))+tv(1352)
    s+=''.join(R(x,y,w,G-y,FOG) for x,y,w in((0,262,300),(300,250,90),(420,258,220),(640,246,60),(980,252,120),(1280,262,160)))
    s+=spire(628,24,118,196,STONE,COPPER)+rathaus(760)+spire(880,26,96,190)+michel(960)
    s+=speicher(180,9)+elphi(1106, "elphi-phone" if phone else "elphi-wide")
    s+=R(0,G-2,1440,60,'#6F9197')+R(0,deck+5,1440,60,'#143840')
    s+=f'<g>{train(560,deck)}</g>'+R(0,deck,1440,11,STEEL)+R(0,deck+11,1440,3,'#0F272D')+bridge(-40,380,4,deck,100)
    vb='560 40 620 340' if phone else '0 0 1440 380'
    return f'<svg class="{"ph" if phone else "wide"}" viewBox="{vb}" preserveAspectRatio="xMidYMax slice" role="img" aria-label="Hamburg from the Elbe: Michel, town hall, Elbphilharmonie and warehouses, in front a red S-Bahn on a steel bridge">{s}</svg>'


def strip(phone=False):
    """Low bridge with the whole train, for all pages except the Overview."""
    deck = 338
    span, n, x0 = (270, 2, 0) if phone else (360, 4, 0)
    s = R(0, 298, 1440, 45, '#6F9197') + R(0, deck + 5, 1440, 60, '#143840')
    s += train(24, deck, 3, 158) if phone else train(560, deck)
    s += R(0, deck, 1440, 11, STEEL) + R(0, deck + 11, 1440, 3, '#0F272D') + bridge(x0, span, n, deck, 64)
    vb = '0 250 540 124' if phone else '0 250 1440 124'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" class="{"ph" if phone else "wide"}" viewBox="{vb}" '
            f'role="img" aria-label="Red S-Bahn on a steel bridge over the Elbe">{s}</svg>')
