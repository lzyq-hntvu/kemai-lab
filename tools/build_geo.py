"""生成课程地图坐标。只在开发期使用，运行时不调用。

    python tools/build_geo.py --graph data/demo/ds-c/graph.json --out /tmp/geo.json --check data/guide/geo.json

data/guide/geo.json 是已冻结的快照。本脚本每次都重算全图，不能保证旧点不动，
因此不要用新结果覆盖快照；--check 用来核对本机能否重现它。
需要 shapely 与 numpy（冻结时为 shapely 2.2.0、numpy 2.5.3）。
"""
import argparse
import json
import math
import random
import sys

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import linemerge, unary_union

A = argparse.ArgumentParser(description="生成课程地图坐标")
A.add_argument("--graph", required=True)
A.add_argument("--out", required=True)
A.add_argument("--check", help="与已冻结的快照比较")
A = A.parse_args()
random.seed(7);np.random.seed(7)
g=json.load(open(A.graph,encoding='utf-8'))
nodes=g['nodes'];mods=g['modules']
mk='module';MC={m['id']:int(m['chapter']) for m in mods}
for n in nodes:n['chapter']=MC[n['module']]

# 陆地
W,H=1100,600
land=[]
for i in range(360):
    t=2*math.pi*i/360;e=.5
    r=1+.018*math.sin(3*t+1)+.014*math.sin(5*t+2)+.008*math.sin(9*t)
    c,s=math.cos(t),math.sin(t)
    land.append((W/2+r*W/2*.95*math.copysign(abs(c)**e,c),H/2+r*H/2*.93*math.copysign(abs(s)**e,s)))
land=Polygon(land)
def power(poly,sites,weights):
    out=[];b=3000
    for i,(x,y) in enumerate(sites):
        c=poly
        for j,(u,v) in enumerate(sites):
            if i==j:continue
            a,d=u-x,v-y; k=(u*u+v*v-weights[j]-x*x-y*y+weights[i])/2
            n=math.hypot(a,d);a,d,k=a/n,d/n,k/n
            px,py=a*k,d*k;tx,ty=-d,a
            hp=Polygon([(px+tx*b,py+ty*b),(px-tx*b,py-ty*b),(px-tx*b-a*b,py-ty*b-d*b),(px+tx*b-a*b,py+ty*b-d*b)])
            c=c.intersection(hp)
            if c.is_empty:break
        out.append(c)
    return out
def balance(poly,sites,target,it,lloyd=.6):
    sites=[tuple(s) for s in sites];w=[0.]*len(sites);tot=sum(target);A=poly.area
    for k in range(it):
        cells=power(poly,sites,w);ns=[]
        for i,c in enumerate(cells):
            want=A*target[i]/tot
            w[i]+=.55*(want-c.area)/math.pi*1.2
            if c.is_empty:ns.append(sites[i]);continue
            q=c.centroid;ns.append((sites[i][0]+lloyd*(q.x-sites[i][0]),sites[i][1]+lloyd*(q.y-sites[i][1])))
        if k<it-8:sites=ns
    return sites,power(poly,sites,w)
C0={1:(120,130),2:(320,120),4:(110,330),3:(330,330),5:(270,500),8:(100,500),10:(560,130),11:(780,80),12:(980,170),9:(760,260),6:(530,390),7:(830,470)}
cnt={c:sum(1 for n in nodes if int(n['chapter'])==c) for c in C0}
ids=list(C0)
s,cells=balance(land,[C0[c] for c in ids],[cnt[c]**.8 for c in ids],50,.12)
CH={c:p for c,p in zip(ids,cells)}
adj=lambda a,b:CH[a].buffer(1).intersection(CH[b].buffer(1)).area>30
edges=[e for e in g['edges'] if e['status']=='accepted']
nb={}
for e in edges:nb.setdefault(e['from'],set()).add(e['to']);nb.setdefault(e['to'],set()).add(e['from'])
MOD={};PT={}
HINT={10:{'插入':(.12,.75),'起泡':(.45,.85),'简单选择':(.45,.2),'归并':(.85,.75),'比较':(.88,.2)}}
for c in ids:
    ms=[m for m in mods if int(m['chapter'])==c];p=CH[c];x0,y0,x1,y1=p.bounds
    best=None
    init=[]
    for i,m in enumerate(ms):
        h=[v for k,v in HINT.get(c,{}).items() if k in m['title']] if 'title' in m else []
        if h:init.append((x0+h[0][0]*(x1-x0),y0+h[0][1]*(y1-y0)))
        else:
            t=2*math.pi*i/len(ms)+.6;init.append((p.centroid.x+.25*(x1-x0)*math.cos(t),p.centroid.y+.25*(y1-y0)*math.sin(t)))
    nn=[[n['id'] for n in nodes if n[mk]==m['id']] for m in ms]
    ss,cc=balance(p,init,[len(a) for a in nn],40,.35 if c!=10 else .2)
    for m,q,a in zip(ms,cc,nn):
        MOD[m['id']]=dict(ch=c,title=m.get('title') or m.get('name'),poly=q,ids=a)
        ii=q.buffer(-min(5,math.sqrt(q.area)*.06));bx=ii.bounds;pts=[]
        while len(pts)<len(a):
            r=(random.uniform(bx[0],bx[2]),random.uniform(bx[1],bx[3]))
            if ii.contains(Point(r)):pts.append(r)
        for _ in range(12):
            pts=[(z.centroid.x,z.centroid.y) if not z.is_empty else p0 for z,p0 in zip(power(ii,pts,[0]*len(pts)),pts)]
        for i,pt in zip(a,pts):PT[i]=pt
# 组内交换，使有关系的知识点靠近
def cost(i):return sum(math.dist(PT[i],PT[j]) for j in nb.get(i,()))
for r in range(6):
    for m in MOD.values():
        a=m['ids']
        for i in range(len(a)):
            for j in range(i+1,len(a)):
                u,v=a[i],a[j];b=cost(u)+cost(v);PT[u],PT[v]=PT[v],PT[u]
                if cost(u)+cost(v)>b-1e-9:PT[u],PT[v]=PT[v],PT[u]
N={n['id']:n for n in nodes}
def rings(p):
    ps=[p] if p.geom_type=='Polygon' else list(p.geoms)
    return [list(map(lambda q:[round(q[0],2),round(q[1],2)],x.exterior.coords)) for x in ps if not x.is_empty]
def rnd(p,g,r):return p.buffer(-g-r).buffer(r)
west=unary_union([CH[c].buffer(.3) for c in(1,2,3,4,5,8)]);east=unary_union([CH[c].buffer(.3) for c in(6,7,9,10,11,12)])
riv=west.buffer(.5).intersection(east.buffer(.5)); 
cl=west.boundary.intersection(east.buffer(1.5));
cl=linemerge(cl) if cl.geom_type!='LineString' else cl
if cl.geom_type!='LineString':cl=max(cl.geoms,key=lambda l:l.length)
pts=[cl.interpolate(t,normalized=True) for t in np.linspace(0,1,60)];P=np.array([(q.x,q.y) for q in pts])
for _ in range(5):P[1:-1]=(P[:-2]+2*P[1:-1]+P[2:])/4
d0=P[0]-P[4];d1=P[-1]-P[-5];P=np.vstack([P[0]+d0/np.linalg.norm(d0)*150,P,P[-1]+d1/np.linalg.norm(d1)*150])
RIV=LineString(P).buffer(7.5)
out=dict(land=rings(land),river=[[round(a,1),round(b,1)] for a,b in P],
 ch={c:dict(poly=rings(rnd(CH[c].difference(RIV.buffer(3)),2.6,9)),c=[CH[c].representative_point().x,CH[c].centroid.y],cx=[CH[c].centroid.x,CH[c].centroid.y],n=cnt[c]) for c in ids},
 mod={k:dict(ch=m['ch'],title=m['title'],n=len(m['ids']),poly=rings(rnd(m['poly'].difference(RIV.buffer(3)),1.3,4)),c=[m['poly'].centroid.x,m['poly'].centroid.y]) for k,m in MOD.items()},
 pt={i:dict(x=round(p[0],2),y=round(p[1],2),name=N[i]['name'],lv=N[i]['level'],ch=int(N[i]['chapter']),m=N[i][mk],pg=N[i]['sources'][0]['printed'],sec=N[i]['sources'][0]['section']) for i,p in PT.items()},
 edges=[[e['from'],e['type'],e['to']] for e in edges])
br={}
for a in ids:
    for b in ids:
        if a<b and adj(a,b):
            I=CH[a].buffer(1).intersection(CH[b].buffer(1));c=I.centroid
            r=I.minimum_rotated_rectangle.exterior.coords;e=max(zip(r,r[1:]),key=lambda s:math.dist(*s));L=math.dist(*e)
            br[f'{a}-{b}']=[round(c.x,1),round(c.y,1),round(-(e[1][1]-e[0][1])/L,3),round((e[1][0]-e[0][0])/L,3)]
out['bridges']=br
with open(A.out,'w',encoding='utf-8') as f:json.dump(out,f,ensure_ascii=False)
print(f'已写出 {A.out}（shapely {shapely.__version__}，numpy {np.__version__}）')
if A.check:
    old=json.load(open(A.check,encoding='utf-8'));new=json.load(open(A.out,encoding='utf-8'))
    far=max((math.dist((p['x'],p['y']),(new['pt'][i]['x'],new['pt'][i]['y'])) if i in new['pt'] else math.inf) for i,p in old['pt'].items())
    print('与快照完全一致' if old==new else f'与快照不同，知识点最大偏移 {far:.2f}');sys.exit(old!=new)
