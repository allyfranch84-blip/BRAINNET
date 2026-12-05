// Lightweight editor presentation. Tokens are text, never executable markup.
export function tokens(line,path=""){
 const ext=path.split(".").at(-1).toLowerCase(),py=["py","ps1","yaml","yml","toml","sh"].includes(ext);
 const pattern=py? /(#.*$)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|\b(\d+(?:\.\d+)?)\b|\b([A-Za-z_$][\w$]*)\b|([{}()[\].,;:+*/=<>!&|%-])/g : /(\/\/.*$|\/\*.*?\*\/)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\x60(?:\\.|[^\x60\\])*\x60)|\b(\d+(?:\.\d+)?)\b|\b([A-Za-z_$][\w$]*)\b|([{}()[\].,;:+*/=<>!&|%-])/g;
 const keywords=new Set("def class async await return if elif else for while in import from as try except finally raise with yield lambda pass break continue and or not is None True False fn let mut pub impl struct enum trait match use mod crate self Self super const static move unsafe loop where type dyn ref extern function var new this throw catch export default extends interface implements switch case typeof instanceof null undefined true false void public private protected readonly".split(" "));
 let out=[],at=0;for(const m of line.matchAll(pattern)){if(m.index>at)out.push(["plain",line.slice(at,m.index)]);let type=m[1]?"comment":m[2]?"string":m[3]?"number":m[4]?(keywords.has(m[4])?"keyword":/^\s*\(/.test(line.slice(m.index+m[0].length))?"function":/^[A-Z]/.test(m[4])?"type":"plain"):"operator";out.push([type,m[0]]);at=m.index+m[0].length;}if(at<line.length)out.push(["plain",line.slice(at)]);return out;
}
export function boundedLine(value,total){const n=Number(value);return Number.isInteger(n)&&n>=1&&n<=total?n:null;}
export function sourceLines(text){const rows=text.replace(/\r\n/g,"\n").split("\n");if(rows.at(-1)===""&&rows.length>1)rows.pop();return rows;}
export function classify(text){return /\b(error|exception|fatal|traceback|erro|falha|panic)\b/i.test(text)?"error":/\b(warn(?:ing)?|aviso)\b/i.test(text)?"warn":/\b(info|ready|online|started|success|ok)\b/i.test(text)?"info":"other";}
export function logBlocks(output){
 const lines=output.split("\n"),blocks=[];let i=0;while(i<lines.length){let start=i,raw=lines[i++],kind="line",parsed=null;
 const trimmed=raw.trim();if(/^[{[]/.test(trimmed)&&raw.length<=32000){let candidate=raw;for(let n=0;n<80;n++){try{const obj=JSON.parse(candidate);if(obj&&typeof obj==="object"){parsed=obj;kind="json";raw=candidate;}break;}catch{if(i>=lines.length||candidate.length+lines[i].length>32000)break;candidate+="\n"+lines[i++];}}if(!parsed)i=start+1;}
 if(kind==="line"&&/Traceback \(most recent call last\):|^\s*(?:Error|[A-Za-z]+Error):/.test(raw)){kind="stack";while(i<lines.length&&i-start<80&&/^\s+|^\w*(?:Error|Exception):|^Caused by:/.test(lines[i]))raw+="\n"+lines[i++];}
 blocks.push({id:start+":"+raw.slice(0,100),raw,kind,level:classify(raw),parsed});
 }return blocks;
}
export function sourceLink(text,root){
 const m=text.match(/File "([^"]+)", line (\d+)/i)||text.match(/(?:^|\s|\()((?:[A-Za-z]:[\\/])?[^()\r\n]*?\.(?:py|rs|jsx?|tsx?|mjs|cjs|php|css|html|json)):(\d+)(?::\d+)?(?:\s|$|\))/i)||text.match(/(?:^|\s)((?:[A-Za-z]:[\\/])?[^:\r\n]+?\.(?:py|ps1|rs|js|jsx|ts|tsx|php)):(\d+)\b/i);
 if(!m)return null;let path=m[1].trim().replace(/\\/g,"/");const base=root.replace(/\\/g,"/").replace(/\/$/,"");
 if(/^[A-Za-z]:|^\//.test(path)){if(!base||!path.toLowerCase().startsWith(base.toLowerCase()+"/"))return null;path=path.slice(base.length+1);}
 path=path.replace(/^\.\//,"");if(!path||path.split("/").some(x=>!x||x===".."||x===".")||!/^\d+$/.test(m[2]))return null;const line=Number(m[2]);return line>0&&Number.isSafeInteger(line)?{path,line}:null;
}
