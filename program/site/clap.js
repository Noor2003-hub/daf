// where people would clap: with the beat, and quiet when the drums are quiet.
// A song is taken in stretches between its silences: after a stop it may come back at another point of the beat, or at another speed
const mid=a=>[...a].sort((x,y)=>x-y)[a.length>>1],TAU=2*Math.PI;
const turn=(ts,s)=>{let x=0,y=0;for(const t of ts){const p=TAU*t/s;x+=Math.cos(p);y+=Math.sin(p)}return[Math.hypot(x,y)/ts.length,Math.atan2(y,x)/TAU*s]};
const near=(b,to)=>[1/4,1/2,1,2,4].map(k=>b*k).sort((p,q)=>Math.abs(Math.log(p/to))-Math.abs(Math.log(q/to)))[0];
function stretches({hits,bars}){
  const M=hits.filter(h=>h[1]<2).sort((a,b)=>a[0]-b[0]);if(M.length<8||bars.length<3)return null;
  const whole=near(mid(bars.slice(1).map((b,i)=>b-bars[i]))/4,.7),out=[];let cur=[M[0]];
  for(const h of M.slice(1)){if(h[0]-cur.at(-1)[0]>whole*2.2){out.push(cur);cur=[]}cur.push(h)}out.push(cur);
  const segs=out.filter(s=>s.length>=5&&s.at(-1)[0]-s[0][0]>whole*2.5).map(hs=>{
    const T=hs.map(h=>h[0]),a=T[0],z=T.at(-1),mine=bars.filter(b=>b>a-.12&&b<z+.12),steps=mine.slice(1).map((b,i)=>b-mine[i]),beat0=steps.length>1?near(mid(steps)/4,whole):whole;
    // the step (a quarter of a beat) that this stretch's hits sit on
    let st=beat0/4,best=-1;for(const[w,n]of[[.015,Math.min(1500,Math.ceil((z-a)*12))],[.0002,40]]){const c=st;for(let i=-n;i<=n;i++){const s=c*(1+w*i/n),r=turn(T,s)[0]-.03*Math.abs(s/(beat0/4)-1)/.015;if(r>best){best=r;st=s}}}
    const beat=st*4,flat=turn(T,st)[1],knots=[];let last=flat;
    // a live player drifts: follow it a few beats at a time
    for(let c=a;c<=z+beat*4;c+=beat*4){const n=T.filter(t=>Math.abs(t-c)<beat*8);if(n.length>5){const[r,p]=turn(n,st);if(r>.5)last=p+st*Math.round((last-p)/st)}knots.push(last)}
    const even=Math.max(...knots)-Math.min(...knots)<.03,soft=knots.map((_,i)=>{const w=knots.slice(Math.max(0,i-2),i+3);return w.reduce((p,q)=>p+q)/w.length});
    const d=t=>{if(even||knots.length<2)return flat;const x=Math.min(Math.max((t-a)/(beat*4),0),knots.length-1),i=Math.min(x|0,knots.length-2);return soft[i]+(soft[i+1]-soft[i])*(x-i)};
    const step=t=>Math.round((t-d(t))/st),mod=n=>((n%4)+4)%4,vote=[0,0,0,0];for(const b of mine)vote[mod(step(b))]++;
    const shape=o=>{const p=new Array(8).fill(0);for(const[t,k,v]of hs)p[k*4+mod(step(t)-o)]+=v;const l=Math.hypot(...p)||1;return p.map(x=>x/l)};
    return{a,z,beat,st,d,vote,shape,n:hs.length,bars:mine.length||1}});
  if(!segs.length)return null;
  // which of the four steps is the beat: where the bar lines fall, and where the same pattern falls in the rest of the song
  for(const s of segs)s.o=s.vote.indexOf(Math.max(...s.vote));
  for(let r=0;r<3;r++)for(const s of segs){const ref=new Array(8).fill(0);for(const q of segs)if(q!=s)q.shape(q.o).forEach((x,i)=>ref[i]+=x*q.n*(q.vote[q.o]/q.bars));const l=Math.hypot(...ref);const score=o=>s.vote[o]/s.bars+(l?1.6*s.shape(o).reduce((p,x,i)=>p+x*ref[i]/l,0):0);s.o=[0,1,2,3].sort((p,q)=>score(q)-score(p))[0]}
  return{segs,M:M.map(h=>h[0]),whole}}
const run=(s,from,to)=>{const out=[];for(let n=Math.floor((from-s.d(from))/s.st)-4;;n++){if((((n-s.o)%4)+4)%4)continue;const t=n*s.st+s.d(n*s.st);if(t>to)break;if(t>=from)out.push(t)}return out};
// every beat of the song, silences included: the lines of the editor
export function beats(song){const f=stretches(song);if(!f)return[];const out=[];f.segs.forEach((s,i)=>{const from=i?s.a-s.beat*.15:0,to=i<f.segs.length-1?f.segs[i+1].a-f.segs[i+1].beat*.15:song.length??s.z;for(const t of run(s,from,to))if(!out.length||t-out.at(-1)>s.beat*.5)out.push(t)});return out}
export function pulse(song){const f=stretches(song);if(!f)return[];const{segs,M}=f,out=[];
  for(const s of segs){const T=M.filter(t=>t>=s.a&&t<=s.z),gaps=T.slice(1).map((t,i)=>t-T[i]).sort((a,b)=>a-b),usual=gaps[gaps.length*.95|0],hole=Math.min(2.2,Math.max(1.55,1.3*usual/s.beat))*s.beat,holes=T.slice(1).map((t,i)=>[T[i],t]).filter(([a,b])=>b-a>hole);
    for(const t of run(s,s.a-s.beat*.15,s.z+s.beat*.3))if(t>.03&&!holes.some(([a,b])=>t>a+s.beat*.3&&t<b-s.beat*.2))out.push(t)}
  return out}
// the same few claps in a fixed shuffled order, so playing, seeking and saving all sound alike
export const which=(i,n)=>((i*7+(i*i%5))%n+n)%n;
