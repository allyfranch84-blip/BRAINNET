// Local, deterministic chart geometry and statistics. No model or network.
export function pointIndex(x,count,left=65,right=675){
 if(!Number.isFinite(x)||!Number.isInteger(count)||count<1||!(right>left))return null;
 return Math.max(0,Math.min(count-1,Math.round((x-left)*(count-1)/(right-left))));
}
export function interval(a,b,count){
 if(!Number.isInteger(a)||!Number.isInteger(b)||a<0||b<0||a>=count||b>=count)return null;
 return [Math.min(a,b),Math.max(a,b)];
}
export function selectionStats(rows,a,b){
 const range=interval(a,b,rows.length);
 if(!range)return null;
 const selected=rows.slice(range[0],range[1]+1);
 const values=selected.filter(r=>typeof r.value==='number'&&Number.isFinite(r.value)).map(r=>r.value);
 const first=selected[0].value,last=selected.at(-1).value;
 return {range,count:values.length,missing:selected.length-values.length,
   min:values.length?Math.min(...values):null,max:values.length?Math.max(...values):null,
   mean:values.length?values.reduce((sum,v)=>sum+v,0)/values.length:null,
   delta:typeof first==='number'&&Number.isFinite(first)&&typeof last==='number'&&Number.isFinite(last)?last-first:null};
}
export function svgPoint(svg,clientX,clientY){
 try{
   const matrix=svg.getScreenCTM();
   if(!matrix)return null;
   const point=svg.createSVGPoint();point.x=clientX;point.y=clientY;
   const local=point.matrixTransform(matrix.inverse());
   return Number.isFinite(local.x)&&Number.isFinite(local.y)?local:null;
 }catch{return null;}
}
