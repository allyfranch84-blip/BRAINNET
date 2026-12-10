import {validScene} from './sceneSchema.mjs';
// Serialize only validated primitives; never interpret model markup.
const palette={"blue":"#638ac5","teal":"#0d9488","purple":"#a78bfa","orange":"#d97706","green":"#16a34a","red":"#dc5555","gray":"#8995a5","ink":"#172033","none":"none"};
function xml(s){return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;').replace(/'/g,'&apos;').replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ud800-\udfff\ufffe\uffff]/gu,'\uFFFD');}
export function sceneToSvg(data){
 if(!data||data.type!=='scene'||data.version!==1||typeof data.title!=='string'||!data.title.trim()||data.title.length>100||!validScene(data))throw new Error('INVALID_SCENE_EXPORT');
 const p=palette;
 const defs=Object.keys(p).filter(c=>c!=='none').map(c=>`<marker id="bn-${c}" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0 L8 4 L0 8 Z" fill="${p[c]}"/></marker>`).join('');
 const shapes=data.shapes.map(([t,x,y,r,b,c,z,last])=>{
  if(t==='rect')return `<rect x="${x}" y="${y}" width="${r}" height="${b}" rx="12" fill="${p[c]}" fill-opacity=".16" stroke="${p[c]}" stroke-width="3"/>`;
  if(t==='ellipse')return `<ellipse cx="${x+r/2}" cy="${y+b/2}" rx="${r/2}" ry="${b/2}" fill="${p[c]}" fill-opacity=".22" stroke="${p[c]}" stroke-width="3"/>`;
  if(t==='line'||t==='arrow')return `<line x1="${x}" y1="${y}" x2="${r}" y2="${b}" stroke="${p[c]}" stroke-width="3.5" stroke-linecap="round"${t==='arrow'&&c!=='none'?` marker-end="url(#bn-${c})"`:''}/>`;
  if(t==='curve')return `<path d="M${x} ${y} Q${r} ${b} ${c} ${z}" fill="none" stroke="${p[last]}" stroke-width="3"/>`;
  if(t==='text')return `<text x="${x}" y="${y}" fill="${p[b]}" font-size="${c}" font-family="sans-serif" text-anchor="middle" dominant-baseline="middle">${xml(r)}</text>`;
  throw new Error('INVALID_SCENE_EXPORT');
 }).join('\n');
 return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 700" width="1000" height="700" role="img"><title>${xml(data.title)}</title><desc>Ilustração conceitual; não necessariamente em escala.</desc><defs>${defs}</defs><rect width="1000" height="700" fill="#ffffff"/>\n${shapes}\n</svg>`;
}
