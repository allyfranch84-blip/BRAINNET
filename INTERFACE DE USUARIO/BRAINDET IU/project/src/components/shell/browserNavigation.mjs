// Trusted local address bar. Non-URL text is a user-initiated search.
export function addressTarget(input){
 const value=String(input??'').trim();
 if(!value||value.length>2000||/[\u0000-\u001f]/.test(value))throw Error('Informe um endereço ou pesquisa.');
 if(/^[a-z][a-z\d+.-]*:/i.test(value)&&!/^https:\/\//i.test(value))throw Error('Somente endereços HTTPS são permitidos.');
 const shortcut=fixedSites.find(([name])=>name.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase()===value.normalize('NFD').replace(/[\u0300-\u036f]/g,'').toLowerCase());
 if(shortcut)return shortcut[1];
 if(/^https:\/\//i.test(value)||/^(?:[a-z\d-]+\.)+[a-z]{2,}(?:[/?#]|$)/i.test(value)){
   const u=new URL(/^https:\/\//i.test(value)?value:'https://'+value);
   if(u.username||u.password||u.port)throw Error('Endereço inválido.');
   return u.href;
 }
 return 'https://www.google.com/search?q='+encodeURIComponent(value);
}


export const fixedSites=Object.freeze([
 ['Google','https://www.google.com/'],['DuckDuckGo','https://duckduckgo.com/'],
 ['Wikipédia','https://pt.wikipedia.org/'],['wikiHow','https://pt.wikihow.com/'],
 ['YouTube','https://www.youtube.com/']
]);
// Session-only history of origins, not page paths, queries, titles or credentials.
// Call only for an actual successful navigation, never for a requested URL.
export function addRecentSite(previous,url){
 try{
  const u=new URL(url);
  if(u.protocol!=='https:'||u.username||u.password||u.port||!u.hostname.includes('.'))return previous;
  const origin=u.origin+'/';
  return [{label:u.hostname.replace(/^www\./,''),url:origin},...previous.filter(x=>x.url!==origin)].slice(0,8);
 }catch{return previous;}
}

// Search is always a literal query, not a URL or an AI command.
export function chatSearchTarget(draft){
 const raw=String(draft??'');
 if(/[\u0000-\u001f]/.test(raw)||raw.length>1600)throw Error('Consulta inválida ou longa demais.');
 const value=raw.trim();
 if(value.startsWith('/'))throw Error('Use Enviar para comandos da BRAINNET.');
 return value?'https://www.google.com/search?q='+encodeURIComponent(value):'https://www.google.com/';
}

// Presentation-only fence: an older response cannot replace a newer request's
// state, and cleanup invalidates all receipts from the previous view lifetime.
// Does not cancel, authorize or reorder native operations.
export function createReceiptFence(){
 let generation=0;
 return {issue:()=>++generation,current:ticket=>ticket===generation,invalidate:()=>{generation++;}};
}
