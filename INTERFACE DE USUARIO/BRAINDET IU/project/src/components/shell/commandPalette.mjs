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
// Match command tokens, not arbitrary substrings of a description.
// A complete command with arguments belongs to the form submit path.
export function hasCommandPrefix(value,row){
 const input=fold(value).replace(/\s+/g," ");
 const command=fold(row?.command).replace(/\s+/g," ");
 return command.startsWith("/")&&(input===command||input.startsWith(command+" "));
}
export function shouldCompleteOnEnter(rows,value){
 return !rows.some(row=>hasCommandPrefix(value,row));
}
export function insertion(row,value=""){
 // Preserve everything the user typed after a recognized command,
 // including quoted strings, accents and argument whitespace.
 if(hasCommandPrefix(value,row)){
  const raw=String(value);
  if(fold(raw)!==fold(row.command)||/\s$/.test(raw))return raw;
 }
 return row.command+(row.requires_arguments?" ":"");
}
