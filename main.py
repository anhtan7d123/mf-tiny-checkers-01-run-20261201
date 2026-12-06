import json,os,urllib.request as U
URL=os.environ["MAKEFUN_ENV_URL"]
SQ=["abcdefgh"[(i%4)*2+(i//4)%2]+str(i//4+1)for i in range(32)]
ADJ=[]
for i in range(32):
 r,f=i//4,(i%4)*2+(i//4)%2;d=[]
 for dr in(1,-1):
  for df in(-1,1):
   nr,nf=r+dr,f+df
   if 0<=nr<8 and 0<=nf<8:
    jr,jf=r+2*dr,f+2*df
    d.append((dr,nr*4+nf//2,jr*4+jf//2 if 0<=jr<8 and 0<=jf<8 else -1))
 ADJ.append(tuple(d))
DIRS={"b":1,"w":-1,"B":0,"W":0}
OPP={"b":("w","W"),"w":("b","B")}
EDGE={0,7,8,15,16,23,24,31}
CTR={9,10,13,14,17,18,21,22}
def post(p,b):
 req=U.Request(URL+p,data=json.dumps(b).encode(),headers={"content-type":"application/json"})
 with U.urlopen(req)as r:return json.load(r)
def gen_caps(b,side):
 opp,res=OPP[side],[]
 def dfs(pos,pc,path,cs,bd):
  rd,found=DIRS[pc],False
  for dr,ni,ji in ADJ[pos]:
   if ji!=-1 and(rd==0 or dr==rd)and bd[ni]in opp and bd[ji]=="."and ni not in cs:
    found=True;nb=bd[:];nb[pos]=nb[ni]="."
    pr=(pc=="b"and ji>=28)or(pc=="w"and ji<4)
    npc=pc.upper()if pr else pc;nb[ji]=npc
    if pr:res.append((nb,path+SQ[ji]))
    else:dfs(ji,npc,path+SQ[ji],cs|{ni},nb)
  if not found and len(path)>2:res.append((bd,path))
 for i,pc in enumerate(b):
  if pc.lower()==side:dfs(i,pc,SQ[i],set(),b)
 return res
def gen_steps(b,side):
 res=[]
 for i,pc in enumerate(b):
  if pc.lower()==side:
   rd=DIRS[pc]
   for dr,ni,_ in ADJ[i]:
    if(rd==0 or dr==rd)and b[ni]==".":
     nb=b[:];nb[i]="."
     nb[ni]=pc.upper()if(pc=="b"and ni>=28)or(pc=="w"and ni<4)else pc
     res.append((nb,SQ[i]+SQ[ni]))
 return res
def gen_moves(b,side):
 c=gen_caps(b,side)
 return(c,True)if c else(gen_steps(b,side),False)
def ev(b,side):
 sb=sw=nb=nw=0
 for i,pc in enumerate(b):
  if pc==".":continue
  r=i//4;c=6 if i in CTR else(-4 if i in EDGE else 0)
  if pc=="b":
   nb+=1;sb+=100+r*3+c+(10 if r==0 else 0)+(12 if r==6 else 0)
  elif pc=="B":
   nb+=1;sb+=165+c*2
  elif pc=="w":
   nw+=1;sw+=100+(7-r)*3+c+(10 if r==7 else 0)+(12 if r==1 else 0)
  else:
   nw+=1;sw+=165+c*2
 d=sb-sw
 if nb+nw<18:d+=d*(18-nb-nw)//16
 return(d if side=="b"else -d)+5
INF=999999
TT={}
KL=[None]*20
HIST={}
def search(b,side,depth,a,bt,ncp,nodes):
 if ncp>=40:return 0,None
 nodes[0]+=1
 k=("".join(b),side)
 tt=TT.get(k)
 if tt and tt[0]>=depth:
  f,v,bm=tt[1],tt[2],tt[3]
  if f==0 or(f==1 and v>=bt)or(f==2 and v<=a):return v,bm
 moves,ic=gen_moves(b,side)
 if not moves:return-50000-depth,None
 if depth<=0 and not ic:return ev(b,side),None
 ttm=tt[3]if tt else None
 km=KL[depth]if depth<20 else None
 if len(moves)>1:
  if ic:moves.sort(key=lambda m:(0 if m[1]==ttm else 1,-len(m[1])))
  else:moves.sort(key=lambda m:(0 if m[1]==ttm else(1 if m[1]==km else 2),-HIST.get((side,m[1]),0)))
 bv,bm,oa=-INF,moves[0][1],a
 opp="w"if side=="b"else"b"
 nd=max(0,depth-1)
 nn=0 if ic else ncp+1
 for idx,(nb,ms)in enumerate(moves):
  if idx==0:v=-search(nb,opp,nd,-bt,-a,nn,nodes)[0]
  else:
   r=1 if(not ic and depth>=3 and idx>=3 and ms!=ttm and ms!=km)else 0
   v=-search(nb,opp,nd-r,-a-1,-a,nn,nodes)[0]
   if r and v>a:v=-search(nb,opp,nd,-a-1,-a,nn,nodes)[0]
   if a<v<bt:v=-search(nb,opp,nd,-bt,-a,nn,nodes)[0]
  if v>bv:bv,bm=v,ms
  if v>a:a=v
  if a>=bt:
   if not ic:
    if depth<20:KL[depth]=ms
    hk=(side,ms);HIST[hk]=HIST.get(hk,0)+depth*depth
   break
 if len(TT)>200000:TT.clear()
 TT[k]=(depth,0 if oa<bv<bt else(1 if bv>=bt else 2),bv,bm)
 return bv,bm
def choose(pos,legal):
 if len(legal)==1:return legal[0]
 p=pos.split()
 b,side,ncp=list(p[0]),p[1],int(p[2])
 best,nodes,pv=legal[0],[0],0
 for d in range(1,16):
  if d>=4:
   a,bt=pv-50,pv+50
   v,m=search(b,side,d,a,bt,ncp,nodes)
   if v<=a or v>=bt:v,m=search(b,side,d,-INF,INF,ncp,nodes)
  else:v,m=search(b,side,d,-INF,INF,ncp,nodes)
  pv=v
  if m in legal:best=m
  if nodes[0]>=25000 or abs(v)>40000:break
 return best
while True:
 g=post("/game",{})
 if g["status"]=="done":break
 while g["status"]=="your_move":
  g=post("/move",{"game":g["game"],"move":choose(g["position"],g["legal_moves"])})
