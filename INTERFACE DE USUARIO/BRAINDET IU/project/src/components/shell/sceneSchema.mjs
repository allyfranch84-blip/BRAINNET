// Fixed renderer grammar shared with Python. Never spreads payload onto SVG.
const colors=['blue','teal','purple','orange','green','red','gray','ink','none'];
const n=(x,lo,hi)=>typeof x==='number'&&Number.isFinite(x)&&x>=lo&&x<=hi;
const c=x=>colors.includes(x);
const pt=(x,y)=>n(x,0,1000)&&n(y,0,700);
export function validScene(v){
 if(!Array.isArray(v.shapes)||v.shapes.length<1||v.shapes.length>64)return false;
 return v.shapes.some(a=>Array.isArray(a)&&a[0]!=='text'&&a.at(-1)!=='none')&&v.shapes.every(a=>{
  if(!Array.isArray(a))return false;
  const [t,x,y,r,b,col,z,last]=a;
  if(['rect','ellipse'].includes(t))return a.length===6&&pt(x,y)&&n(r,1,1000-x)&&n(b,1,700-y)&&c(col);
  if(['line','arrow'].includes(t))return a.length===6&&pt(x,y)&&pt(r,b)&&c(col);
  if(t==='curve')return a.length===8&&pt(x,y)&&pt(r,b)&&pt(col,z)&&c(last);
  if(t==='text')return a.length===6&&pt(x,y)&&typeof r==='string'&&r.trim()&&r.length<=90&&!/[\u0000-\u001f]/.test(r)&&c(b)&&n(col,14,42);
  return false;
 });
}
