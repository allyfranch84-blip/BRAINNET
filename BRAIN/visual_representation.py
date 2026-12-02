"""Bounded declarative visual data. No inference, capture, execution or network."""
import json
import math
import re

MAX_JSON=24000

def label(value,limit=100):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or any(ord(c)<32 for c in value):
        raise ValueError('Rótulo inválido.')
    return value.strip()

def rect(value):
    if not isinstance(value,(tuple,list)) or len(value)!=4 or any(type(x) is not int or abs(x)>100000 for x in value):
        raise ValueError('Retângulo inválido.')
    x,y,r,b=value
    if r<=x or b<=y:
        raise ValueError('Retângulo vazio.')
    return list(value)

def items(value,minimum,maximum):
    if not isinstance(value,list) or not minimum<=len(value)<=maximum or any(not isinstance(x,dict) for x in value):
        raise ValueError('Quantidade ou formato inválido.')
    return value

def validate_visual(data):
    """Return only canonical fields; ignore no extra executable attributes."""
    if not isinstance(data,dict) or type(data.get('version')) is not int or data['version']!=1:
        raise ValueError('Versão visual inválida.')
    kind=data.get('type')
    out={'version':1,'type':kind,'title':label(data.get('title'))}
    if kind=='scene':
        from visual_scene import validate_scene
        return validate_scene(data)
    if kind=='simulation':
        from visual_simulation import simulation_spec
        return simulation_spec(data.get('model'),data.get('params'))
    if kind=='bar_chart':
        out['unit']=label(data.get('unit') or 'valor',24)
        out['data']=[]
        for row in items(data.get('data'),1,12):
            v=row.get('value')
            if type(v) not in (int,float) or not 0<=v<=1e12 or not math.isfinite(v):
                raise ValueError('Valor deve ser finito e não negativo, até 10^12.')
            out['data'].append({'label':label(row.get('label'),72),'value':v})
    elif kind=='line_chart':
        out['unit']=label(data.get('unit') or 'valor',24)
        out['data']=[]
        for row in items(data.get('data'),2,40):
            v=row.get('value')
            if v is not None and (type(v) not in (int,float) or not -1e16<=v<=1e16 or not math.isfinite(v)):
                raise ValueError('Valor de série inválido.')
            out['data'].append({'label':label(row.get('label'),72),'value':v})
        if len({r['label'] for r in out['data']})!=len(out['data']) or not any(r['value'] is not None for r in out['data']):
            raise ValueError('Série sem valores ou com períodos repetidos.')
        if 'source' in data:
            out['source']=label(data['source'],180)
    elif kind=='diagram':
        nodes=[{'id':label(n.get('id'),32),'label':label(n.get('label'),72)} for n in items(data.get('nodes'),1,12)]
        ids={n['id'] for n in nodes}
        if len(ids)!=len(nodes):
            raise ValueError('Identificadores repetidos.')
        edges=[]
        for e in items(data.get('edges'),0,16):
            source,target=e.get('from'),e.get('to')
            if not isinstance(source,str) or not isinstance(target,str) or source not in ids or target not in ids or source==target:
                raise ValueError('Ligação inválida.')
            edges.append({'from':source,'to':target})
        out.update(nodes=nodes,edges=edges)
    elif kind=='monitor_layout':
        monitors=[{'label':label(n.get('label'),72),'rect':rect(n.get('rect'))} for n in items(data.get('monitors'),1,8)]
        windows=[{'label':label(n.get('label'),72),'rect':rect(n.get('rect')),
                  'focused':n.get('focused') is True} for n in items(data.get('windows'),0,40)]
        state=data.get('inventory_state','UNKNOWN')
        if state not in ('OBSERVED','PARTIAL','UNAVAILABLE','UNKNOWN','STALE'):
            raise ValueError('Estado de inventário inválido.')
        out.update(monitors=monitors,windows=windows,inventory_state=state)
    else:
        raise ValueError('Tipo visual não suportado.')
    return out

def monitor_visual(snapshot):
    channels=snapshot.get('channels',{})
    spatial=channels.get('spatial',{})
    inventory=channels.get('windows',{})
    if spatial.get('status')!='OBSERVED':
        raise ValueError('Geometria atual indisponível.')
    monitors=[]
    for n in (spatial.get('value') or {}).get('monitors',[])[:8]:
        monitors.append({'label':str(n['device'])[:72],'rect':rect(n['rect'])})
    windows=[]
    if inventory.get('status') in ('OBSERVED','PARTIAL'):
        for w in snapshot.get('windows',[])[:200]:
            if w.get('minimized') is not False:
                continue
            try:
                x,y,r,b=rect(w.get('rect'))
                if r-x<32 or b-y<32:
                    continue
                if not any(min(r,m['rect'][2])>max(x,m['rect'][0]) and min(b,m['rect'][3])>max(y,m['rect'][1]) for m in monitors):
                    continue
                windows.append({'label':str(w.get('app') or 'Aplicativo desconhecido')[:72],
                                'rect':[x,y,r,b],'focused':w.get('hwnd')==snapshot.get('foreground')})
            except (ValueError,TypeError):
                continue
            if len(windows)>=40:
                break
    return validate_visual({'version':1,'type':'monitor_layout','title':'Geometria observada do desktop',
                            'monitors':monitors,'windows':windows,
                            'inventory_state':inventory.get('status') if inventory.get('status') in ('OBSERVED','PARTIAL','STALE','UNAVAILABLE') else 'UNKNOWN'})

def parse_visual(command):
    """Explicit user-supplied data, not an inferred fact or generated code."""
    if len(command)>MAX_JSON:
        raise ValueError('Solicitação visual acima do limite.')
    parts=command.strip().split(None,2)
    if len(parts)<3:
        raise ValueError('Use /visual grafico A=10; B=20 ou /visual diagrama Observar -> Verificar.')
    kind,body=parts[1].casefold(),parts[2]
    if kind=='grafico':
        rows=[]
        for pair in body.split(';'):
            name,sep,value=pair.rpartition('=')
            if not sep:
                raise ValueError('Formato esperado: nome=valor.')
            rows.append({'label':name.strip(),'value':float(value.strip().replace(',','.'))})
        data={'version':1,'type':'bar_chart','title':'Dados informados','unit':'valor','data':rows}
    elif kind=='linha':
        rows=[]
        for pair in body.split(';'):
            name,sep,value=pair.rpartition('=')
            if not sep:raise ValueError('Formato esperado: período=valor.')
            rows.append({'label':name.strip(),'value':float(value.strip().replace(',','.'))})
        data={'version':1,'type':'line_chart','title':'Dados informados','unit':'valor','data':rows}
    elif kind=='diagrama':
        nodes=[{'id':str(i),'label':s.strip()} for i,s in enumerate(body.split('->'))]
        data={'version':1,'type':'diagram','title':'Fluxo informado','nodes':nodes,
              'edges':[{'from':str(i-1),'to':str(i)} for i in range(1,len(nodes))]}
    elif kind=='json':
        data=json.loads(body)
        if not isinstance(data,dict) or data.get('type')=='monitor_layout':
            raise ValueError('Mapa observado só pode vir do sensor; JSON aceita gráfico ou diagrama.')
    else:
        raise ValueError('Formato visual desconhecido.')
    return validate_visual(data)

def visual_text(spec):
    # Markdown is rendered separately from the typed visual payload.
    def esc(s):
        return re.sub(r'([\\\x60*_\[\]<>#|])',r'\\\1',s)
    title=esc(spec['title'])
    if spec['type']=='scene':
        return title+'\n\nIlustração conceitual: '+', '.join(esc(a[3]) for a in spec['shapes'] if a[0]=='text')+'.'
    if spec['type']=='simulation':
        from visual_simulation import simulation_result
        values=simulation_result(spec)
        return title+'\n\nModelo matemático ilustrativo; não é previsão nem medição. Parâmetros iniciais: '+', '.join(k+'='+str(v) for k,v in spec['params'].items())+'\n\nResultados iniciais: '+', '.join(k+'='+format(v,'.6g') for k,v in values.items())+'. Ajustes interativos são locais ao componente.'
    if spec['type']=='bar_chart':
        return title+'\n\n'+'\n'.join('- '+esc(r['label'])+': '+format(r['value'],'.12g')+' '+esc(spec['unit']) for r in spec['data'])
    if spec['type']=='line_chart':
        return title+'\n\n'+'\n'.join('- '+esc(r['label'])+': '+('sem dado publicado' if r['value'] is None else format(r['value'],'.12g')+' '+esc(spec['unit'])) for r in spec['data'])+ ('\n\nFonte: '+esc(spec['source']) if 'source' in spec else '')
    if spec['type']=='diagram':
        names={n['id']:esc(n['label']) for n in spec['nodes']}
        return title+'\n\n'+'\n'.join('- '+names[e['from']]+' → '+names[e['to']] for e in spec['edges'])+'\n\nEtapas: '+', '.join(names.values())
    return title+'\n\n'+'\n'.join('- '+esc(m['label'])+': '+str(m['rect'][2]-m['rect'][0])+' × '+str(m['rect'][3]-m['rect'][1]) for m in spec['monitors'])+'\n\nInventário de janelas: '+spec['inventory_state']+'; contornos elegíveis: '+str(len(spec['windows']))+'.\n'+'\n'.join('- '+esc(w['label'])+(' (foco)' if w['focused'] else '')+' — '+str(w['rect']) for w in spec['windows'])+'\n\nContornos geométricos, não captura de tela; conteúdo e oclusão não verificados.'
