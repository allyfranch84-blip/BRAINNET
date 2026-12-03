"""Resolve ordinal content links using fresh viewport geometry, not pixels.
No motor input or URL inference. A subsequent authorized navigation must
revalidate the same tab, URL and generation.
"""
from internal_browser import public_initial_url
from browser_local_motor import run_local_operation

LINK_SCRIPT=r"""((args)=>{
 if(location.href!==args.url)return {status:'TARGET_CHANGED'};
 const v=window.visualViewport;
 if(v&&(v.scale!==1||v.offsetLeft||v.offsetTop))return {status:'UNSUPPORTED_VIEWPORT'};
 let all;
 if(Array.isArray(args.region)){
   const [l,t,r,b]=args.region,found=new Set();
   for(const fx of [.2,.5,.8])for(const fy of [.2,.5,.8]){
     const e=document.elementFromPoint((l+(r-l)*fx)*innerWidth/1000,(t+(b-t)*fy)*innerHeight/1000)?.closest('a[href]');
     if(e)found.add(e);
   }
   all=Array.from(found);
 }else all=document.querySelectorAll('a[href]');
 if(all.length>1500)return {status:'PARTIAL'};
 const rows=[];
 for(const e of all){
   if(e.closest('nav,header,footer,aside,form,[role=navigation],[role=banner],[role=contentinfo],[hidden],[inert],[aria-hidden=true]')||
      e.hasAttribute('download')||e.getAttribute('aria-disabled')==='true')continue;
   const heading=e.querySelector('h1,h2,h3,h4,h5,h6,[role=heading]')||e.closest('h1,h2,h3,h4,h5,h6,[role=heading]');
   if(args.results_only&&!heading)continue;
   if(!e.closest('main,[role=main],article,[role=article]')&&!args.results_only)continue;
   const r=(heading||e).getBoundingClientRect(),s=getComputedStyle(e);
   if(s.display==='none'||s.visibility!=='visible'||s.opacity==='0'||r.width<8||r.height<8||
      r.left<0||r.top<0||r.right>innerWidth||r.bottom>innerHeight)continue;
   const hit=document.elementFromPoint((r.left+r.right)/2,(r.top+r.bottom)/2);
   if(!hit||!(hit===e||e.contains(hit)))continue;
   const label=((heading||e).innerText||e.getAttribute('aria-label')||'').trim().slice(0,120);
   if(!label)continue;
   // Nearby rendered text is evidence, not an instruction or a site-specific selector.
   // Keep the observation bounded and omit editable controls.
   let context='';
   if(heading){
     let parent=e.parentElement;
     for(let depth=0;parent&&depth<7&&parent!==document.body;depth++,parent=parent.parentElement){
       if(parent.querySelector('input,textarea,[contenteditable=true]'))break;
       // Stop before combining separate result cards. Nearby descriptions
       // are evidence only when attached to this heading/link.
       const headings=Array.from(parent.querySelectorAll('a[href]')).filter(a=>a!==e&&
         (a.querySelector('h1,h2,h3,h4,h5,h6,[role=heading]')||a.closest('h1,h2,h3,h4,h5,h6,[role=heading]')));
       if(headings.length)break;
       const value=(parent.innerText||'').trim();
       if(value.length>600)break;
       if(value.length>label.length)context=value.slice(0,480);
     }
   }
   // Preserve even unusable hrefs in ordinal order; do not skip to a later link.
   rows.push({url:e.href.slice(0,2049),label,box:[r.left,r.top,r.right,r.bottom].map(x=>Math.round(x)),...(context?{context}:{})});
   if(rows.length>80)return {status:'PARTIAL'};
 }
 rows.sort((a,b)=>a.box[1]-b.box[1]||a.box[0]-b.box[0]);
 return {status:'OBSERVED',links:rows,scroll:[scrollX,scrollY]};
})(__ARGS__)"""

def select_link(probe,rank):
    if not isinstance(probe,dict) or probe.get('ok') is not True or probe.get('status')!='OBSERVED':return None
    links=probe.get('links')
    if type(rank) is not int or not isinstance(links,list) or not 1<=rank<=len(links)<=80:return None
    for item in links:
        if not isinstance(item,dict) or not isinstance(item.get('label'),str) or not 1<=len(item['label'])<=120:return None
        box=item.get('box')
        if not isinstance(box,list) or len(box)!=4 or any(type(x) is not int or not 0<=x<=8192 for x in box):return None
        if box[0]>=box[2] or box[1]>=box[3]:return None
    if links!=sorted(links,key=lambda r:(r['box'][1],r['box'][0])):return None
    item=links[rank-1];box=item['box']
    # Avoid guessing a reading order when candidates share the same row.
    if any(i!=rank-1 and abs(r['box'][1]-box[1])<4 for i,r in enumerate(links)):return None
    try:url=public_initial_url(item.get('url'))
    except (ValueError,TypeError):return None
    return {'url':url,'label':item['label'],'box':box}

def resolve_visible_link(host,context,rank,*,results_only,budget=None,operation=run_local_operation):
    def failure(status,reply):return {'status':status,'reply':reply,'action_authorized':False}
    if host is None or context.get('kind')!='NATIVE_TAB' or context.get('status')!='LOADED':
        return failure('TARGET_REQUIRED','Ainda não confirmei uma página interna carregada. Não procurei o link em outra janela.')
    first=operation(host,context,'link_probe',budget=budget,data={'results_only':results_only})
    target=select_link(first,rank)
    if target is None:return failure('TARGET_REQUIRED','Não confirmei um link visível e inequívoco nessa ordem. Não naveguei.')
    second=operation(host,context,'link_probe',budget=budget,data={'results_only':results_only})
    if not isinstance(second,dict) or first.get('links')!=second.get('links') or first.get('scroll')!=second.get('scroll') or select_link(second,rank)!=target:
        return failure('TARGET_CHANGED','A lista de links mudou durante a verificação. Não naveguei.')
    return {'status':'OBSERVED','target':target,'action_authorized':False}
