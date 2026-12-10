// Determinism on real increments: the same fused sliding update in (a) the wrapping integer ring Z/2^64 and
// (b) IEEE double, compiled with different compilers/flags/targets. Prints one FNV-1a hash over all window states
// for each arithmetic. Integer hashes must agree everywhere; double hashes are free to differ.
#include <stdint.h>
#include <stddef.h>
#define MAXDIM 4096
static int D, N; static size_t off[16];
static uint64_t ti[MAXDIM], pwi[MAXDIM], pli[MAXDIM], bi[16][16];
static double td[MAXDIM], pwd[MAXDIM], pld[MAXDIM], bd[16][16];

#define DEFINE_INGEST(T, t, pw, pl, binom, NAME) \
static void powers_##NAME(const T*v,T*buf){ \
  for(int i=0;i<D;i++) buf[off[0]+i]=v[i]; \
  for(int k=2;k<=N;k++){ size_t pn=off[k-1]-off[k-2]; \
    for(size_t a=0;a<pn;a++) for(int b=0;b<D;b++) buf[off[k-1]+a*D+b]=buf[off[k-2]+a]*v[b]; } } \
static void ingest_##NAME(const T*r,const T*l){ \
  powers_##NAME(r,pw); \
  for(int m=N;m>=1;m--){ size_t len=off[m]-off[m-1]; \
    for(size_t i=0;i<len;i++) t[off[m-1]+i]+=pw[off[m-1]+i]; \
    for(int k=1;k<m;k++){ size_t la=off[k]-off[k-1], lb=off[m-k]-off[m-k-1]; T c=binom[m][k]; \
      for(size_t a=0;a<la;a++){ T cx=c*t[off[k-1]+a]; for(size_t b=0;b<lb;b++) t[off[m-1]+a*lb+b]+=cx*pw[off[m-k-1]+b]; } } } \
  powers_##NAME(l,pl); \
  for(int m=N;m>=1;m--){ size_t len=off[m]-off[m-1]; \
    for(size_t i=0;i<len;i++) t[off[m-1]+i]+=pl[off[m-1]+i]; \
    for(int j=1;j<m;j++){ size_t la=off[j]-off[j-1], lb=off[m-j]-off[m-j-1]; T c=binom[m][j]; \
      for(size_t a=0;a<la;a++){ T cx=c*pl[off[j-1]+a]; for(size_t b=0;b<lb;b++) t[off[m-1]+a*lb+b]+=cx*t[off[m-j-1]+b]; } } } }
DEFINE_INGEST(uint64_t, ti, pwi, pli, bi, int)
DEFINE_INGEST(double, td, pwd, pld, bd, dbl)

static uint64_t fnv_bytes(uint64_t h, const unsigned char*p, size_t n){ for(size_t i=0;i<n;i++){ h^=p[i]; h*=1099511628211ULL; } return h; }
uint64_t out_hash_int, out_hash_dbl; double out_max_abs_dbl;

void run(const int64_t*inc, long T, int d, int n, int W){
  D=d; N=n; size_t sz=1,acc=0; off[0]=0; for(int k=1;k<=N;k++){ sz*=D; acc+=sz; off[k]=acc; }
  for(size_t i=0;i<acc;i++){ ti[i]=0; td[i]=0.0; }
  for(int i=0;i<=N;i++){ bi[i][0]=1; bd[i][0]=1.0; for(int j=1;j<=i;j++){ bi[i][j]=bi[i-1][j-1]+(j<=i-1?bi[i-1][j]:0); bd[i][j]=(double)bi[i][j]; } }
  uint64_t hi=1469598103934665603ULL, hd=1469598103934665603ULL; double mx=0;
  uint64_t ri[16], li[16]; double rd[16], ld[16];
  for(long k=0;k<T;k++){
    for(int c=0;c<D;c++){ int64_t x=inc[k*D+c]; int64_t o=(k>=W)?inc[(k-W)*D+c]:0;
      ri[c]=(uint64_t)x; li[c]=(uint64_t)0-(uint64_t)o; rd[c]=(double)x; ld[c]=-(double)o; }
    ingest_int(ri,li); ingest_dbl(rd,ld);
    hi=fnv_bytes(hi,(const unsigned char*)ti,acc*8); hd=fnv_bytes(hd,(const unsigned char*)td,acc*8);
  }
  for(size_t i=0;i<acc;i++){ double a=td[i]<0?-td[i]:td[i]; if(a>mx) mx=a; }
  out_hash_int=hi; out_hash_dbl=hd; out_max_abs_dbl=mx;
}

#ifdef WASM
void* memset(void*d,int c,size_t n){ unsigned char*p=d; while(n--) *p++=(unsigned char)c; return d; }
void* memcpy(void*d,const void*s,size_t n){ unsigned char*p=d; const unsigned char*q=s; while(n--) *p++=*q++; return d; }
void* memmove(void*d,const void*s,size_t n){ unsigned char*p=d; const unsigned char*q=s; if(p<q){ while(n--) *p++=*q++; } else { p+=n; q+=n; while(n--) *--p=*--q; } return d; }
static int64_t buf[2*4*1000000];
int64_t* inbuf(void){ return buf; }
uint64_t hint(void){ return out_hash_int; } uint64_t hdbl(void){ return out_hash_dbl; }
void go(long T,int d,int n,int W){ run(buf,T,d,n,W); }
#else
#include <stdio.h>
#include <stdlib.h>
int main(int argc,char**argv){
  FILE*f=fopen(argv[1],"rb"); int d=atoi(argv[2]),n=atoi(argv[3]),W=atoi(argv[4]); long T=atol(argv[5]);
  int64_t*inc=malloc((size_t)T*d*8); long got=fread(inc,8,(size_t)T*d,f)/d; fclose(f); if(got<T) T=got;
  run(inc,T,d,n,W);
  printf("%ld %d %d %d int=%016llx dbl=%016llx\n",T,d,n,W,(unsigned long long)out_hash_int,(unsigned long long)out_hash_dbl);
  return 0;
}
#endif
