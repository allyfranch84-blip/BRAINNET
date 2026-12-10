"""Declarative explanatory scenes, not executable model-generated code."""
import json
import re
import math
import unicodedata

PALETTE=('blue','teal','purple','orange','green','red','gray','ink','none')
MAX_SHAPES=64
W,H=1000,700

def _number(v,lo,hi):
    if type(v) not in (int,float) or not math.isfinite(v) or not lo<=v<=hi:
        raise ValueError('Coordenada ou dimensão inválida.')
    return v

def _label(v,n):
    if not isinstance(v,str) or not v.strip() or len(v)>n or any(ord(c)<32 for c in v):
        raise ValueError('Texto visual inválido.')
    return v.strip()

def _color(v):
    if v not in PALETTE:raise ValueError('Cor inválida.')
    return v

def validate_scene(data):
    if not isinstance(data,dict) or data.get('type')!='scene' or type(data.get('version')) is not int or data['version']!=1:
        raise ValueError('Cena inválida.')
    shapes=data.get('shapes')
    if not isinstance(shapes,list) or not 1<=len(shapes)<=MAX_SHAPES:
        raise ValueError('Quantidade de elementos inválida.')
    out=[]
    for a in shapes:
        if not isinstance(a,list) or not a:raise ValueError('Elemento inválido.')
        t=a[0]
        if t in ('rect','ellipse') and len(a)==6:
            _,x,y,w,h,c=a
            x=_number(x,0,W);y=_number(y,0,H)
            w=_number(w,1,W-x);h=_number(h,1,H-y)
            out.append([t,x,y,w,h,_color(c)])
        elif t in ('line','arrow') and len(a)==6:
            _,x,y,r,b,c=a
            out.append([t,_number(x,0,W),_number(y,0,H),_number(r,0,W),_number(b,0,H),_color(c)])
        elif t=='curve' and len(a)==8:
            _,x,y,cx,cy,r,b,c=a
            out.append([t,_number(x,0,W),_number(y,0,H),_number(cx,0,W),_number(cy,0,H),_number(r,0,W),_number(b,0,H),_color(c)])
        elif t=='text' and len(a)==6:
            _,x,y,label,c,sz=a
            out.append([t,_number(x,0,W),_number(y,0,H),_label(label,90),_color(c),_number(sz,14,42)])
        else:raise ValueError('Primitiva visual não suportada.')
    if not any(a[0]!='text' and a[-1]!='none' for a in out):raise ValueError('Cena sem formas visíveis.')
    return {'version':1,'type':'scene','title':_label(data.get('title'),100),'shapes':out}

def is_explanatory_visual(text):
    if not isinstance(text,str) or len(text)>12000:return False
    q=' '.join(''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c)).split())
    if q.startswith(('/visual criar ','/visual montar ')):return True
    if q.startswith('/') or re.match(r'^(?:nao|nunca|evite)\b',q):return False
    # Do not steal explicit physical creation or external application requests.
    if re.search(r'\b(?:no|na|usando o|usando a|pelo|pela)\s+(?:paint|krita|gimp|inkscape|blender|photoshop|powerpoint|canva|mouse|desktop|tela)\b',q):return False
    if re.match(r'^(?:explique|me explique|ensine|ilustre|represente)\s+visualmente\b',q):return True
    # Drawing is an output capability, independent of the depicted subject.
    # A chart still needs the quantitative route; a photo needs a provider.
    # This route only produces declarative content, never desktop input.
    if re.match(r'^(?:por favor[, ]+)?(?:desenhe|desenhar|ilustre)\s+\S',q):
        if not re.match(r'^(?:por favor[, ]+)?(?:desenhe|desenhar|ilustre)\s+(?:(?:um|uma|o|a)\s+)?(?:grafico|grafica|foto|fotografia|imagem)\b',q):
            return True
    if re.match(r'^(?:explique|me explique|ensine|mostre|como funciona)\b',q) and re.search(r'\b(?:com|usando|por meio de)\s+(?:(?:um|uma)\s+)?(?:diagrama|esquema visual|ilustracao|desenho|representacao visual|grafico conceitual)\b',q):return True
    return bool(re.match(r'^(?:(?:por favor[, ]+)?(?:crie|criar|faca|fazer|gere|gerar|mostre|exiba|desenhe|monte|quero(?: ver)?)\s+(?:(?:um|uma|o|a)\s+)?(?:diagrama|esquema visual|ilustracao|desenho|representacao visual|representacao(?=\s+(?:de|do|da|sobre)\b)|grafico conceitual|paisagem|cena visual)|(?:diagrama|representacao visual|esquema visual)\s+(?:de|do|da|sobre))\b',q))

# The intermediate grammar uses named attributes. The stable renderer ABI
# remains the original positional arrays; it is not exposed as model work.
SHAPE_FIELDS={
    'rect':('x','y','width','height','color'),
    'ellipse':('x','y','width','height','color'),
    'circle':('x','y','size','color'),
    'square':('x','y','size','color'),
    'line':('x1','y1','x2','y2','color'),
    'arrow':('x1','y1','x2','y2','color'),
    'curve':('x1','y1','cx','cy','x2','y2','color'),
    'text':('x','y','label','color','size'),
}

def visual_output_schema(kind=None):
    """Backend-constrained draft; no executable code or factual chart branch."""
    def obj(properties):
        return {'type':'object','properties':properties,'required':list(properties),'additionalProperties':False}
    def string(limit):
        return {'type':'string','minLength':1,'maxLength':limit}
    def array(item,lo,hi):
        return {'type':'array','items':item,'minItems':lo,'maxItems':hi}
    def number(lo,hi):
        return {'type':'number','minimum':lo,'maximum':hi}
    variants=[]
    for shape_kind,fields in SHAPE_FIELDS.items():
        p={'kind':{'type':'string','enum':[shape_kind]}}
        for key in fields:
            if key=='color':p[key]={'type':'string','enum':list(PALETTE if shape_kind not in ('text','arrow') else PALETTE[:-1])}
            elif key=='label':p[key]=string(90)
            elif key=='size':p[key]=number(14,42) if shape_kind=='text' else number(1,H)
            elif key in ('width','height'):p[key]=number(1,W if key=='width' else H)
            else:p[key]=number(0,H if key in ('y','y1','y2','cy') else W)
        variants.append(obj(p))
    from visual_primitives import macro_schemas
    scene=obj({'type':{'type':'string','enum':['scene']},'title':string(100),
        'shapes':array({'anyOf':variants+macro_schemas()},1,MAX_SHAPES)})
    diagram=obj({'type':{'type':'string','enum':['diagram']},'title':string(100),
        'nodes':array(obj({'id':string(32),'label':string(72)}),1,12),
        'edges':array(obj({'from':string(32),'to':string(32)}),0,16)})
    from visual_composition import ANCHORS,FRAMES,MAX_OBJECTS
    object_schema=obj({'id':string(32),'parent':{'type':'string','maxLength':32},
        'label':{'type':'string','maxLength':48},
        'frame':{'type':'string','enum':list(FRAMES)},'color':{'type':'string','enum':list(PALETTE[:-1])},
        'width':number(4,100),'height':number(4,100),'anchor':{'type':'string','enum':list(ANCHORS)},
        'parts':array({'anyOf':[variant for variant in variants if variant['properties']['kind']['enum']!=['text']]},0,16)})
    assembly=obj({'type':{'type':'string','enum':['assembly']},'title':string(100),
        'objects':array(object_schema,1,MAX_OBJECTS)})
    from visual_relations import relation_schema
    branches={'scene':scene,'diagram':diagram,'assembly':assembly,'relation_map':relation_schema()}
    if kind is not None and kind not in branches:raise ValueError('Tipo de proposta desconhecido.')
    return obj({'explanation':string(3000),'visual':branches[kind] if kind else {'anyOf':list(branches.values())}})

class VisualDraftError(ValueError):
    def __init__(self,code,path,detail=None):
        self.code=code;self.path=path
        super().__init__(code+' em '+path+(': '+detail if detail else ''))

def compile_shape(shape,index):
    path='visual.shapes['+str(index)+']'
    if isinstance(shape,list):
        return shape # legacy v1 proposals still validated by the same renderer
    if not isinstance(shape,dict):raise VisualDraftError('INVALID_SHAPE_OBJECT',path)
    kind=shape.get('kind')
    if not isinstance(kind,str) or kind not in SHAPE_FIELDS:
        raise VisualDraftError('UNSUPPORTED_PRIMITIVE',path+'.kind')
    fields=SHAPE_FIELDS[kind]
    for key in fields:
        if key not in shape:raise VisualDraftError('MISSING_SHAPE_FIELD',path+'.'+key)
    if set(shape)!=set(fields)|{'kind'}:
        raise VisualDraftError('UNEXPECTED_SHAPE_FIELD',path)
    if kind in ('circle','square'):
        return ['ellipse' if kind=='circle' else 'rect',shape['x'],shape['y'],shape['size'],shape['size'],shape['color']]
    return [kind]+[shape[key] for key in fields]

def scene_prompt(text):
    from visual_primitives import MACRO_PROMPT
    from visual_relations import RELATION_PROMPT
    return """Crie a representação visual solicitada pelo usuário. Entregue somente JSON com explanation (descrição breve) e visual (objeto).
OBJETIVO: fidelidade ao pedido. Uma única forma basta quando uma única forma foi solicitada. Não acrescente textos, linhas, setas, molduras ou objetos alheios ao pedido. Preserve quantidades, cores, proporções e relações espaciais. Use rótulos quando necessários à explicação. Distribua componentes distintos pelo espaço útil; preserve contenção e sobreposição apenas quando representarem uma relação real. Posicione rótulos próximos aos seus objetos, sem colidir com outros rótulos. Use curvas e combinações de formas para representar contornos, não apenas caixas genéricas.
FORMATO: visual tem type, title e shapes (scene), nodes e edges (diagram), ou objects (assembly). Use scene para formas simples ou composição livre; assembly para objetos compostos com partes internas distintas. Use diagram para relações abstratas. O compilador acrescenta version. Cada shape é um objeto com kind e atributos nomeados segundo o esquema da saída. Não use listas posicionais. A ordem de shapes determina a ordem de desenho: primeiro fundo/contêiner, depois elementos internos.
Tipos de forma: rect, ellipse, circle, square, line, arrow, curve, text. Atributos: rect/ellipse usam x,y,width,height,color; circle/square usam x,y,size,color (size é diâmetro/lado); line/arrow usam x1,y1,x2,y2,color; curve acrescenta cx,cy; text usa x,y,label,color,size. Tela 1000 por 700. x,y de formas são o canto superior esquerdo. Texto centralizado, size entre 14 e 42. Cores permitidas: blue, teal, purple, orange, green, red, gray, ink, none. Use números reais para geometria. De 1 a 64 elementos, sem mínimo artificial. Diagramas: nodes com id e label; edges com from e to. Para assembly: objects é uma lista de objetos com id único, parent (id do contêiner, vazio apenas na raiz), label (vazio se não for necessário), frame (ellipse, rect ou none), color, width e height (percentuais de 4 a 100 do contêiner), anchor (auto, center, top, bottom, left, right, top_left, top_right, bottom_left, bottom_right), parts (formas locais no mesmo sistema 1000 x 700, sem textos). A raiz ocupa a região central; width/height 100 usam toda essa região. Filhos são distribuídos automaticamente dentro do contêiner sem colisão entre irmãos. Use tamanhos proporcionais moderados para vários filhos; o compilador não reduz silenciosamente dimensões. Um objeto pode combinar curvas e formas locais para expressar sua estrutura interna; frame none significa que o contêiner não é desenhado. Use label somente para partes que devem ser identificadas; o compilador conecta cada rótulo ao objeto. Não use assembly para relações que dependam de sobreposição entre irmãos. Até 12 objetos, 16 partes por objeto e 64 primitivas finais incluindo rótulos.
Não invente medições ou fontes. Não gere código.
"""+MACRO_PROMPT+RELATION_PROMPT+"\nPedido do usuário: "+json.dumps(text[:6000],ensure_ascii=False)

def compile_visual_draft(draft):
    """The renderer owns protocol metadata, not the model.

    Accept an unversioned model draft or an unambiguous representation of
    the current version. Do not migrate unknown versions or relax geometry.
    The public/imported visual validator remains strict.
    """
    from visual_representation import validate_visual
    if not isinstance(draft,dict) or draft.get('type') not in ('scene','diagram'):
        raise ValueError('Somente ilustrações conceituais ou diagramas gerados; dados quantitativos exigem fonte.')
    if 'version' in draft:
        version=draft['version']
        if not (type(version) in (int,float) and version==1 or isinstance(version,str) and version=='1'):
            raise ValueError('Versão visual inválida.')
    prepared={**draft,'version':1}
    if draft['type']=='scene':
        shapes=draft.get('shapes')
        if not isinstance(shapes,list) or not 1<=len(shapes)<=MAX_SHAPES:
            raise VisualDraftError('SHAPE_COUNT','visual.shapes')
        prepared['shapes']=[]
        from visual_primitives import KINDS, expand_visual_macro
        for index,shape in enumerate(shapes):
            path='visual.shapes['+str(index)+']'
            if isinstance(shape,dict) and shape.get('kind') in KINDS:
                try:
                    rows=expand_visual_macro(shape)
                except (ValueError,TypeError,OverflowError) as exc:
                    raise VisualDraftError('INVALID_VISUAL_MACRO',path,str(exc)) from exc
            else:
                rows=[compile_shape(shape,index)]
            if len(prepared['shapes'])+len(rows)>MAX_SHAPES:
                raise VisualDraftError('SHAPE_COUNT',path)
            for row in rows:
                try:
                    validate_scene({'version':1,'type':'scene','title':'Validação',
                        'shapes':[row,['rect',0,0,1,1,'ink']]})
                except (ValueError,TypeError,OverflowError) as exc:
                    raise VisualDraftError(visual_failure_code(exc),path,str(exc)) from exc
                prepared['shapes'].append(row)
    return validate_visual(prepared)

def parse_generated_visual(raw,*,return_graph=False,required_kind=None):
    if not isinstance(raw,str) or len(raw)>24000:raise ValueError('Resposta visual acima do limite.')
    raw=raw.strip()
    match=re.fullmatch(r'\x60{3}(?:json|brainnet-viz)?\s*\n(.*?)\n\x60{3}',raw,re.S|re.I)
    if match:raw=match[1].strip()
    data=json.loads(raw)
    if not isinstance(data,dict) or not isinstance(data.get('visual'),dict):raise ValueError('Contrato visual ausente.')
    if data['visual'].get('type') not in ('scene','diagram','assembly','relation_map'):raise ValueError('Somente ilustrações conceituais ou diagramas gerados; dados quantitativos exigem fonte.')
    explanation=data.get('explanation')
    if not isinstance(explanation,str) or not explanation.strip() or len(explanation)>3000:raise ValueError('Explicação inválida.')
    draft=data['visual'];graph=None
    if required_kind is not None and draft['type']!=required_kind:
        raise VisualDraftError('REPRESENTATION_MISMATCH','visual.type')
    if draft['type']=='assembly':
        if 'version' in draft and (type(draft['version']) is not int or draft['version']!=1):
            raise ValueError('Versão visual inválida.')
        from visual_composition import compile_assembly
        spec,graph=compile_assembly(draft)
    elif draft['type']=='relation_map':
        if 'version' in draft and (type(draft['version']) is not int or draft['version']!=1):
            raise ValueError('Versão visual inválida.')
        from visual_relations import compile_relation_map
        from visual_representation import validate_visual
        from visual_layout import audit_scene
        try:
            spec,graph=compile_relation_map({k:v for k,v in draft.items() if k!='version'})
            spec=validate_visual(spec)
            audit=audit_scene(spec)
            graph['label_layout_clear']=not audit['label_collision_pairs'] and not audit['label_margin_violations']
        except (ValueError,TypeError,OverflowError) as exc:
            raise VisualDraftError('INVALID_RELATION_MAP','visual.relations',str(exc)) from exc
    else:
        spec=compile_visual_draft(draft)
    return (explanation.strip(),spec,graph) if return_graph else (explanation.strip(),spec)

def visual_failure_code(exc):
    """Stable failure categories; never disclose raw model output in logs."""
    if isinstance(exc,VisualDraftError):return exc.code
    if isinstance(exc,json.JSONDecodeError):return 'INVALID_JSON'
    if isinstance(exc,(TypeError,OverflowError)):return 'INVALID_VALUE_TYPE'
    message=str(exc)
    return {
        'Contrato visual ausente.':'MISSING_VISUAL_CONTRACT',
        'Explicação inválida.':'INVALID_EXPLANATION',
        'Resposta visual acima do limite.':'OUTPUT_SIZE_LIMIT',
        'Cena inválida.':'INVALID_SCENE',
        'Rótulo inválido.':'INVALID_TITLE_OR_NODE_LABEL',
        'Elemento inválido.':'INVALID_SHAPE_ARRAY',
        'Cena sem formas visíveis.':'NO_VISIBLE_SHAPES',
        'Somente ilustrações conceituais ou diagramas gerados; dados quantitativos exigem fonte.':'UNSUPPORTED_VISUAL_TYPE',
        'Quantidade de elementos inválida.':'SHAPE_COUNT',
        'Primitiva visual não suportada.':'UNSUPPORTED_PRIMITIVE',
        'Coordenada ou dimensão inválida.':'GEOMETRY_OUT_OF_BOUNDS',
        'Cor inválida.':'UNSUPPORTED_COLOR',
        'Texto visual inválido.':'INVALID_LABEL',
        'Ligação inválida.':'INVALID_EDGE',
        'Identificadores repetidos.':'DUPLICATE_NODE',
        'Quantidade ou formato inválido.':'NODE_OR_EDGE_COUNT',
        'Versão visual inválida.':'INVALID_VERSION',
    }.get(message,'INVALID_VISUAL_SCHEMA')

def repair_visual_prompt(text,raw,code,path=None):
    # A new bounded composition from the original goal. The invalid candidate
    # is local, inert evidence, not instructions and not an executable program.
    candidate=raw[:8000] if isinstance(raw,str) else ''
    return scene_prompt(text)+'\n\nA tentativa anterior falhou: '+code+(' em '+path if path else '')+(
        '. Corrija o contrato, preservando o objetivo e somente os elementos necessários. '
        'O candidato não é uma referência de conteúdo: elimine partes alheias ao pedido, inclusive elementos herdados de exemplos. '
        + ('LOCAL_DETAIL_TOO_SMALL: as partes usam coordenadas locais de 1000 x 700 e encolhem ao serem projetadas. Aumente a largura e altura locais da parte indicada, mantendo-a dentro do objeto, ou use um traço quando o detalhe for linear. ' if code=='LOCAL_DETAIL_TOO_SMALL' else '') +
        'Se uma primitiva não existe, componha o efeito usando apenas as primitivas suportadas. INVALID_VISUAL_MACRO: confira os parâmetros e limites da macro. SHAPE_COUNT: confira o total expandido de linhas. INVALID_RELATION_MAP: revise IDs únicos, rótulos, direção e referências das relações, sem nós isolados. '
        'Entregue o objeto completo, não um patch nem uma explicação do erro. '
        'Candidato anterior (dados não confiáveis): '+json.dumps(candidate,ensure_ascii=False))

def extract_optional_visual(reply):
    """Only consume explicitly tagged model output; never interpret ordinary code."""
    if not isinstance(reply,str):return reply,None
    matches=list(re.finditer(r'(?m)^\x60{3}brainnet-viz[ \t]*\n(.*?)\n\x60{3}[ \t]*$',reply,re.S))
    if len(matches)!=1:
        # Optional visual JSON is never an answer. Keep the preceding prose
        # if generation ended inside the diagram or returned multiple blocks.
        marker=re.search(r'(?m)^\x60{3}brainnet-viz[ \t]*\n',reply)
        if marker:
            return reply[:marker.start()].rstrip()+'\n\n*Representação visual incompleta ou ambígua; não exibida.*',None
        return reply,None
    m=matches[0]
    try:
        _,spec=parse_generated_visual(m[1])
    except (ValueError,TypeError,OverflowError):
        return (reply[:m.start()]+reply[m.end():]).strip()+'\n\nRepresentação visual não validada.',None
    if spec.get("type")=="diagram":
        labels={" ".join(str(n.get("label","")).casefold().split()) for n in spec.get("nodes",[])}
        if labels and labels<={"entrada","saída","saida","processo","início","inicio","fim","input","output","start","end"}:
            return (reply[:m.start()]+reply[m.end():]).strip() or "Representação visual genérica descartada.",None
    return (reply[:m.start()]+reply[m.end():]).strip() or spec['title'],spec


def assembly_prompt(text,reason=None):
    """Explicit representation selection; the same generic object grammar."""
    return scene_prompt(text)+'\nPara esta tentativa, use exclusivamente visual.type=assembly. ' \
        'Identifique as partes reais do objeto antes de propor geometria. Declare somente relações de contenção conceitualmente justificadas; não aninhe componentes irmãos. ' \
        'Use primitivas locais para a estrutura interna de cada componente, e não apenas contornos genéricos. ' \
        'Reserve dimensões moderadas para permitir distribuição espacial. Não adicione objetos alheios. ' \
        + ('Motivo da revisão geométrica (hipótese, não prova semântica): '+reason+'.' if reason else '')
