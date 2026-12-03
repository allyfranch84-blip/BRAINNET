const fold=s=>String(s??"").normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().trim();
export function paletteQuery(value){
 const s=String(value??"");
 if(!s.startsWith("/")||s.includes("\n"))return null;
 const q=fold(s.slice(1));
 return ["help","ajuda","?"].includes(q)?"":q;
}
export function matchingCommands(rows,value){
 const q=paletteQuery(value);
 if(q===null)return [];
 const words=q.split(/\s+/).filter(Boolean);
 return rows.filter(r=>r&&typeof r.command==="string"&&r.command.startsWith("/")&&words.every(w=>fold([r.command,r.syntax,r.description,r.category,r.keywords].join(" ")).includes(w)))
  .map((r,i)=>({r,i,priority:fold(r.command.slice(1)).startsWith(q)?0:1}))
  .sort((a,b)=>a.priority-b.priority||a.i-b.i).map(x=>x.r);
}
export function insertion(row){return row.command+(row.requires_arguments?" ":"");}
