"""Natural visualization routing and bounded public time series. No LLM or private query upload."""
import datetime
import json
import math
import re
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from visual_representation import validate_visual, parse_visual

COUNTRIES={'brasil':('BRA','Brasil'),'brasileira':('BRA','Brasil'),'brasileiro':('BRA','Brasil'),
           'argentina':('ARG','Argentina'),'chile':('CHL','Chile'),'portugal':('PRT','Portugal'),
           'china':('CHN','China'),'estados unidos':('USA','Estados Unidos'),'india':('IND','Índia'),
           'japao':('JPN','Japão'),'alemanha':('DEU','Alemanha'),'mundo':('WLD','Mundo')}
INDICATORS={
 'growth':('NY.GDP.MKTP.KD.ZG','Crescimento real anual do PIB','%'),
 'gdp':('NY.GDP.MKTP.CD','PIB nominal','US$ correntes'),
 'inflation':('FP.CPI.TOTL.ZG','Inflação anual dos preços ao consumidor','%'),
 'population':('SP.POP.TOTL','População total','habitantes'),
 'unemployment':('SL.UEM.TOTL.ZS','Desemprego (estimativa modelada da OIT)','%'),
 'life':('SP.DYN.LE00.IN','Esperança de vida ao nascer','anos'),
 'internet':('IT.NET.USER.ZS','Pessoas que usam a internet','%'),
 'emissions':('EN.ATM.CO2E.PC','Emissões de CO₂ per capita','t por pessoa'),
}
def normalized(text):
    return ' '.join(''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c)).split())

def is_chart_request(text):
    if not isinstance(text,str) or len(text)>24000:return False
    q=normalized(text)
    if re.search(r'\b(?:sem grafico|so texto|apenas texto|nao (?:faca|crie|gere|mostre|quero))\b',q):return False
    # Implicit comparisons only when a complete numeric series is present.
    if re.match(r'^(?:compare|comparar|mostre a evolucao|analise a tendencia|visualize)\b',q):
        try:return supplied_chart(text) is not None
        except ValueError:return False
    return bool(re.match(r'^(?:por favor[, ]+)?(?:crie|criar|faca|fazer|gere|gerar|mostre|exiba|desenhe|monte|quero(?: ver)?)\s+(?:(?:um|uma|o|a)\s+)?(?:grafico|grafica|grafiqu[eoa])\b',normalized(text)))

def query_plan(text, *, year=None):
    q=normalized(text)
    # Do not silently choose a country, metric or conflicting date range.
    countries={v for key,v in COUNTRIES.items() if re.search(r'\b'+re.escape(key)+r'\b',q)}
    if len(countries)!=1:return None
    metrics=[]
    for key,pattern in [('growth',r'\b(?:crescimento(?: real)?(?: do pib)?|economia)\b'),
                        ('gdp',r'\b(?:pib nominal|pib em dolar(?:es)?|produto interno bruto)\b'),
                        ('inflation',r'\b(?:inflacao|precos ao consumidor)\b'),
                        ('population',r'\bpopulacao\b'),('unemployment',r'\bdesemprego\b'),
                        ('life',r'\b(?:esperanca|expectativa) de vida\b'),
                        ('internet',r'\b(?:uso da internet|usuarios de internet)\b'),
                        ('emissions',r'\bemissoes de co2 per capita\b')]:
        if re.search(pattern,q):metrics.append(key)
    if not metrics and re.search(r'\bpib\b',q):metrics=['growth']
    if len(metrics)!=1:return None
    # Unsupported measures and granularities must not be silently substituted.
    if re.search(r'\b(?:mensal|trimestral|projecao|previsao|selic|ipca|renda per capita|pib per capita|pib em reais|nominal em reais|por estado|por setor|setorial|acumulad[oa])\b',q):return None
    current=year or datetime.date.today().year
    last=current-1;first=last-9
    span=re.search(r'\bultim[oa]s?\s+(\d{1,3})\s+anos?\b',q)
    explicit=re.findall(r'\b(?:19|20)\d{2}\b',q)
    if span and explicit:return None
    if span:
        n=int(span[1])
        if not 2<=n<=40:return None
        first=last-n+1
    elif len(explicit)==2:
        first,last=map(int,explicit)
    elif explicit:return None
    if not 1960<=first<last<=current or last-first>=40:return None
    country,name=next(iter(countries))
    indicator,title,unit=INDICATORS[metrics[0]]
    return {'country':country,'country_name':name,'indicator':indicator,'title':title,'unit':unit,'first':first,'last':last}

def supplied_chart(text):
    """Consume the entire series, preserving order, units and decimal commas."""
    if len(text)>12000:return None
    header,sep,body=text.partition(':')
    if not sep:
        start=re.match(r'^(?:compare|comparar|visualize|(?:crie|gere|faça|mostre) (?:um )?gr[aá]fico(?: de (?:barras|linhas))?(?: com)?)\s+(.+)$',text.strip(),re.I|re.S)
        if not start or '=' not in start[1]:return None
        header,body=text[:start.start(1)],start[1]
    q=normalized(header)
    pairs=re.split(r'\s*(?:;|\n|,(?=\s+\D)|\s+e\s+)\s*',body.strip().rstrip('.'),flags=re.I)
    if len(pairs)<2:return None
    rows=[];units=set()
    for pair in pairs:
        m=re.fullmatch(r'\s*([^=;:\n]{1,72}?)\s*(?:=|:|\s)\s*([+-]?\d+(?:[.,]\d+)?)\s*(%|kg|km|ms|s|h|mb|gb|reais|unidades)?\s*',pair,re.I)
        if not m or not m[1].strip():return None
        rows.append({'label':m[1].strip(),'value':float(m[2].replace(',','.'))})
        units.add((m[3] or '').lower())
    if len(units)!=1 or len({normalized(r['label']) for r in rows})!=len(rows):
        raise ValueError('Unidades incompatíveis ou nomes repetidos.')
    time_label=r'(?:(?:19|20)\d\d|jan(?:eiro)?|fev(?:ereiro)?|mar(?:co)?|abr(?:il)?|mai[o]?|jun(?:ho)?|jul(?:ho)?|ago(?:sto)?|set(?:embro)?|out(?:ubro)?|nov(?:embro)?|dez(?:embro)?|(?:dia|mes|ano|semana|t)\s*\d+)'
    temporal=all(re.fullmatch(time_label,normalized(r['label'])) for r in rows)
    line=bool(re.search(r'\b(?:linhas?|evolucao|tendencia|serie temporal)\b',q)) or temporal
    bars=bool(re.search(r'\b(?:barras?|colunas?)\b',q))
    if not bars and (len(rows)>12 or any(r['value']<0 for r in rows)):line=True
    kind='line_chart' if line and not bars else 'bar_chart'
    return validate_visual({'version':1,'type':kind,'title':'Evolução' if temporal and kind=='line_chart' else 'Dados informados',
                            'unit':units.pop() or 'valor','data':rows})


def flow_request(text):
    q=normalized(text)
    if re.search(r'\b(?:sem (?:diagrama|fluxograma)|apenas texto|so texto)\b',q):return False
    return bool(re.match(r'^(?:por favor[, ]+)?(?:(?:crie|criar|gere|gerar|monte|faca|fazer|mostre|desenhe|quero(?: ver)?|organize)\s+(?:(?:um|o)\s+)?)?(?:fluxograma|diagrama de fluxo|fluxo de etapas)\b',q)
                or re.match(r'^(?:explique|mostre|organize|represente|descreva)\b.*\b(?:em|com|como|usando) (?:um )?fluxograma\b',q)
                or (re.match(r'^(?:organize|mostre|explique|represente)\b',q) and ':' in q and ('->' in q or '→' in q)))


def supplied_flow(text):
    if not flow_request(text):return None
    header,sep,body=text.partition(':')
    if not sep:return None
    parts=re.split(r'\s*(?:-+>|→|;|\n)\s*',body.strip())
    if len(parts)<2:return None
    if any(not part.strip() or len(part)>72 for part in parts):raise ValueError('Etapa inválida')
    spec=parse_visual('/visual diagrama '+' -> '.join(parts))
    spec['title']='Fluxograma'
    return spec

def fetch_series(plan, *, timeout=8, opener=None):
    if plan['country'] not in {x[0] for x in COUNTRIES.values()} or plan['indicator'] not in {x[0] for x in INDICATORS.values()}:
        raise ValueError('Provedor fora do catálogo.')
    first,last=plan['first'],plan['last']
    if type(first) is not int or type(last) is not int or not 1960<=first<last or last-first>=40:
        raise ValueError('Período inválido.')
    # Annual WDI values refer to completed years. An explicit current-year
    # request keeps the year on the chart but does not ask for a future release.
    published_end=min(last,datetime.date.today().year-1)
    if published_end<first:raise ValueError('Nenhum ano encerrado no período.')
    url='https://api.worldbank.org/v2/country/'+plan['country']+'/indicator/'+plan['indicator']+'?'+urlencode({'format':'json','date':f'{first}:{published_end}','per_page':100,'source':2})
    req=Request(url,headers={'Accept':'application/json','User-Agent':'BRAINNET/visual-public-data'})
    with (opener or urlopen)(req,timeout=timeout) as response:
        raw=response.read(256*1024+1)
    if len(raw)>256*1024:raise ValueError('Resposta acima do limite.')
    payload=json.loads(raw)
    if not isinstance(payload,list) or len(payload)!=2 or not isinstance(payload[1],list):
        raise ValueError('Resposta de série indisponível.')
    values={}
    for row in payload[1]:
        if not isinstance(row,dict) or row.get('countryiso3code')!=plan['country'] or (row.get('indicator') or {}).get('id')!=plan['indicator']:
            continue
        date=row.get('date')
        if not isinstance(date,str) or not re.fullmatch(r'\d{4}',date) or not first<=int(date)<=published_end:continue
        v=row.get('value')
        if v is not None and (type(v) not in (int,float) or not -1e16<=v<=1e16 or not math.isfinite(v)):
            raise ValueError('Dado inválido no provedor.')
        if date in values:raise ValueError('Período duplicado no provedor.')
        values[date]=v
    if not any(v is not None for v in values.values()):
        raise ValueError('Nenhum valor publicado para esse período.')
    meta=payload[0] if isinstance(payload[0],dict) else {}
    updated=meta.get('lastupdated')
    source='Banco Mundial — WDI / '+plan['indicator']+((' · atualização '+updated) if isinstance(updated,str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}',updated) else '')
    spec=validate_visual({'version':1,'type':'line_chart','title':plan['title']+' — '+plan['country_name'],
       'unit':plan['unit'],'source':source,'data':[{'label':str(y),'value':values.get(str(y))} for y in range(first,last+1)]})
    return spec,url
