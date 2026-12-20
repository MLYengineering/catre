function draw(){
 const m=data[active],[X,Y,Z]=m.stock,[v,t]=m.geometry[section],ratio=Math.min(2,window.devicePixelRatio||1);
 const w=canvas.width=Math.floor(canvas.clientWidth*ratio),h=canvas.height=Math.floor(canvas.clientHeight*ratio);if(!w||!h)return;
 const C=Math.cos(az),S=Math.sin(az),c=Math.cos(al),s=Math.sin(al),scale=Math.min(.91*w/Math.hypot(X,Y),.9*h/(Math.abs(s)*Math.hypot(X,Y)+Math.abs(c)*Z));
 const p=v.map(([x,y,z])=>{y+=section*Y/4;z-=Z/2;let d=C*y-S*x;return [w/2+scale*(C*x+S*y),h/2+scale*(s*d+c*z),scale*(c*d-s*z)]});
 const img=ctx.createImageData(w,h),pix=img.data,zb=new Float32Array(w*h).fill(-Infinity);
 for(const [i,j,k] of t){
  const [a,b,e]=p[i], [u,vv,f]=p[j], [r,q,g]=p[k],D=(u-a)*(q-b)-(vv-b)*(r-a); if(Math.abs(D)<1e-7)continue;
  const cut=section ? [i,j,k].every(l=>Math.abs(v[l][1])<.00001) : m.rim && (v[i][2]!==v[j][2] || v[j][2]!==v[k][2]) && [i,j,k].every(l=>m.rim.includes(l));
  let nx=((vv-b)*(g-e)-(f-e)*(q-b))/D,ny=((f-e)*(r-a)-(u-a)*(g-e))/D;
  let lit=.71+.28*(-.45*nx-.67*ny+.61)/Math.hypot(nx,ny,1);
  let rgb=(cut?[255,185,91]:[146,210,217]).map(x=>x*lit);
  let x0=Math.max(0,Math.floor(Math.min(a,u,r))),x1=Math.min(w-1,Math.ceil(Math.max(a,u,r))),y0=Math.max(0,Math.floor(Math.min(b,vv,q))),y1=Math.min(h-1,Math.ceil(Math.max(b,vv,q)));
  for(let y=y0;y<=y1;y++)for(let x=x0;x<=x1;x++){
   let l=((x-a)*(q-b)-(y-b)*(r-a))/D, n=((u-a)*(y-b)-(vv-b)*(x-a))/D;
   if(l< -1e-6||n< -1e-6||l+n>1.000001)continue;
   let id=y*w+x,z=e+l*(f-e)+n*(g-e); if(z<=zb[id])continue;zb[id]=z;
   pix[id*4]=rgb[0];pix[id*4+1]=rgb[1];pix[id*4+2]=rgb[2];pix[id*4+3]=255;
  }
 }
 for(let i=w;i<zb.length-w;i++)if(zb[i]>-Infinity&&(zb[i]-zb[i+1]>4||zb[i]-zb[i+w]>4||zb[i]-zb[i-w]>4||zb[i]-zb[i-1]>4))for(let j=0;j<3;j++)pix[4*i+j]*=.53;
 ctx.putImageData(img,0,0)
}
$('reset').onclick=reset;canvas.onpointerdown=e=>{down=[e.clientX,e.clientY];canvas.setPointerCapture(e.pointerId)};
canvas.onpointermove=e=>{if(!down)return;az+=(e.clientX-down[0])*.009;al+=(e.clientY-down[1])*.009;down=[e.clientX,e.clientY];draw()};
canvas.onlostpointercapture=()=>down=null;canvas.onkeydown=e=>{if(!e.key.startsWith('Arrow'))return;e.preventDefault();az+=.13*((e.key=='ArrowRight')-(e.key=='ArrowLeft'));al+=.13*((e.key=='ArrowDown')-(e.key=='ArrowUp'));draw()};
window.onresize=draw;show(0)
