/* Constraints drift slowly, then the original ones are put back.
   drift <lambda> <fraction> <curve.csv>
   1500 resets on the original constraints, then 1500 resets during which
   <fraction> of the pairs flip sign one by one. After every reset the state is
   left to settle for another 10N updates with learning off, and the energy of
   that same state is measured on the current and on the original constraints.
   Then: frozen test on the original constraints (200 random states), and
   relearning on them compared with a fresh network. alpha = 1e-6, 30 seeds. */
#include "../switching/net.h"
static rng stream(uint64_t seed, uint64_t tag){ rng a={seed*0x2545F4914F6CDD1DULL+tag*0xD6E8FEB86659FD93ULL+12345}; rng r={nx(&a)}; return r; }
static void mkW(double W[M][M], rng *r){ for(int i=0;i<N;i++)for(int j=i+1;j<N;j++) W[i][j]=W[j][i]=(nx(r)>>63)?1:-1; }
static double test(net *n, double W[M][M], uint64_t seed, int tag){ static net t; t=*n; memcpy(t.W,W,sizeof t.W);
  rng r=stream(seed,1000+tag); double s=0; for(int q=0;q<200;q++) s+=reset_run(&t,&r,0); return s/200; }
static void settle(net *n, rng *r, int *s){
  for(int t=0;t<10*N;t++){ int k=(int)(nx(r)%(uint64_t)N); double h=0;
    for(int j=0;j<N;j++) h+=(n->W[k][j]+n->B[k][j])*s[j];
    s[k]=h>0?1:-1; } }
static double en(double W[M][M], int *s){ double e=0; for(int i=0;i<N;i++)for(int j=i+1;j<N;j++) e-=W[i][j]*s[i]*s[j]; return e; }
#define T 3000
int main(int argc,char**argv){
  if(argc!=4){ fprintf(stderr,"usage: %s lambda fraction curve.csv\n",argv[0]); return 1; }
  N=100; A=1e-6; CHECK=0; SELF=0; LAM=atof(argv[1]); double frac=atof(argv[2]); int S=30, at[4]={1,50,200,1500};
  static net n,z,fresh; static double W0[M][M],Wd[M][M]; static double cur[T],org[T],ncur[T],norg[T];
  double learned=0,frozen=0,never=0,now=0,old_[4]={0},new_[4]={0}; int better=0;
  for(int sd=0;sd<S;sd++){
    rng w=stream(sd,1); mkW(W0,&w); memset(&n,0,sizeof n); memcpy(n.W,W0,sizeof n.W);
    rng r=stream(sd,3), dr=stream(sd,4), se=stream(sd,6), nr=stream(sd,7);
    int P=N*(N-1)/2, K=(int)(frac*P), done=0, m=0; static int ord[20000][2];
    for(int i=0;i<N;i++)for(int j=i+1;j<N;j++){ord[m][0]=i;ord[m][1]=j;m++;}
    for(int k=0;k<K;k++){ int x=k+(int)(nx(&dr)%(uint64_t)(P-k)); int i=ord[x][0],j=ord[x][1]; ord[x][0]=ord[k][0];ord[x][1]=ord[k][1];ord[k][0]=i;ord[k][1]=j; }
    for(int q=0;q<T;q++){
      if(q==1500) learned+=test(&n,W0,sd,0)/S;
      if(q>=1500){ int upto=(int)((long)K*(q-1499)/1500); for(;done<upto;done++){ int i=ord[done][0],j=ord[done][1]; n.W[i][j]*=-1; n.W[j][i]=n.W[i][j]; } }
      reset_run(&n,&r,1);
      int s[M]; memcpy(s,n.s,sizeof s); settle(&n,&se,s); cur[q]+=en(n.W,s)/S; org[q]+=en(W0,s)/S;
      static net b; memset(b.B,0,sizeof b.B); memcpy(b.W,n.W,sizeof b.W);
      for(int i=0;i<N;i++) s[i]=(nx(&nr)>>63)?1:-1;
      settle(&b,&nr,s); ncur[q]+=en(n.W,s)/S; norg[q]+=en(W0,s)/S;
    }
    memcpy(Wd,n.W,sizeof Wd); now+=test(&n,Wd,sd,0)/S;
    double e=test(&n,W0,sd,0); memset(&z,0,sizeof z); double ne=test(&z,W0,sd,0); frozen+=e/S; never+=ne/S; if(e<ne) better++;
    fresh=z; memcpy(n.W,W0,sizeof n.W); memcpy(fresh.W,W0,sizeof fresh.W);
    rng r1=stream(sd,5), r2=stream(sd,5);
    for(int q=1,k=0;q<=1500;q++){ reset_run(&n,&r1,1); reset_run(&fresh,&r2,1);
      if(k<4&&q==at[k]){ old_[k]+=test(&n,W0,sd,0)/S; new_[k]+=test(&fresh,W0,sd,0)/S; k++; } }
  }
  FILE *f=fopen(argv[3],"w"); fprintf(f,"reset,current,original,nolearn_current,nolearn_original\n");
  for(int q=0;q<T;q++) fprintf(f,"%d,%.3f,%.3f,%.3f,%.3f\n",q+1,cur[q],org[q],ncur[q],norg[q]); fclose(f);
  printf("lambda=%g fraction=%g | original: before drift %.1f, put back (frozen) %.1f, never %.1f, better than never %d/30 | current after drift %.1f\n",LAM,frac,learned,frozen,never,better,now);
  for(int k=0;k<4;k++) printf("  relearn %4d resets: old memory %.1f  fresh %.1f\n",at[k],old_[k],new_[k]);
  return 0; }
