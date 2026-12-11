// Pure chat presentation policy. Never used to grant execution authority.
export function nearChatBottom({scrollHeight,clientHeight,scrollTop},threshold=48){
 return scrollHeight-clientHeight-scrollTop<=threshold;
}
export function mayFollowChat(following){return following===true;}
export function splitChatReceipt(text){
 const value=String(text||"");
 const marker="\n\n---\nMOAC.V2.1 · modo ";
 const at=value.lastIndexOf(marker);
 return at<0?{body:value,receipt:""}:{body:value.slice(0,at),receipt:value.slice(at+6)};
}
