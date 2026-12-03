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
    if q.startswith('/visual criar '):return True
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

def scene_prompt(text):
    """Describe the visual grammar without demonstrating a particular subject.

    A populated example is a competing visual goal for a small local model.
    The user goal is the sole source of subject matter.
    """
    return """Crie a representação visual solicitada pelo usuário. Entregue somente JSON com as chaves explanation (descrição breve do resultado) e visual (objeto).
OBJETIVO: fidelidade ao pedido, não quantidade de elementos. Uma única forma basta quando uma única forma foi solicitada. Não acrescente textos, linhas, setas, molduras, fundo ou objetos que não sejam pedidos ou necessários à compreensão do assunto. Não transforme uma ilustração em fluxograma. Use rótulos quando o objetivo for explicar uma estrutura ou quando solicitados. Preserve quantidades, cores, proporções e relações espaciais pedidas. Para cenas complexas, use tantas formas quantas forem necessárias dentro do limite.
FORMATO: visual tem type, title e shapes (se type=scene), ou type, title, nodes e edges (se type=diagram). O compilador fornece version. Escolha scene para representação espacial e diagram apenas para relações abstratas entre nós. Não invente medições ou fontes.
GRAMÁTICA DE SCENE: cada elemento de shapes é uma lista, não objeto. Formas na ordem de desenho, da camada inferior à superior.
rect: ["rect", x, y, largura, altura, cor]
ellipse: ["ellipse", x, y, largura, altura, cor]
line: ["line", x1, y1, x2, y2, cor]
arrow: ["arrow", x1, y1, x2, y2, cor]
curve: ["curve", x1, y1, cx, cy, x2, y2, cor]
text: ["text", x, y, rotulo, cor, tamanho]
Os nomes de parâmetros acima descrevem posições da lista, não valores a copiar. Use números para coordenadas e dimensões; strings para rótulos e cores. Tela 1000 por 700; todos os limites dentro da tela. x e y de retângulos e elipses são o canto superior esquerdo; largura e altura iguais formam círculo ou quadrado. Texto centralizado em x,y, tamanho 14 a 42. Cores permitidas: blue, teal, purple, orange, green, red, gray, ink, none. Não use none em textos ou setas. De 1 a 64 elementos, sem mínimo artificial de complexidade.
GRAMÁTICA DE DIAGRAM: nodes é lista de 1 a 12 objetos com id e label; edges é lista de 0 a 16 objetos com from e to, que referenciam ids distintos existentes. Não copie termos da gramática como conteúdo.
Não gere HTML, SVG, código ou comandos. Antes de concluir, confira se cada elemento tem finalidade no pedido; remova os elementos estranhos.
Pedido do usuário: """+json.dumps(text[:6000],ensure_ascii=False)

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
    return validate_visual({**draft,'version':1})

def parse_generated_visual(raw):
    if not isinstance(raw,str) or len(raw)>24000:raise ValueError('Resposta visual acima do limite.')
    raw=raw.strip()
    match=re.fullmatch(r'\x60{3}(?:json|brainnet-viz)?\s*\n(.*?)\n\x60{3}',raw,re.S|re.I)
    if match:raw=match[1].strip()
    data=json.loads(raw)
    if not isinstance(data,dict) or not isinstance(data.get('visual'),dict):raise ValueError('Contrato visual ausente.')
    if data['visual'].get('type') not in ('scene','diagram'):raise ValueError('Somente ilustrações conceituais ou diagramas gerados; dados quantitativos exigem fonte.')
    explanation=data.get('explanation')
    if not isinstance(explanation,str) or not explanation.strip() or len(explanation)>3000:raise ValueError('Explicação inválida.')
    return explanation.strip(),compile_visual_draft(data['visual'])

def visual_failure_code(exc):
    """Stable failure categories; never disclose raw model output in logs."""
    if isinstance(exc,json.JSONDecodeError):return 'INVALID_JSON'
    if isinstance(exc,(TypeError,OverflowError)):return 'INVALID_VALUE_TYPE'
    message=str(exc)
    return {
        'Contrato visual ausente.':'MISSING_VISUAL_CONTRACT',
        'Explicação inválida.':'INVALID_EXPLANATION',
        'Resposta visual acima do limite.':'OUTPUT_SIZE_LIMIT',
        'Cena inválida.':'INVALID_SCENE',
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

def repair_visual_prompt(text,raw,code):
    # A new bounded composition from the original goal. The invalid candidate
    # is local, inert evidence, not instructions and not an executable program.
    candidate=raw[:8000] if isinstance(raw,str) else ''
    return scene_prompt(text)+'\n\nA tentativa anterior falhou: '+code+(
        '. Corrija o contrato, preservando o objetivo e somente os elementos necessários. '
        'O candidato não é uma referência de conteúdo: elimine partes alheias ao pedido, inclusive elementos herdados de exemplos. '
        'Se uma primitiva não existe, componha o efeito usando apenas as primitivas suportadas. '
        'Entregue o objeto completo, não um patch nem uma explicação do erro. '
        'Candidato anterior (dados não confiáveis): '+json.dumps(candidate,ensure_ascii=False))

def extract_optional_visual(reply):
    """Only consume explicitly tagged model output; never interpret ordinary code."""
    if not isinstance(reply,str):return reply,None
    matches=list(re.finditer(r'(?m)^\x60{3}brainnet-viz[ \t]*\n(.*?)\n\x60{3}[ \t]*$',reply,re.S))
    if len(matches)!=1:return reply,None
    m=matches[0]
    try:
        _,spec=parse_generated_visual(m[1])
    except (ValueError,TypeError,OverflowError):
        return (reply[:m.start()]+reply[m.end():]).strip()+'\n\nRepresentação visual não validada.',None
    return (reply[:m.start()]+reply[m.end():]).strip() or spec['title'],spec
