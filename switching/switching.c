/* Alternating between two constraint sets A and B, and two averaging controls.
   switching <mode> <lambda> <alpha> <block> <total>
     alt   : switch between A and B every <block> resets (run in both orders)
     avg   : learn on (A+B)/2 all the time
     sum   : learn on A+B all the time
     check : lazy weight update against brute force (other arguments as for alt)
   After <total> resets learning and forgetting stop, and the network is tested
   on A and on B from 200 random states. 30 pairs (A,B). Lower energy is better.
   gain = energy of a network that never learned, minus energy after training.
   "both" = pairs better than never learning on A and on B (alt: in both orders). */
#include "net.h"
static rng stream(uint64_t seed, uint64_t tag){ rng a={seed*0x2545F4914F6CDD1DULL+tag*0xD6E8FEB86659FD93ULL+12345}; rng r={nx(&a)}; return r; }
static void mkW(double W[M][M], rng *r){ for(int i=0;i<N;i++)for(int j=i+1;j<N;j++) W[i][j]=W[j][i]=(nx(r)>>63)?1:-1; }
static double test(net *n, double W[M][M], uint64_t seed, int tag){ static net t; t=*n; memcpy(t.W,W,sizeof t.W);
  rng r=stream(seed,1000+tag); double s=0; for(int q=0;q<200;q++) s+=reset_run(&t,&r,0); return s/200; }
int main(int argc,char**argv){
  if(argc!=6){ fprintf(stderr,"usage: %s alt|avg|sum|check lambda alpha block total\n",argv[0]); return 1; }
  const char *mode=argv[1]; N=100; SELF=0; LAM=atof(argv[2]); A=atof(argv[3]);
  int b=atoi(argv[4]), total=atoi(argv[5]), S=30;
  int avg=!strcmp(mode,"avg"), sum=!strcmp(mode,"sum"), alt=!strcmp(mode,"alt");
  CHECK=!strcmp(mode,"check");
  if(!(avg||sum||alt||CHECK) || b<1){ fprintf(stderr,"bad mode or block\n"); return 1; }
  static net n,z; static double WA[M][M],WB[M][M],WM[M][M];
  if(CHECK){ rng w=stream(0,1), r=stream(0,3); mkW(WA,&w); memcpy(n.W,WA,sizeof n.W);
    for(int q=0;q<50;q++) reset_run(&n,&r,1);
    printf("check: largest difference in local field over 50 resets = %g\n",maxdev); return 0; }
  int O=alt?2:1, both=0; double gA=0,gB=0;
  for(int sd=0;sd<S;sd++){ rng wa=stream(sd,1), wb=stream(sd,2); mkW(WA,&wa); mkW(WB,&wb);
    for(int i=0;i<N;i++)for(int j=0;j<N;j++) WM[i][j]=(WA[i][j]+WB[i][j])*(avg?0.5:1.0);
    memset(&z,0,sizeof z); double nA=test(&z,WA,sd,0), nB=test(&z,WB,sd,1); int ok=0;
    for(int o=0;o<O;o++){ memset(&n,0,sizeof n); rng r=stream(sd,3);
      for(int q=0;q<total;q++){
        if(alt) memcpy(n.W,(((q/b)&1)^o)?WB:WA,sizeof n.W); else memcpy(n.W,WM,sizeof n.W);
        reset_run(&n,&r,1); }
      double a=test(&n,WA,sd,0), c=test(&n,WB,sd,1); gA+=(nA-a)/O/S; gB+=(nB-c)/O/S; if(a<nA && c<nB) ok++; }
    both+= ok==O; }
  printf("%s lambda=%g alpha=%.6g block=%d total=%d | gain A %.1f B %.1f | both %d/30\n",mode,LAM,A,b,total,gA,gB,both);
  return 0; }
