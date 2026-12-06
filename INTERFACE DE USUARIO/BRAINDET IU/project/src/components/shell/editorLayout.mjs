// Presentation geometry and difference evidence only.
export function changedSpan(original,candidate){
 const a=original.split("\n"),b=candidate.split("\n");
 let start=0,end=0;
 while(start<a.length&&start<b.length&&a[start]===b[start])start++;
 while(end<a.length-start&&end<b.length-start&&a[a.length-end-1]===b[b.length-end-1])end++;
 return {first:start,last:b.length-end-1,removed:a.length-start-end,added:b.length-start-end};
}
export function resizePair(weights,index,delta,min=12){
 if(!Array.isArray(weights)||index<0||index>=weights.length-1||!Number.isFinite(delta))return weights;
 const result=weights.slice(),move=Math.min(Math.max(delta,min-result[index]),result[index+1]-min);
 result[index]+=move;result[index+1]-=move;return result;
}
