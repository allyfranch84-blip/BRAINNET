// Navigation only; native bridge remains authoritative.
export function byteCount(text){let n=0;for(const c of text){const x=c.codePointAt(0);n+=x<128?1:x<2048?2:x<65536?3:4;}return n;}
function rawLines(text){const rows=text.split("\n");return rows.flatMap((line,i)=>i<rows.length-1?[line+"\n"]:line?[line]:[]);}
export function editorPage(text,start,direction=1,maxLines=120,maxBytes=12000){
 const rows=rawLines(text);if(!Number.isInteger(start)||start<1||start>rows.length)return null;
 let first=start,last=start,bytes=0;
 for(let i=start;i>=1&&i<=rows.length&&Math.abs(i-start)<maxLines;i+=direction===-1?-1:1){
  const count=byteCount(rows[i-1]);if(bytes+count>maxBytes&&i!==start)break;
  bytes+=count;first=Math.min(first,i);last=Math.max(last,i);if(bytes>maxBytes)break;
 }
 return {first,last,bytes,oversize:bytes>maxBytes};
}
export function editorRangeFits(text,first,last,maxBytes=12000){const rows=rawLines(text);return Number.isInteger(first)&&Number.isInteger(last)&&first>=1&&first<=last&&last<=rows.length&&byteCount(rows.slice(first-1,last).join(""))<=maxBytes;}
