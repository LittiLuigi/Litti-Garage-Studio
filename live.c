/* Stereo, 44100 Hz. One independent processor per track. */
#include <math.h>
#include <stdint.h>
#include <string.h>
#include <xmmintrin.h>

#define API __declspec(dllexport)
#define RING 44101
#define ROOM 8
#define BANDS 8
#define RAMP 256

/* First four groups of five are normalized biquads, then the FDN gains. */
enum { DAMP=28, VERB, DELAY, RETURN, ECHO, REDUCE, GATE, SIBILANCE,
       THRESH, POWER, ATTACK, RELEASE, LEVEL, CEILING, COUNT };
typedef struct { double x1,x2,y1,y2; } Memory;
typedef struct {
    double p[COUNT], target[COUNT], step[COUNT];
    int initialized, ramp, head, room_pos[ROOM], tap, next_tap, blend;
    Memory filter[4][2];
    float repeats[RING][2], room[ROOM][2500], dark[ROOM];
    double bands[2][BANDS], energy[BANDS+1], smooth[BANDS+1];
    double gate, envelope, deess, low[2], limiter;
} State;

static const int length[ROOM] = {1061,1193,1327,1493,1627,1789,2017,2311};
static const double lp[BANDS] = {.01133,.02254,.04457,.08715,.16672,.30561,.51787,.76756};

API int lgs_size(void) { return (int)sizeof(State); }
API int lgs_count(void) { return COUNT; }

static double biquad(Memory *m,const double *c,double x) {
    double y=c[0]*x+c[1]*m->x1+c[2]*m->x2-c[3]*m->y1-c[4]*m->y2;
    m->x2=m->x1; m->x1=x; m->y2=m->y1; m->y1=y;
    return y;
}

static double follow(double old,double x,double rise,double fall) {
    return old + (x-old)*(x>old ? rise : fall);
}

/* Zero-latency multiband noise attenuation. Stereo-linked envelopes. */
static void quiet(State *s,double *x,double depth) {
    double sum[2]={0,0};
    for (int b=0;b<=BANDS;b++) {
        double band[2];
        for (int ch=0;ch<2;ch++) {
            double lo=0;
            if (b<BANDS) {
                double old=s->bands[ch][b];
                lo=old+lp[b]*(x[ch]-old);
                s->bands[ch][b]=lo;
            }
            band[ch]=b==BANDS ? x[ch] : lo;
            x[ch]-=band[ch];
        }
        double en=band[0]*band[0]+band[1]*band[1];
        s->energy[b]=follow(s->energy[b],en,.018,.00038);
        double attenuation=depth*.000008/(s->energy[b]+.000008);
        s->smooth[b]=follow(s->smooth[b],attenuation,.001,.04);
        for (int ch=0;ch<2;ch++) sum[ch]+=band[ch]*(1-s->smooth[b]);
    }
    x[0]=sum[0]; x[1]=sum[1];
}

/* Eight mutually coupled delay lines, orthogonal reflection and damped feedback. */
static void ambience(State *s,double *x) {
    double *p=s->p, sum=0, left=0, right=0;
    for (int j=0;j<ROOM;j++) {
        double tap=s->room[j][s->room_pos[j]];
        s->dark[j]+=(float)((tap-s->dark[j])*(1-p[DAMP]));
        sum+=s->dark[j];
        left+=(j&2 ? -tap : tap);
        right+=((j+1)&2 ? -tap : tap);
    }
    for (int j=0;j<ROOM;j++) {
        int i=s->room_pos[j];
        double input=x[j&1]*(j&4 ? -.36 : .36);
        s->room[j][i]=(float)(input+(sum*.25-s->dark[j])*p[20+j]);
        s->room_pos[j]=(i+1==length[j]) ? 0 : i+1;
    }
    x[0]+=p[VERB]*left*.55;
    x[1]+=p[VERB]*right*.55;
}

static void settings(State *s,const double *target) {
    if (!s->initialized) {
        memcpy(s->p,target,sizeof(s->p));
        s->gate=s->limiter=1;
        s->tap=s->next_tap=(int)target[DELAY];
        s->initialized=1;
    } else if (memcmp(s->target,target,sizeof(s->target))) {
        s->ramp=RAMP;
        for (int i=0;i<COUNT;i++) s->step[i]=(target[i]-s->p[i])/RAMP;
    }
    memcpy(s->target,target,sizeof(s->target));
}

/* Frames interleaved as float32. Never allocates or calls the operating system. */
API void lgs_process(State *s,float *audio,int frames,const double *params) {
    unsigned int previous=_mm_getcsr();
    _mm_setcsr(previous | 0x8040); /* Flush denormals on very quiet tails. */
    settings(s,params);
    double *p=s->p;
    for (int n=0;n<frames;n++) {
        if (s->ramp) {
            for (int i=0;i<COUNT;i++) p[i]+=s->step[i];
            if (!--s->ramp) memcpy(p,s->target,sizeof(s->p));
        }
        double x[2]={audio[2*n],audio[2*n+1]};
        for (int ch=0;ch<2;ch++) x[ch]=biquad(&s->filter[0][ch],p,x[ch]);
        if (p[REDUCE]>0) quiet(s,x,p[REDUCE]);
        double amplitude=fmax(fabs(x[0]),fabs(x[1]));
        s->gate=follow(s->gate,amplitude>=p[GATE] ? 1 : .10,.006,.00012);
        double high[2];
        for (int ch=0;ch<2;ch++) {
            x[ch]*=s->gate;
            for (int k=1;k<4;k++) x[ch]=biquad(&s->filter[k][ch],p+5*k,x[ch]);
            s->low[ch]+=.53*(x[ch]-s->low[ch]);
            high[ch]=x[ch]-s->low[ch];
        }
        double sib=fmax(fabs(high[0]),fabs(high[1]));
        s->deess=follow(s->deess,sib,.04,.0007);
        double amount=p[SIBILANCE]*s->deess/(s->deess+.035);
        for (int ch=0;ch<2;ch++) x[ch]-=amount*high[ch];
        amplitude=fmax(fabs(x[0]),fabs(x[1]));
        s->envelope=follow(s->envelope,amplitude,p[ATTACK],p[RELEASE]);
        double comp=(p[POWER]>0 && s->envelope>p[THRESH])
                    ? pow(p[THRESH]/s->envelope,p[POWER]) : 1;
        for (int ch=0;ch<2;ch++) x[ch]*=comp*p[LEVEL];

        int requested=(int)s->target[DELAY];
        if (!s->blend && s->tap!=requested) { s->next_tap=requested; s->blend=RAMP; }
        int a=(s->head+RING-s->tap)%RING, b=(s->head+RING-s->next_tap)%RING;
        double echo[2];
        for (int ch=0;ch<2;ch++) {
            double value=s->repeats[b][ch];
            echo[ch]=value+(s->repeats[a][ch]-value)*s->blend/RAMP;
            s->repeats[s->head][ch]=(float)(x[ch]+echo[ch]*p[RETURN]);
        }
        if (s->blend && !--s->blend) s->tap=s->next_tap;
        s->head=(s->head+1)%RING;
        ambience(s,x);
        for (int ch=0;ch<2;ch++) x[ch]+=echo[ch]*p[ECHO];

        amplitude=fmax(fabs(x[0]),fabs(x[1]));
        double cap=p[CEILING];
        double limit=(cap>0 && amplitude>cap) ? cap/amplitude : 1;
        s->limiter=fmin(limit,s->limiter+.0004*(1-s->limiter));
        for (int ch=0;ch<2;ch++) audio[2*n+ch]=(float)(x[ch]*s->limiter);
    }
    _mm_setcsr(previous);
}
