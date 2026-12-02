"""Fixed mathematical simulations; no dynamic expression evaluation."""
import math
import re
import unicodedata

MODELS={
    'compound': ('Juros compostos', {'principal':(0,1000000,100,1000),'rate':(-20,30,0.5,5),'years':(1,40,1,10)}),
    'projectile': ('Lançamento oblíquo ideal', {'speed':(1,100,1,20),'angle':(5,85,1,45),'gravity':(1,30,0.1,9.8)}),
    'workflow': ('Orçamento de inferência por reutilização', {'tasks':(1,1000,1,100),'reuse':(0,100,1,80),'tokens':(0,10000,100,1000)}),
}

def simulation_spec(model, params=None):
    if not isinstance(model,str) or model not in MODELS:
        raise ValueError('Simulador desconhecido.')
    title,fields=MODELS[model]
    if params is None:params={}
    if not isinstance(params,dict) or set(params)-set(fields):
        raise ValueError('Parâmetros desconhecidos.')
    result={}
    for key,(lo,hi,step,default) in fields.items():
        value=params.get(key,default)
        if type(value) not in (int,float) or not lo<=value<=hi or not math.isfinite(value):
            raise ValueError('Parâmetro fora dos limites: '+key)
        if key in ('years','tasks','reuse','tokens') and int(value)!=value:
            raise ValueError('Parâmetro deve ser inteiro: '+key)
        result[key]=value
    return {'version':1,'type':'simulation','title':title,'model':model,'params':result}

def simulation_result(spec):
    p=spec['params']
    if spec['model']=='compound':
        return {'final':p['principal']*(1+p['rate']/100)**p['years']}
    if spec['model']=='projectile':
        a=math.radians(p['angle']);v=p['speed'];g=p['gravity']
        return {'range':v*v*math.sin(2*a)/g,'height':(v*math.sin(a))**2/(2*g),'duration':2*v*math.sin(a)/g}
    if spec['model']=='workflow':
        total=p['tasks']*p['tokens']
        return {'baseline':total,'estimated':total*(1-p['reuse']/100)}
    raise ValueError('Simulação desconhecida.')

def simulation_request(text):
    q=' '.join(''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c)).split())
    if q=='/simular' or q.startswith('/simular '):
        aliases={'juros':'compound','lancamento':'projectile','workflow':'workflow'}
        return aliases.get(q[9:].strip(),'unknown')
    if re.fullmatch(r'(?:crie|faca|gere|mostre|quero)(?: uma)? simulacao(?: interativa)? (?:de|do|dos) (?:juros compostos|lancamento obliquo|economia de tokens)[?.!]?',q):
        return 'compound' if 'juros' in q else 'projectile' if 'lancamento' in q else 'workflow'
    return None
