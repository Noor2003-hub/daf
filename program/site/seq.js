// the daf played again in the browser, for songs whose hits were moved, added or removed by hand
const SLOT=.7,EACH=4,step=32;
const pickOne=(t,n)=>((Math.round(t*1000)*7)%n+n)%n;
function run(kit,hits,seconds,gain=1,off=0){  // summing by hand: hundreds of audio nodes would take many seconds
  const n=Math.ceil(seconds*44100),out=new AudioBuffer({length:n,numberOfChannels:2,sampleRate:44100}),len=SLOT*44100|0;
  for(let c=0;c<2;c++){const y=out.getChannelData(c),x=kit.getChannelData(c);
    for(const[t,k,v]of hits){const at=Math.round((t+off)*44100),from=Math.round((k*EACH+pickOne(t,EACH))*SLOT*44100),g=v*gain;for(let i=Math.max(0,-at),e=Math.min(len,n-at,x.length-from);i<e;i++)y[at+i]+=x[from+i]*g}}
  return out}
function attacks(b){const x=b.getChannelData(0),m=x.length/step|0,e=new Float32Array(m);let p=0;for(let i=0;i<m;i++){let s=0;for(let j=0;j<step;j++)s+=x[i*step+j]**2;const l=Math.log1p(300*Math.sqrt(s/step));e[i]=Math.max(0,l-p);p=l}return e}
// how the song's own render sits against this kit: a few ms of shift, and a level for each layer
export function match(kit,hits,own){
  const main=hits.filter(h=>h[1]<2),light=hits.filter(h=>h[1]==2),a=run(kit,main,own.daf.duration),x=attacks(own.daf),y=attacks(a);let best=-1,lag=0;
  for(let l=-28;l<=28;l++){let s=0;for(let i=Math.max(0,l);i<Math.min(x.length,y.length+l);i++)s+=x[i]*y[i-l];if(s>best){best=s;lag=l}}
  const off=lag*step/44100,peak=(b,t)=>{const x=b.getChannelData(0);let p=0;for(let i=Math.max(0,t*44100|0),e=Math.min(x.length,i+2205);i<e;i++)p=Math.max(p,Math.abs(x[i]));return p},
    level=(b,m,hs)=>{const r=hs.map(h=>peak(b,h[0]+off)/(peak(m,h[0])||1)).sort((p,q)=>p-q);return r[r.length>>1]||0},daf=level(own.daf,a,main)||1;
  return{off,daf,light:level(own.light,run(kit,light,own.light.duration),light)||daf}}
export const render=(kit,hits,fit,layer,seconds)=>run(kit,hits.filter(h=>(h[1]==2)==(layer=='light')),seconds,fit[layer],fit.off);
// one hit, to hear it as it is placed
export function tap(c,to,kit,[t,k,v],gain){const s=new AudioBufferSourceNode(c,{buffer:kit}),g=new GainNode(c,{gain:v*gain});s.connect(g).connect(to);s.start(0,(k*EACH+pickOne(t,EACH))*SLOT,SLOT)}
