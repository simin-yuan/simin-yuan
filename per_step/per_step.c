/* Constraint change with learning at EVERY state update (accumulation rule as in the
   published SO-scaled-up code: learned += a * s s^T after each update; no self-weights here).
   N nodes, W=+-1 symmetric, zero diagonal; 10N random asynchronous updates per reset;
   1500 resets, flip 25% of constraints, 1500 more. Energy = -1/2 s'Ws, constraints only.
   Exploratory check, not preregistered.
   build: gcc -O3 -march=native -o per_step per_step.c -lm
   run:   ./per_step N a lambda seeds [check] [self]
            'self' also learns self-weights, as the published outer-product update does                                          */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <math.h>
#define M 200
#define R 1500
typedef struct { uint64_t s; } rng;
static uint64_t nx(rng *r){ uint64_t z=(r->s+=0x9E3779B97F4A7C15ULL); z=(z^(z>>30))*0xBF58476D1CE4E5B9ULL;
  z=(z^(z>>27))*0x94D049BB133111EBULL; return z^(z>>31); }
typedef struct { double W[M][M], B[M][M], T[M][M], g[M], ST[M], D; int s[M]; } net;
static int N, CHECK, SELF; static double A, LAM; static double maxdev=0;
static double L2[M][M];               /* brute-force copy, only with 'check' */
static double energy(net *n){ double e=0; for(int i=0;i<N;i++)for(int j=i+1;j<N;j++) e-=n->W[i][j]*n->s[i]*n->s[j]; return e; }
static double reset_run(net *n, rng *r, int learn){
  for(int i=0;i<N;i++) n->s[i]=(nx(r)>>63)?1:-1;
  memset(n->T,0,sizeof n->T);
  for(int i=0;i<N;i++){ double g=0; for(int j=0;j<N;j++) g+=(n->W[i][j]+n->B[i][j])*n->s[j]; n->g[i]=g; n->ST[i]=0; }
  if(CHECK) memcpy(L2,n->B,sizeof L2);
  double a = learn?A:0.0; int steps=10*N;
  for(int t=0;t<steps;t++){
    int k=(int)(nx(r)%(uint64_t)N);
    double h=n->g[k]+a*n->s[k]*((double)(N-1)*t-n->ST[k]) + (SELF?(n->D+a*t)*n->s[k]:0.0);
    if(CHECK){ double h2=0; for(int j=0;j<N;j++) h2+=(n->W[k][j]+L2[k][j])*n->s[j];
               if(SELF) h2+=(n->D+a*t)*n->s[k];
               if(fabs(h-h2)>maxdev) maxdev=fabs(h-h2); }
    int v = h>0 ? 1 : -1;
    if(v!=n->s[k]){
      int old=n->s[k]; double gk=0, nt=0;
      for(int j=0;j<N;j++){ if(j==k) continue;
        double was=n->B[k][j], dt=t-n->T[k][j];
        double nw=was+a*old*n->s[j]*dt;
        n->B[k][j]=n->B[j][k]=nw; n->ST[j]+=t-n->T[j][k]; n->T[k][j]=n->T[j][k]=t;
        n->g[j]+=(n->W[j][k]+nw)*v-(n->W[j][k]+was)*old;
        gk+=(n->W[k][j]+nw)*n->s[j]; nt+=t; }
      n->s[k]=v; n->g[k]=gk; n->ST[k]=nt;
    }
    if(CHECK && learn) for(int i=0;i<N;i++)for(int j=0;j<N;j++) if(i!=j) L2[i][j]+=A*n->s[i]*n->s[j];
  }
  for(int i=0;i<N;i++)for(int j=0;j<N;j++) if(i!=j){
    n->B[i][j]+=a*n->s[i]*n->s[j]*(steps-n->T[i][j]); n->B[i][j]*=(1.0-(learn?LAM:0.0)); }
  n->D=(n->D+a*steps)*(1.0-(learn?LAM:0.0));
  return energy(n);
}
int main(int argc,char**argv){
  if(argc<5) return 2;
  N=atoi(argv[1]); A=atof(argv[2]); LAM=atof(argv[3]); int S=atoi(argv[4]); CHECK=argc>5 && !strcmp(argv[5],"check"); SELF=argc>5 && !strcmp(argv[argc-1],"self");
  static net base, n; double sum[6]={0}, same=0, nres=CHECK?20:R;
  for(int sd=0;sd<S;sd++){
    rng r={1000003ULL*(sd+1)}; memset(&base,0,sizeof base);
    for(int i=0;i<N;i++)for(int j=i+1;j<N;j++) base.W[i][j]=base.W[j][i]=(nx(&r)>>63)?1:-1;
    double e=0; for(int q=0;q<nres;q++){ double v=reset_run(&base,&r,1); if(q>=nres-100) e+=v; }
    sum[0]+=e/(nres<100?nres:100);
    for(int i=0;i<N;i++)for(int j=i+1;j<N;j++) if((nx(&r)%10000)<2500){ base.W[i][j]*=-1; base.W[j][i]=base.W[i][j]; }
    double m[4];
    for(int g=0;g<4;g++){            /* 0 continue, 1 freeze, 2 erase+learn, 3 never learn */
      n=base; if(g>=2) { memset(n.B,0,sizeof n.B); n.D=0; }
      rng rr=r; double x=0;
      for(int q=0;q<nres;q++){ double v=reset_run(&n,&rr,g==0||g==2); if(q>=nres-100) x+=v; }
      m[g]=x/(nres<100?nres:100); sum[g+1]+=m[g];
    }
    if(fabs(m[0]-m[1])<1e-9) same+=1;
  }
  if(CHECK) printf("check N=%d a=%g: max |lazy - brute force| activation = %g\n",N,A,maxdev);
  else printf("%d,%g,%g,%d,%.1f,%.1f,%.1f,%.1f,%.1f,%d\n",N,A,LAM,S,sum[0]/S,sum[1]/S,sum[2]/S,sum[3]/S,sum[4]/S,(int)same);
  return 0;
}
