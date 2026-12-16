#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <math.h>
#define N 100
typedef struct{uint64_t s;}R;
static uint64_t nx(R*r){uint64_t z=(r->s+=0x9E3779B97F4A7C15ULL);z=(z^(z>>30))*0xBF58476D1CE4E5B9ULL;z=(z^(z>>27))*0x94D049BB133111EBULL;return z^(z>>31);}
static float W[N][N],L[N][N];static int s[N];
static double energy(void){double e=0;for(int i=0;i<N;i++)for(int j=i+1;j<N;j++)e-=W[i][j]*s[i]*s[j];return e;}
static void relax(R*r){int p[N];float h[N];for(int i=0;i<N;i++){s[i]=(nx(r)&1)?1:-1;p[i]=i;}
 for(int i=0;i<N;i++){float x=0;for(int j=0;j<N;j++)x+=(W[i][j]+L[i][j])*s[j];h[i]=x;}
 for(int sw=0;sw<50;sw++){for(int i=N-1;i>0;i--){int j=nx(r)%(i+1),t=p[i];p[i]=p[j];p[j]=t;}
  int ch=0;for(int q=0;q<N;q++){int i=p[q];int v=h[i]>0?1:h[i]<0?-1:s[i];if(v!=s[i]){s[i]=v;ch++;for(int k=0;k<N;k++)h[k]+=(W[k][i]+L[k][i])*2*v;}}
  if(!ch)break;}}
static void learn(float a,float lam,float clip){for(int i=0;i<N;i++)for(int j=0;j<N;j++){if(i==j)continue;float v=(1-lam)*L[i][j]+a*s[i]*s[j];if(clip>0){if(v>clip)v=clip;if(v<-clip)v=-clip;}L[i][j]=v;}}
static void initW(R*r){for(int i=0;i<N;i++){W[i][i]=0;for(int j=i+1;j<N;j++)W[i][j]=W[j][i]=(nx(r)&1)?1:-1;}}
static void flip(R*r,float p,float(*M)[N],int neg_only){int n=N*(N-1)/2,k=(int)(p*n+0.5),m=0;static int I[N*N],J[N*N];for(int i=0;i<N;i++)for(int j=i+1;j<N;j++){I[m]=i;J[m]=j;m++;}
 for(int q=0;q<k;q++){int t=q+nx(r)%(n-q),a=I[t],b=J[t];I[t]=I[q];J[t]=J[q];I[q]=a;J[q]=b;M[a][b]=-M[a][b];M[b][a]=-M[b][a];}}
int main(){
 struct{const char*n;float a,lam,clip;}rule[]={{"unbounded",1e-3,0,0},{"clip1.5",1e-3,0,1.5},{"clip0.5",1e-3,0,0.5},{"decay_k1.5",1e-3,1e-3/1.5,0},{"decay_k0.5",1e-3,2e-3,0},{"decay_k0.1",1e-3,1e-2,0},{"nolearn",0,0,0}};
 float ps[]={0.1,0.25,0.5};
 printf("A) constraint change at round 1500; mean true energy, last 500 rounds, 30 seeds\n");
 for(int u=0;u<7;u++){for(int pi=0;pi<3;pi++){double pre=0,res[3]={0};double d=0,d2=0;
   for(int seed=0;seed<30;seed++){double g3[3];for(int g=0;g<3;g++){R rw={seed*7919+1},rs={seed*104729+5},rf={seed*31+9};initW(&rw);memset(L,0,sizeof L);double e=0,ep=0;
      for(int t=0;t<3000;t++){if(t==1500){flip(&rf,ps[pi],W,0);if(g==2)memset(L,0,sizeof L);}relax(&rs);double en=energy();if(t>=1400&&t<1500)ep+=en/100;if(t>=2500)e+=en/500;
        if(rule[u].a>0&&!(g==1&&t>=1500))learn(rule[u].a,rule[u].lam,rule[u].clip);}
      g3[g]=e;res[g]+=e/30;if(g==0)pre+=ep/30;}
     double x=g3[0]-g3[1];d+=x;d2+=x*x;}
   double m=d/30,se=sqrt((d2/30-m*m)/29);
   printf("%-11s p=%.2f before=%.1f continue=%.1f freeze=%.1f reset=%.1f cont-freeze=%.1f±%.1f\n",rule[u].n,ps[pi],pre,res[0],res[1],res[2],m,1.96*se);fflush(stdout);}}
 printf("B) outside edit of learned weights at round 1500 (sign-reverse fraction q of L); constraints unchanged\n");
 float qs[]={0.1,0.25,0.5};
 for(int u=0;u<5;u++){for(int qi=0;qi<3;qi++){double agr[2]={0},en[2]={0},pre=0;
   for(int seed=0;seed<30;seed++)for(int g=0;g<2;g++){R rw={seed*7919+1},rs={seed*104729+5},rf={seed*31+9};initW(&rw);memset(L,0,sizeof L);static float L0[N][N];double e=0,ep=0;
      for(int t=0;t<3000;t++){if(t==1500){memcpy(L0,L,sizeof L);flip(&rf,qs[qi],L,0);}relax(&rs);double v=energy();if(t>=1400&&t<1500)ep+=v/100;if(t>=2500)e+=v/500;if(!(g==1&&t>=1500))learn(rule[u].a,rule[u].lam,rule[u].clip);}
      double a=0,n=0;for(int i=0;i<N;i++)for(int j=i+1;j<N;j++){a+=(L[i][j]*L0[i][j]>0);n++;}
      agr[g]+=a/n/30;en[g]+=e/30;if(g==0)pre+=ep/30;}
   printf("%-11s q=%.2f before=%.1f | keep-learning: E=%.1f sign-agreement=%.3f | frozen: E=%.1f sign-agreement=%.3f\n",rule[u].n,qs[qi],pre,en[0],agr[0],en[1],agr[1]);fflush(stdout);}}
}
