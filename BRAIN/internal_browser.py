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
    return p._replace(netloc=host).geturl()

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
