"""Output capabilities separated from desktop motor actions.

Recognition is a narrow read-only routing hint, not a universal interpreter.
No model-generated programs, provider URLs, fabricated data, or authority.
"""
from dataclasses import dataclass
import re
from visual_data_sources import normalized

@dataclass(frozen=True)
class ArtifactIntent:
    kind:str
    capability:str
    evidence_required:str

CAPABILITIES={
    'observed_visual':ArtifactIntent('observed_visual','OBSERVED_STRUCTURE_RENDERER','fresh situated observation'),
    'conceptual_visual':ArtifactIntent('conceptual_visual','DECLARATIVE_RENDERER','validated scene or diagram'),
    'factual_chart':ArtifactIntent('factual_chart','DATA_SOURCE_RESOLUTION','validated series, units, period and provenance'),
    'image':ArtifactIntent('image','IMAGE_PROVIDER_REQUIRED','actual rendered image'),
}

def normalize_creation_verb(text):
    # Only a unique adjacent transposition of a creation verb is repaired.
    # Do not rewrite the subject, content, source, or destination.
    q=normalized(text)
    match=re.match(r'^(?:por favor[, ]+)?([a-z]+)\s+',q)
    if not match:return q
    w=match[1]
    verbs={'crie','criar','gere','gerar','faca','fazer','desenhe','monte'}
    if w in verbs:return q
    candidates={v for v in verbs if len(v)==len(w) and any(w[:i]+w[i+1]+w[i]+w[i+2:]==v for i in range(len(w)-1))}
    if len(candidates)!=1:return q
    a,b=match.span(1)
    return q[:a]+next(iter(candidates))+q[b:]

def observed_visual_source(text):
    """Resolve a deictic source, not an external drawing destination."""
    if not isinstance(text,str) or len(text)>240:return None
    q=normalize_creation_verb(text).strip().rstrip('.!')
    m=re.fullmatch(r'(?:por favor[, ]+)?(?:desenhe|desenhar|ilustre|represente)\s+(?:o que (?:esta|tem|ha|voce ve|voce esta vendo)|aquilo que (?:esta|voce ve|voce esta vendo))\s+(na tela|no navegador(?: interno)?|na pagina|nesta pagina|nesta aba|aqui)',q)
    if m:return 'screen' if m[1] in ('na tela','aqui') else 'browser'
    # Compose an existing visual output capability with a deictic source
    # phrase. A destination such as "desenhe um círculo no navegador"
    # is NOT an observation reference.
    ref=re.search(r'\b(?:de|do|da|sobre)\s+(?:o\s+)?(?:que\s+(?:esta|tem|ha|voce ve|voce esta vendo)|(?:conteudo|estrutura)\s+(?:atual\s+)?(?:do|da|desta|dessa|nesta|neste))\s*(no navegador(?: interno)?|na pagina|nesta pagina|nesta aba|na tela|aqui|navegador(?: interno)?|pagina|aba|tela)


def artifact_intent(text):
    if not isinstance(text,str) or not text.strip() or len(text)>12000:return None
    from visual_scene import is_explanatory_visual
    from visual_data_sources import is_chart_request
    if observed_visual_source(text):return CAPABILITIES['observed_visual']
    q=normalize_creation_verb(text)
    # Explicit external authoring still belongs to a situated app plan.
    if re.search(r'\b(?:no|na|usando o|usando a|pelo|pela)\s+(?:paint|krita|gimp|inkscape|blender|photoshop|powerpoint|canva|mouse|desktop|tela)\b',q):
        return None
    if is_chart_request(q):return CAPABILITIES['factual_chart']
    if is_explanatory_visual(q):return CAPABILITIES['conceptual_visual']
    if re.match(r'^(?:por favor[, ]+)?(?:crie|criar|gere|gerar|faca|fazer|desenhe|monte)\s+(?:(?:um|uma|o|a)\s+)?(?:imagem|foto|fotografia)\b',q):
        return CAPABILITIES['image']
    return None


def paint_shape_goal(text):
    if not isinstance(text,str) or len(text)>160:
        return None
    request=normalize_creation_verb(text).rstrip(" .!?")
    body, suffix, app=request.rpartition(" no ")
    if not suffix or app!="paint":
        return None
    visual=simple_shape(body)
    if visual is None:
        return None
    kind, _, _, width, height, color=visual['shapes'][0]
    return {'app':'Paint','shape':kind,'color':color,'aspect_ratio':width/height}


def simple_shape(text):
    """Exact bounded geometry on the internal renderer; no motor action."""
    if not isinstance(text,str) or len(text)>160:return None
    q=normalize_creation_verb(text).rstrip(" .!?")
    m=re.fullmatch(r"(?:por favor[, ]+)?(?:crie|criar|gere|gerar|faca|fazer|desenhe|desenhar|monte)\s+(?:(?:um|uma|o|a)\s+)?(circulo|quadrado)\s+(vermelho|vermelha|azul|verde|roxo|roxa|laranja|cinza)",q)
    if not m:return None
    shape,color=m.groups()
    palette={"vermelho":"red","vermelha":"red","azul":"blue","verde":"green","roxo":"purple","roxa":"purple","laranja":"orange","cinza":"gray"}
    from visual_scene import validate_scene
    return validate_scene({"version":1,"type":"scene","title":("Círculo" if shape=="circulo" else "Quadrado")+" "+color,
                           "shapes":[["ellipse" if shape=="circulo" else "rect",350,200,300,300,palette[color]]]})
,q)
    if not ref:return None
    from visual_scene import is_explanatory_visual
    # Test the requested output separately from its source; "na tela"
    # otherwise looks like a desktop authoring destination.
    if not is_explanatory_visual(q[:ref.start()].rstrip()+' de um objeto'):return None
    return 'screen' if ref[1] in ('na tela','aqui','tela') else 'browser'


def artifact_intent(text):
    if not isinstance(text,str) or not text.strip() or len(text)>12000:return None
    from visual_scene import is_explanatory_visual
    from visual_data_sources import is_chart_request
    if observed_visual_source(text):return CAPABILITIES['observed_visual']
    q=normalize_creation_verb(text)
    # Explicit external authoring still belongs to a situated app plan.
    if re.search(r'\b(?:no|na|usando o|usando a|pelo|pela)\s+(?:paint|krita|gimp|inkscape|blender|photoshop|powerpoint|canva|mouse|desktop|tela)\b',q):
        return None
    if is_chart_request(q):return CAPABILITIES['factual_chart']
    if is_explanatory_visual(q):return CAPABILITIES['conceptual_visual']
    if re.match(r'^(?:por favor[, ]+)?(?:crie|criar|gere|gerar|faca|fazer|desenhe|monte)\s+(?:(?:um|uma|o|a)\s+)?(?:imagem|foto|fotografia)\b',q):
        return CAPABILITIES['image']
    return None


def paint_shape_goal(text):
    if not isinstance(text,str) or len(text)>160:
        return None
    request=normalize_creation_verb(text).rstrip(" .!?")
    body, suffix, app=request.rpartition(" no ")
    if not suffix or app!="paint":
        return None
    visual=simple_shape(body)
    if visual is None:
        return None
    kind, _, _, width, height, color=visual['shapes'][0]
    return {'app':'Paint','shape':kind,'color':color,'aspect_ratio':width/height}


def simple_shape(text):
    """Exact bounded geometry on the internal renderer; no motor action."""
    if not isinstance(text,str) or len(text)>160:return None
    q=normalize_creation_verb(text).rstrip(" .!?")
    m=re.fullmatch(r"(?:por favor[, ]+)?(?:crie|criar|gere|gerar|faca|fazer|desenhe|desenhar|monte)\s+(?:(?:um|uma|o|a)\s+)?(circulo|quadrado)\s+(vermelho|vermelha|azul|verde|roxo|roxa|laranja|cinza)",q)
    if not m:return None
    shape,color=m.groups()
    palette={"vermelho":"red","vermelha":"red","azul":"blue","verde":"green","roxo":"purple","roxa":"purple","laranja":"orange","cinza":"gray"}
    from visual_scene import validate_scene
    return validate_scene({"version":1,"type":"scene","title":("Círculo" if shape=="circulo" else "Quadrado")+" "+color,
                           "shapes":[["ellipse" if shape=="circulo" else "rect",350,200,300,300,palette[color]]]})
