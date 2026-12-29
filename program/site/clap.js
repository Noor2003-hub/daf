// where people would clap: one steady beat through the whole song, found from the hits the daf plays
export function pulse({hits,bars}){
  const T=hits.map(h=>h[0]).sort((a,b)=>a-b),mid=a=>[...a].sort((x,y)=>x-y)[a.length>>1];if(T.length<8||bars.length<3)return[];
  const bar=mid(bars.slice(1).map((b,i)=>b-bars[i])),beat=[1,2,4,8].map(k=>bar/k).sort((a,b)=>Math.abs(Math.log(a/.7))-Math.abs(Math.log(b/.7)))[0];
  // the step (a quarter of a beat) that most hits sit on
  const turn=(ts,s)=>{let x=0,y=0;for(const t of ts){const p=2*Math.PI*t/s;x+=Math.cos(p);y+=Math.sin(p)}return[Math.hypot(x,y)/ts.length,Math.atan2(y,x)/2/Math.PI*s]};
  let st=beat/4,best=-1;for(const[w,n]of[[.012,1200],[.0001,60]]){const c=st;for(let i=-n;i<=n;i++){const s=c*(1+w*i/n),r=turn(T,s)[0];if(r>best){best=r;st=s}}}
  // how far the song drifts from that step along the way
  const end=T.at(-1),knots=[];let last=turn(T,st)[1];for(let c=T[0];c<=end+beat*4;c+=beat*4){const near=T.filter(t=>Math.abs(t-c)<beat*8);if(near.length>5){const[r,p]=turn(near,st);if(r>.5)last=p+st*Math.round((last-p)/st)}knots.push([c,last])}
  const ds=knots.map(k=>k[1]),even=Math.max(...ds)-Math.min(...ds)<.03,flat=turn(T,st)[1];
  const smooth=ds.map((_,i)=>{const w=ds.slice(Math.max(0,i-2),i+3);return w.reduce((a,b)=>a+b)/w.length}),d=t=>{if(even)return flat;const x=Math.min(Math.max((t-T[0])/(beat*4),0),knots.length-1),i=Math.min(x|0,knots.length-2);return knots.length<2?flat:smooth[i]+(smooth[i+1]-smooth[i])*(x-i)};
  // which of the four steps is the beat: the one the bar lines fall on
  const vote=[0,0,0,0];for(const b of bars)vote[((Math.round((b-d(b))/st)%4)+4)%4]++;const o=vote.indexOf(Math.max(...vote)),out=[];
  for(let n=Math.ceil((T[0]-.08)/st)-4;n*st<end+beat;n++)if(((n%4)+4)%4==o){const t=n*st+d(n*st);if(t>T[0]-.08&&t<end+beat*.6&&t>.03)out.push(t)}
  return out}
// the same steady claps carried on to both ends of the song, and which of them start switched on: all but the ones where the daf stops for a bar or more
export function claps({hits,bars,length}){
  const p=pulse({hits,bars});if(p.length<2)return{all:p,on:p};
  const g=(p.at(-1)-p[0])/(p.length-1),all=[...p],M=hits.filter(h=>h[1]<2).map(h=>h[0]).sort((a,b)=>a-b);
  while(all[0]-g>.03)all.unshift(all[0]-g);while(all.at(-1)+g<length-.1)all.push(all.at(-1)+g);
  const stops=M.slice(1).map((t,i)=>[M[i],t]).filter(([a,b])=>b-a>g*3.5);
  return{all,on:all.filter(t=>t>M[0]-g*.3&&t<M.at(-1)+g*.6&&!stops.some(([a,b])=>t>a+g*.3&&t<b-g*.3))}}
// the same few claps in a fixed shuffled order, so playing, seeking and saving all sound alike
export const which=(i,n)=>((i*7+(i*i%5))%n+n)%n;
