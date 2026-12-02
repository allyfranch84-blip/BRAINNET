// Trusted local address bar. Non-URL text is a user-initiated search.
export function addressTarget(input){
 const value=String(input??'').trim();
 if(!value||value.length>2000||/[\u0000-\u001f]/.test(value))throw Error('Informe um endereço ou pesquisa.');
 if(/^[a-z][a-z\d+.-]*:/i.test(value)&&!/^https:\/\//i.test(value))throw Error('Somente endereços HTTPS são permitidos.');
 if(/^https:\/\//i.test(value)||/^(?:[a-z\d-]+\.)+[a-z]{2,}(?:[/?#]|$)/i.test(value)){
   const u=new URL(/^https:\/\//i.test(value)?value:'https://'+value);
   if(u.username||u.password||u.port)throw Error('Endereço inválido.');
   return u.href;
 }
 return 'https://www.google.com/search?q='+encodeURIComponent(value);
}
