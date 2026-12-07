"""On-demand isolated PyWebView worker. No BrainnetBridge, DOM extraction or agent actions."""
import ipaddress
import re
import os
import sys
import threading
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

MAX_WINDOWS=3
_lock=threading.Lock()
_processes=[]

def public_initial_url(url):
    if not isinstance(url,str) or not 1<=len(url)<=2048 or any(ord(c)<=32 for c in url) or '\\' in url:
        raise ValueError('Informe uma URL HTTPS pública válida.')
    try:
        p=urlsplit(url)
        host=p.hostname
        if p.scheme!='https' or not host or p.username is not None or p.password is not None or p.port not in (None,443):
            raise ValueError('Somente HTTPS sem credenciais ou porta personalizada.')
        host=host.encode('idna').decode('ascii').lower()
    except (UnicodeError,ValueError):
        raise ValueError('URL HTTPS inválida.') from None
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise ValueError('Use um domínio público, não endereço IP.')
    if not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}',host) or host.endswith(('.local','.localhost','.internal','.lan','.test','.invalid','.example','.home','.onion')):
        raise ValueError('Domínio inicial não permitido.')
    return p._replace(netloc=host, path=p.path or '/').geturl()

def observed_link_policy(href,*,sponsored=False,discovery_source=None):
    """Evaluate a currently observed anchor, not a model-generated address.

    Ordinary query strings and fragments are valid HTTPS. An automatic
    discovery candidate that points back to the search origin with parameters
    is not evidence of direct service access. An explicit ordinal request can
    follow a public observed link, but never a marked advertisement.
    This is a syntactic and contextual policy, not a redirect classifier.
    """
    if sponsored:return None,'sponsored'
    try:
        target=public_initial_url(href)
        p=urlsplit(target)
        if discovery_source is not None:
            source=urlsplit(public_initial_url(discovery_source))
            if p.hostname==source.hostname and (p.query or p.fragment):
                return None,'search_origin_reference'
        return target,None
    except (ValueError,TypeError):return None,'invalid_url'

def link_identity_address(href):
    """Model-facing structural address only; do not pass parameter values."""
    p=urlsplit(public_initial_url(href))
    return p._replace(query='',fragment='').geturl()

def browser_status():
    with _lock:
        return [{'pid':p.pid,'running':p.poll() is None,'exit_code':p.poll()} for p in _processes]

def open_browser(url, *, popen=None):
    url=public_initial_url(url)
    if os.name!='nt' and popen is None:
        raise OSError('O navegador inicial requer Windows/WebView2.')
    with _lock:
        _processes[:]=[p for p in _processes if p.poll() is None]
        if len(_processes)>=MAX_WINDOWS:
            raise ValueError('Limite de três janelas; feche uma antes de abrir outra.')
        # Do not inherit application API tokens, proxy overrides or arbitrary
        # Python/Chromium environment flags. This is not an OS sandbox.
        allowed={'SYSTEMROOT','WINDIR','PATH','TEMP','TMP','USERPROFILE','LOCALAPPDATA','APPDATA','PROGRAMDATA','PROGRAMFILES','PROGRAMFILES(X86)','COMMONPROGRAMFILES','COMMONPROGRAMFILES(X86)','SYSTEMDRIVE','COMSPEC','USERNAME','HOMEDRIVE','HOMEPATH'}
        env={k:v for k,v in os.environ.items() if k.upper() in allowed}
        p=(popen or subprocess.Popen)([sys.executable,'-I',str(Path(__file__).resolve()),url],
              shell=False,env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        _processes.append(p)
        return p.pid

def run_worker(url, *, webview_module=None):
    url=public_initial_url(url)
    if webview_module is None:
        import webview as webview_module
    # Explicitly omit any application API. The separate worker has no kernel
    # import or IPC endpoint. Private mode is process-wide in PyWebView.
    webview_module.create_window('BRAINNET — Navegador experimental',url=url,js_api=None,width=1100,height=760)
    webview_module.start(gui='edgechromium',debug=False,private_mode=True)

if __name__=='__main__':
    if len(sys.argv)!=2:raise SystemExit(2)
    run_worker(sys.argv[1])


# Explicit user navigation only. Never infer a destination from an assistant reply.
def navigation_target(value):
    import unicodedata
    from urllib.parse import urlencode
    if not isinstance(value,str) or not value.strip() or len(value)>1800 or any(ord(c)<32 for c in value):
        raise ValueError('Informe um endereço ou termo de pesquisa.')
    value=value.strip()
    name=' '.join(''.join(c for c in unicodedata.normalize('NFKD',value.casefold()) if not unicodedata.combining(c)).split())
    sites={'google':'https://www.google.com/','duckduckgo':'https://duckduckgo.com/',
           'dukdukgo':'https://duckduckgo.com/','wikipedia':'https://pt.wikipedia.org/',
           'wikihow':'https://pt.wikihow.com/','youtube':'https://www.youtube.com/',
           'ibge':'https://www.ibge.gov.br/'}
    if name in sites:return sites[name]
    if re.match(r'^[a-z][a-z0-9+.-]*:',value,re.I):
        return public_initial_url(value)
    if re.match(r'^(?:[a-z0-9-]+\.)+[a-z]{2,63}(?:[/?#]|$)',value,re.I):
        return public_initial_url('https://'+value)
    return 'https://www.google.com/search?'+urlencode({'q':value})


def _one_edit_word(value, target):
    """One insertion, deletion, substitution or adjacent transposition."""
    if value == target:
        return True
    if abs(len(value)-len(target))>1:
        return False
    if len(value)==len(target):
        diffs=[i for i,(a,b) in enumerate(zip(value,target)) if a!=b]
        return len(diffs)==1 or (len(diffs)==2 and diffs[1]==diffs[0]+1
            and value[diffs[0]]==target[diffs[1]] and value[diffs[1]]==target[diffs[0]])
    short,long=sorted((value,target),key=len)
    return any(long[:i]+long[i+1:]==short for i in range(len(long)))


# Surface descriptions resolve to a capability identity, not a new actuator.
INTERNAL_BROWSER_DESCRIPTIONS=('interno','local','integrado','embutido')

def browser_scope_identity(value,*,allow_internal_typo=False):
    """Resolve a qualifier only within an explicit browser reference."""
    if not isinstance(value,str):return None
    value=value.casefold()
    if value=='externo':return 'external'
    if value in INTERNAL_BROWSER_DESCRIPTIONS:return 'internal'
    if allow_internal_typo and len(value)>=4 and value.isalpha():
        # An external-looking typo must never become an internal action.
        if _one_edit_word(value,'externo'):return None
        if any(_one_edit_word(value,alias) for alias in INTERNAL_BROWSER_DESCRIPTIONS):
            return 'internal'
    return None


def browser_open_intent(text):
    """Recognize only simple browser-opening requests; preserve other targets."""
    if not isinstance(text,str) or len(text)>180 or any(ord(c)<32 for c in text):
        return None
    match=re.fullmatch(r'(?:por favor,\s*)?(?:abra|abre|abrir|inicie|iniciar|pode abrir)\s+(?:(?:o|um)\s+)?([a-z]+)(?:\s+([a-z]+))?[.!]?',text.strip().casefold())
    if not match or not _one_edit_word(match[1],'navegador'):
        return None
    if not match[2]:
        return 'internal'
    return browser_scope_identity(match[2],allow_internal_typo=True)


def natural_internal_navigation(text):
    """Conservative, explicit browser intent; never execute compound instructions."""
    if not isinstance(text,str) or len(text)>1900 or any(ord(c)<32 for c in text):
        return None
    if browser_open_intent(text)=='internal':return '/navegador'
    raw=text.strip()
    # Resolve a destination after the browser reference as a named web goal.
    match=re.fullmatch(r'(?:abra|abrir|acesse|acessar)\s+(?:o\s+)?navegador(?:\s+interno)?\s+(?:no|na|em|para)\s+(.+?)[.!]?',raw,re.I)
    if match:
        from situated_web_intent import valid_composed_query
        target=match[1].strip()
        if len(target)<=160 and valid_composed_query(target) and not re.search(r'\b(?:mensagem|resposta|escreva|continuar|depois|envie)\b',target,re.I):
            return '/navegador abrir '+target
    # Explicit scope: stay in the visible tab; no implicit page selection.
    match=re.fullmatch(r'(?:navegue para|acesse|abra|v[aá] para)\s+(?:(?:o|a)\s+)?(.+?)\s+(?:nesta|na atual)\s+aba[.!]?',raw,re.I)
    if match and not re.search(r'[;]|\b(?:depois|em seguida|e (?:clique|digite|envie|abra|acesse))\b',match[1],re.I):
        return '/navegador ir '+match[1].strip()
    match=re.fullmatch(r'(?:volte(?: uma p[aá]gina)?|avan[çc]e(?: uma p[aá]gina)?|recarregue(?: a p[aá]gina)?|pare(?: o carregamento)?)\s+(?:no navegador (?:interno|local|integrado|embutido)|nesta aba)[.!]?',raw,re.I)
    if match:
        verb=raw.split()[0].casefold()
        return '/navegador '+{'volte':'voltar','avance':'avançar','avançe':'avançar','recarregue':'recarregar','pare':'parar'}[verb]
    # Explicit terminal phrase establishes the destination as the internal browser.
    match=re.fullmatch(r'(?:por favor,\s*)?(?:abra|abrir|acesse|acessar)\s+(?:(?:o|a)\s+)?(.+?)\s+(?:no|em seu|no seu|em seu pr[oó]prio|no pr[oó]prio)\s+navegador\s+(?:interno|local|integrado|embutido)[.!]?',raw,re.I)
    if match:
        value=match[1].strip()
        if re.search(r'[;]|\b(?:depois|em seguida|e (?:clique|digite|envie|abra|acesse|pesquise))\b',value,re.I):return None
        return '/navegador abrir '+value
    match=re.fullmatch(r'(?:abra|abrir)\s+(?:o\s+)?navegador\s+interno[.!]?',raw,re.I)
    if match:return '/navegador'
    match=re.fullmatch(r'(?:pesquise|pesquisar|busque|buscar)\s+(.+?)\s+no navegador (?:interno|local|integrado|embutido)[.!]?',raw,re.I)
    if match and not re.search(r'[;]|\b(?:depois|em seguida|e (?:clique|digite|envie|abra|acesse))\b',match[1],re.I):
        return '/navegador '+match[1].strip()
    return None

def active_navigation_intent(text):
    """Read-only/explicit navigation allowlist, no arbitrary script or input."""
    if not isinstance(text,str):return None
    raw=text.strip()
    names={'voltar':'back','avançar':'forward','avancar':'forward','recarregar':'reload','parar':'stop','observar':'fuse_viewport'}
    match=re.fullmatch(r'/navegador\s+(voltar|avan[çc]ar|recarregar|parar|observar)',raw,re.I)
    if match:return names[match[1].casefold()],{}
    match=re.fullmatch(r'/navegador\s+ir\s+(.+)',raw,re.I)
    if match:return 'navigate',{'url':navigation_target(match[1])}
    return None


def compound_search_intent(text):
    """Compose two explicit read-only navigation goals into a known search URL.

    Only registered search engines. No clicks, login, executable input or
    third action. The query is data, never an application name.
    Returns (engine, query, explicitly_internal) or None.
    """
    if not isinstance(text,str) or len(text)>1800 or any(ord(c)<32 for c in text):
        return None
    raw=text.strip()
    scoped=False
    prefix=re.match(r"^no navegador interno\s*[, :]?\s+",raw,re.I)
    suffix=re.search(r"\s+no navegador interno[.!]?$",raw,re.I)
    if prefix:
        scoped=True;raw=raw[prefix.end():]
    elif suffix:
        scoped=True;raw=raw[:suffix.start()]
    m=re.fullmatch(r"(?:abra|abrir|acesse|acessar)\s+(?:o\s+)?(google|duckduckgo|youtube)\s+(?:e|e depois)\s+(?:pesquise|pesquisar|busque|buscar|procure)\s+(?:por\s+)?(.+?)\s*",raw,re.I)
    if not m:return None
    query=m[2].strip()
    if not query or re.search(r"[;]|\b(?:depois|em seguida|e (?:clique|digite|envie|abra|acesse|pesquise|busque|mova|execute))\b|\b(?:navegador externo|senha|password|token)\b",query,re.I):
        return None
    return m[1].casefold(),query,scoped


def contextual_search_intent(text):
    """Explicit search verbs; never turn an ordinary question into navigation."""
    if not isinstance(text,str) or len(text)>1800 or any(ord(c)<32 for c in text):
        return None
    raw=text.strip()
    # An explicit platform before the search verb is a destination, not a
    # knowledge question. Unknown names require matching live site identity.
    scope=r'([a-z0-9][a-z0-9.-]{0,79})'
    match=re.fullmatch(r'(?:(?:no|na|em)\s+'+scope+r'\s+)?(?:pesquise|pesquisar|busque|buscar|procure|procurar)\s+(.+)',raw,re.I)
    if not match:return None
    engine=match[1].casefold() if match[1] else None
    query=match[2].strip()
    prefix=re.fullmatch(r'(?:no|na|em)\s+(google|duckduckgo|youtube|(?:www\.)?[a-z0-9-]+\.[a-z]{2,63})\s+(.+)',query,re.I)
    if prefix:
        if engine and engine!=prefix[1].casefold():return None
        engine=prefix[1].casefold();query=prefix[2].strip()
    suffix=re.fullmatch(r'(.+?)\s+(?:no|na|em)\s+(google|duckduckgo|youtube|(?:www\.)?[a-z0-9-]+\.[a-z]{2,63})[.!?]?',query,re.I)
    if suffix:
        if engine and engine!=suffix[2].casefold():return None
        engine=suffix[2].casefold();query=suffix[1].strip()
    if not query or re.search(r'[;]|\b(?:depois|em seguida|e (?:clique|digite|envie|abra|acesse|pesquise))\b',query,re.I):return None
    if re.search(r'\b(?:navegador (?:interno|externo)|nesta aba|na atual aba)\b',query,re.I):return None
    return engine,query

REGISTERED_SEARCH_ENGINES=('google','duckduckgo','youtube')

def _edit_distance(value,target):
    """Distance between bounded registered identity labels, not user intent."""
    row=list(range(len(target)+1))
    for i,a in enumerate(value,1):
        next_row=[i]
        for j,b in enumerate(target,1):
            next_row.append(min(row[j]+1,next_row[-1]+1,row[j-1]+(a!=b)))
        row=next_row
    return row[-1]

def scoped_search_goal(text):
    """Bounded capability adapter, NOT a learned semantic interpreter.

    Preserve query text. A unique single-edit engine label is a candidate;
    a unique two-edit label with margin requires an explicit choice.
    Never fuzzy-match a URL, query or external scope.
    """
    if not isinstance(text,str) or len(text)>1800 or any(ord(c)<32 for c in text):
        return None
    raw=text.strip()
    scope=None
    prefix=re.match(r"^no navegador (interno|local|integrado|embutido|externo)\s*[, :]?\s+",raw,re.I)
    suffix=re.search(r"\s+no navegador (interno|local|integrado|embutido|externo)[.!]?$",raw,re.I)
    if prefix:
        scope='externo' if browser_scope_identity(prefix[1])=='external' else 'interno';raw=raw[prefix.end():]
    elif suffix:
        scope='externo' if browser_scope_identity(suffix[1])=='external' else 'interno';raw=raw[:suffix.start()]
    if re.search(r"\bnavegador (?:interno|local|integrado|embutido|externo)\b",raw,re.I):
        return None
    compound=compound_search_intent(raw)
    simple=contextual_search_intent(raw) if compound is None else None
    if compound is not None:
        engine,query,_=compound
    elif simple is not None:
        engine,query=simple
        if engine is None:
            if scope is None:return None
            engine='google'
    else:
        return None
    candidates=[e for e in REGISTERED_SEARCH_ENGINES if _one_edit_word(engine,e)]
    needs_engine_confirmation=False
    if engine in REGISTERED_SEARCH_ENGINES:
        corrected=engine
    elif len(candidates)==1:
        corrected=candidates[0]
    elif len(candidates)==0 and engine.isalpha() and len(engine)>=5:
        ranked=sorted((_edit_distance(engine,e),e) for e in REGISTERED_SEARCH_ENGINES)
        if ranked[0][0]>2 or ranked[1][0]-ranked[0][0]<2:return None
        corrected=ranked[0][1]
        needs_engine_confirmation=True
    else:
        return None
    # Keep literal query words, including 'por que', across a scope choice.
    if not query or len(query)>1600 or re.search(r"[;]|\b(?:depois|em seguida|e (?:clique|digite|envie|abra|acesse|pesquise|busque|mova|execute|apague|compre))\b|\b(?:senha|password|token)\b",query,re.I):
        return None
    return {'engine':corrected,'query':query,'scope':scope,
            'engine_correction':engine if engine!=corrected else None,
            'needs_engine_confirmation':needs_engine_confirmation,
            'compound':compound is not None}


def search_scope(goal, preference, selected_internal):
    # An ambiguous/corrected identity is not made certain by a saved scope.
    if goal.get('needs_engine_confirmation'):return 'ask'
    if goal.get('scope') in ('interno','externo'):
        return goal['scope']
    if selected_internal or preference=='internal':
        return 'interno'
    return 'ask'


def search_engine_for_url(url):
    try:host=urlsplit(url).hostname or ''
    except (TypeError,ValueError):return None
    if host in ('google.com','www.google.com','google.com.br','www.google.com.br'):return 'google'
    if host in ('duckduckgo.com','www.duckduckgo.com'):return 'duckduckgo'
    if host in ('youtube.com','www.youtube.com','m.youtube.com'):return 'youtube'
    return None

def search_url(engine,query):
    from urllib.parse import urlencode
    roots={'google':'https://www.google.com/search?','duckduckgo':'https://duckduckgo.com/?','youtube':'https://www.youtube.com/results?'}
    if engine not in roots or not isinstance(query,str) or not query.strip() or len(query)>1600 or any(ord(c)<32 for c in query):
        raise ValueError('Pesquisa ou mecanismo inválido.')
    return public_initial_url(roots[engine]+urlencode({'search_query' if engine=='youtube' else 'q':query.strip()}))

def explicit_external_navigation(text):
    if not isinstance(text,str) or len(text)>1800 or any(ord(c)<32 for c in text):return None
    match=re.fullmatch(r'(?:abra|abrir|acesse|acessar)\s+(?:(?:o|a)\s+)?(.+?)\s+no navegador externo[.!]?',text.strip(),re.I)
    if not match or re.search(r'[;]|\b(?:depois|em seguida|e (?:clique|digite|envie|abra|acesse))\b',match[1],re.I):return None
    return navigation_target(match[1].strip())


def literal_open_target(text):
    """Extract only the existing opening syntax; never infer identity or authority."""
    if not isinstance(text,str) or len(text)>1900 or any(ord(c)<32 for c in text):return None
    match=re.fullmatch(r'(?:abra|abrir|acesse|acessar|navegue para|v[aá] para)\s+(?:(?:o|a)\s+)?(.+?)[.!]?',text.strip(),re.I)
    if not match:return None
    return match[1].strip()


def contextual_site_intent(text):
    """Recognize direct known website names or explicit HTTPS/domain targets.

    Do not consume generic application names, questions or compound commands.
    """
    import unicodedata
    value=literal_open_target(text)
    if value is None:return None
    name=' '.join(''.join(c for c in unicodedata.normalize('NFKD',value.casefold()) if not unicodedata.combining(c)).split())
    if name in ('google','duckduckgo','dukdukgo','wikipedia','wikihow','youtube','ibge'):
        return navigation_target(value)
    if re.fullmatch(r'(?:https://)?(?:[a-z0-9-]+\.)+[a-z]{2,63}(?:[/?#][^\s]*)?',value,re.I):
        return navigation_target(value)
    return None

def shell_browser_context(value):
    """Trusted application shell's selected tab, not a native observation."""
    if not isinstance(value,dict) or set(value)!={'tab_id','local_start'} or type(value['local_start']) is not bool:
        return None
    key=value['tab_id']
    if not isinstance(key,str) or not re.fullmatch(r'web-[a-f0-9-]{16,64}',key):return None
    return {'tab_id':key,'local_start':value['local_start']}
