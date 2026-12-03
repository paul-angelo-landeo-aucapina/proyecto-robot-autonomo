// 2-layer grid A* with 45-degree turn limit, via moves. Layer 0=F.Cu, 1=B.Cu.  gcc -O2 -shared -fPIC astar.c -o _astar.so
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
typedef struct { float f; float g; int32_t s; } HN;
static HN *heap; static int hn, hcap;
static void hpush(float f, float g, int32_t s){
  if(hn>=hcap){ hcap*=2; heap=realloc(heap,sizeof(HN)*hcap);} int i=hn++;
  while(i>0){int p=(i-1)/2; if(heap[p].f<=f)break; heap[i]=heap[p]; i=p;} heap[i].f=f; heap[i].g=g; heap[i].s=s; }
static HN hpop(void){ HN top=heap[0]; HN last=heap[--hn]; int i=0;
  while(1){int c=2*i+1; if(c>=hn)break; if(c+1<hn&&heap[c+1].f<heap[c].f)c++; if(heap[c].f>=last.f)break; heap[i]=heap[c]; i=c;}
  if(hn>0)heap[i]=last; return top; }
static float gbias=0.0f;
void set_bias(float b){ gbias=b; }
static const int DX[8]={1,1,0,-1,-1,-1,0,1}, DY[8]={0,1,1,1,0,-1,-1,-1};
// returns number of path points written to out (l,x,y triples), or -1 if no path
int route(int nx,int ny,const uint8_t*blocked,const float*softc,const float*vsoft,const uint8_t*viaok,const uint8_t*target,
          int sx,int sy,int sl,float via_cost,float bend,float fmult,
          int tx0,int tx1,int ty0,int ty1,int*out,int maxout,int max_exp){
  long plane=(long)nx*ny; long ns=2*plane*9;
  float*dist=malloc(sizeof(float)*ns); int32_t*par=malloc(sizeof(int32_t)*ns);
  for(long i=0;i<ns;i++){dist[i]=1e30f;par[i]=-1;}
  hcap=1<<16; heap=malloc(sizeof(HN)*hcap); hn=0;
  #define SID(l,x,y,d) ((((long)(l)*ny+(y))*nx+(x))*9+(d))
  long s0=SID(sl,sx,sy,8); dist[s0]=0; hpush(0,0,(int32_t)s0);
  long found=-1; long expn=0;
  while(hn>0){
    HN cur=hpop(); long s=cur.s; if(cur.g>dist[s]+1e-4f)continue;
    float g=dist[s];
    int d=s%9; long c=s/9; int x=c%nx; long r=c/nx; int y=r%ny; int l=r/ny;
    if(target[l*plane+(long)y*nx+x] && !(x==sx&&y==sy&&l==sl)){found=s;break;}
    if(++expn>max_exp)break;
    float mul=(l==0)?fmult:1.0f;
    for(int nd=0;nd<8;nd++){
      if(d!=8){int t=(nd-d)&7; if(!(t==0||t==1||t==7))continue;}
      int xx=x+DX[nd], yy=y+DY[nd]; if(xx<0||yy<0||xx>=nx||yy>=ny)continue;
      if(blocked[l*plane+(long)yy*nx+xx])continue;
      if(DX[nd]&&DY[nd]){ if(blocked[l*plane+(long)y*nx+xx]||blocked[l*plane+(long)yy*nx+x])continue; }
      float step=((DX[nd]&&DY[nd])?1.41421356f:1.0f)*mul;
      step+=softc[l*plane+(long)yy*nx+xx];
      if(gbias>0.0f){ if(l==0&&DX[nd]&&!DY[nd])step+=gbias; if(l==1&&DY[nd]&&!DX[nd])step+=gbias; }
      if(d!=8&&nd!=d)step+=bend;
      float ng=g+step; long ns2=SID(l,xx,yy,nd);
      if(ng<dist[ns2]){dist[ns2]=ng;par[ns2]=(int32_t)s;
        int ddx=0,ddy=0; if(xx<tx0)ddx=tx0-xx; else if(xx>tx1)ddx=xx-tx1; if(yy<ty0)ddy=ty0-yy; else if(yy>ty1)ddy=yy-ty1;
        float mn=ddx<ddy?ddx:ddy, mx=ddx<ddy?ddy:ddx; float h=(mx-mn)+1.41421356f*mn;
        hpush(ng+h,ng,(int32_t)ns2);}
    }
    // via
    if(viaok[(long)y*nx+x] && !blocked[(1-l)*plane+(long)y*nx+x]){
      long ns2=SID(1-l,x,y,8); float ng=g+via_cost+vsoft[(long)y*nx+x];
      if(ng<dist[ns2]){dist[ns2]=ng;par[ns2]=(int32_t)s;
        int ddx=0,ddy=0; if(x<tx0)ddx=tx0-x; else if(x>tx1)ddx=x-tx1; if(y<ty0)ddy=ty0-y; else if(y>ty1)ddy=y-ty1;
        float mn=ddx<ddy?ddx:ddy, mx=ddx<ddy?ddy:ddx; float h=(mx-mn)+1.41421356f*mn;
        hpush(ng+h,ng,(int32_t)ns2);}
    }
  }
  int n=-1;
  if(found>=0){ int cnt=0; long s=found; while(s>=0){cnt++; s=par[s];}
    if(cnt<=maxout){ n=cnt; s=found; int i=cnt-1; while(s>=0){ int d=s%9; long c=s/9; int x=c%nx; long r=c/nx; int y=r%ny; int l=r/ny; out[3*i]=l;out[3*i+1]=x;out[3*i+2]=y; i--; s=par[s]; (void)d;} } }
  free(dist);free(par);free(heap); return n;
}

// connected components over 2 layers (8-neighbour in layer; via link where vialink[cell] and both free)
int label2(int nx,int ny,const uint8_t*free_,const uint8_t*vialink,int32_t*lab){
  long plane=(long)nx*ny; long n=2*plane; for(long i=0;i<n;i++)lab[i]=0;
  int32_t*stack=malloc(sizeof(int32_t)*n); int cur=0;
  for(long s=0;s<n;s++){ if(!free_[s]||lab[s])continue; cur++; long sp=0; stack[sp++]=(int32_t)s; lab[s]=cur;
    while(sp>0){ long c=stack[--sp]; int l=c/plane; long r=c%plane; int y=r/nx,x=r%nx;
      for(int dy=-1;dy<=1;dy++)for(int dx=-1;dx<=1;dx++){ if(!dx&&!dy)continue; int xx=x+dx,yy=y+dy; if(xx<0||yy<0||xx>=nx||yy>=ny)continue;
        long q=l*plane+(long)yy*nx+xx; if(free_[q]&&!lab[q]){lab[q]=cur;stack[sp++]=(int32_t)q;} }
      if(vialink[r]){ long q=(1-l)*plane+r; if(free_[q]&&!lab[q]){lab[q]=cur;stack[sp++]=(int32_t)q;} } } }
  free(stack); return cur; }
