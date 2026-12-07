"""Explicit public HTTPS document ingestion. No browser, scripts, auth or proxy.
Pin a validated public DNS address and retain TLS hostname verification.
No redirects, private networks, URL credentials, query secrets or downloads.
"""
import re
import ipaddress
import socket
import ssl
import http.client
from urllib.parse import urlsplit
from html.parser import HTMLParser
from time import monotonic

WIKI=re.compile(r"https://pt\.wikipedia\.org/\?(?:oldid|curid)=[1-9][0-9]{0,19}")
WEB=re.compile(r"https://(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}(?:/[A-Za-z0-9._~!$&'+,;=:@%/-]*)?")
MAX_BYTES=256*1024
MAX_TEXT=2400

def public_reference(url):
    if not isinstance(url,str) or not 1<=len(url)<=500:return False
    if not (WIKI.fullmatch(url) or WEB.fullmatch(url)):return False
    host=urlsplit(url).hostname
    return not (host.endswith(('.local','.internal','.localhost','.test','.invalid','.example','.onion','.home','.lan')) or host=='localhost')

def public_ip(address):
    ip=ipaddress.ip_address(address)
    return ip.version==4 and ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local)

class PublicReference:
    # Preserve callers of the old compiled-regex contract.
    def fullmatch(self,value):
        return public_reference(value)

def _resolve(host):
    rows=socket.getaddrinfo(host,443,family=socket.AF_INET,type=socket.SOCK_STREAM)
    ips=tuple(dict.fromkeys(row[4][0] for row in rows))
    if not ips or not all(public_ip(ip) for ip in ips):raise ValueError('NON_PUBLIC_HOST')
    return ips[0]

class _PinnedHTTPS(http.client.HTTPSConnection):
    def __init__(self,host,ip,timeout):
        super().__init__(host,443,timeout=timeout,context=ssl.create_default_context())
        self._ip=ip
    def connect(self):
        raw=socket.create_connection((self._ip,443),self.timeout)
        try:self.sock=self._context.wrap_socket(raw,server_hostname=self.host)
        except BaseException:
            raw.close()
            raise

class _Text(HTMLParser):
    SKIP={'script','style','noscript','nav','header','footer','aside','form','svg','template','button'}
    BLOCK={'p','div','section','article','main','h1','h2','h3','li','br','td','blockquote'}
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip=[];self.title=[];self.h1=[];self.parts=[];self.main=[]
        self.in_title=False;self.in_h1=False;self.primary=0
    def handle_starttag(self,tag,attrs):
        if tag in self.SKIP:self.skip.append(tag)
        if self.skip:return
        if tag=='title':self.in_title=True
        if tag=='h1':self.in_h1=True
        if tag in ('main','article'):self.primary+=1
        if tag in self.BLOCK:self.handle_data(' ')
    def handle_endtag(self,tag):
        if self.skip:
            if tag==self.skip[-1]:self.skip.pop()
            return
        if tag=='title':self.in_title=False
        if tag=='h1':self.in_h1=False
        if tag in self.BLOCK:self.handle_data(' ')
        if tag in ('main','article'):self.primary=max(0,self.primary-1)
    def handle_data(self,data):
        if self.skip:return
        if self.in_title:self.title.append(data);return
        if self.in_h1:self.h1.append(data);return
        self.parts.append(data)
        if self.primary:self.main.append(data)

def extract_html(html,url):
    p=_Text();p.feed(html);p.close()
    title=' '.join(''.join(p.h1 or p.title).split())[:160]
    text=' '.join(''.join(p.main or p.parts).split())
    if not title or not text:raise ValueError('NO_READABLE_TEXT')
    # Never extract a fabricated sentence at the truncation boundary.
    return dict(title=title,extract=text[:MAX_TEXT],url=url,
                truncated=len(text)>MAX_TEXT)

def fetch_public_link(url,*,timeout=5,resolver=_resolve,connection=_PinnedHTTPS):
    if not public_reference(url):raise ValueError('INVALID_PUBLIC_HTTPS')
    parsed=urlsplit(url);host=parsed.hostname
    start=monotonic();ip=resolver(host)
    if not public_ip(ip):raise ValueError('NON_PUBLIC_HOST')
    left=timeout-(monotonic()-start)
    if left<=0:raise TimeoutError('FETCH_DEADLINE')
    conn=connection(host,ip,left)
    try:
        target=parsed.path or '/'
        if parsed.query:target+='?'+parsed.query
        conn.request('GET',target,headers={'Accept':'text/html,text/plain','Accept-Encoding':'identity','User-Agent':'BRAINNET local public study','Connection':'close'})
        response=conn.getresponse()
        if response.status!=200:raise ValueError('HTTP_STATUS_'+str(response.status))
        content=response.headers.get_content_type()
        if content not in ('text/html','text/plain') or response.headers.get('Content-Encoding','identity').lower()!='identity':
            raise ValueError('UNSUPPORTED_CONTENT')
        data=response.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES or monotonic()-start>timeout:raise ValueError('FETCH_LIMIT')
        charset=response.headers.get_content_charset() or 'utf-8'
        body=data.decode(charset,errors='replace')
        if content=='text/html':return extract_html(body,url)
        text=' '.join(body.split())
        if not text:raise ValueError('NO_READABLE_TEXT')
        title=parsed.path.rstrip('/').rsplit('/',1)[-1] or host
        return dict(title=title[:160],extract=text[:MAX_TEXT],url=url,truncated=len(text)>MAX_TEXT)
    except http.client.HTTPException as exc:
        raise OSError('HTTP_PROTOCOL_ERROR') from exc
    finally:conn.close()

def queue_item(value):
    from memory_maintenance import public_seed
    if not isinstance(value,str):return None
    value=value.strip()
    if public_reference(value):return ('link',value)
    term=public_seed(value)
    return ('topic',term) if term else None
