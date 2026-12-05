"""Experimental descriptor codec. Exact data remains in the scene receipt."""
import time

from hyperdimensional import FHRRHyperdimensionalEngine
from ghrr_core import GHRRHyperdimensionalEngine


def visual_intent(text):
    """Controlled vocabulary for experimental composition in the WebView."""
    import re
    colors={'azul':'#2050c0','verde':'#239050','vermelho':'#c02020'}
    shapes={'círculo':'ellipse','quadrado':'rect'}
    match=re.fullmatch(r'produza um (círculo|quadrado) (azul|verde|vermelho)[.]?',
                       text.strip().casefold())
    if not match:
        return None
    shape,color=match.groups()
    return shapes[shape],18,18,colors[color],32


def measure_codec(descriptors):
    """Compare descriptor retrieval at several sizes, using explicit labels."""
    vocabulary = {'aspect': ('balanced','elongated'),
                  'fill_band': ('dense','oval','sparse')}
    result=[]
    for dimension in (256, 1024, 10000):
        engine=FHRRHyperdimensionalEngine(dimension=dimension)
        roles={key:engine.text_to_hypervector('role:'+key) for key in vocabulary}
        values={value:engine.text_to_hypervector('value:'+value)
                for choices in vocabulary.values() for value in choices}
        fpe_base=engine.text_to_hypervector('viewport-x')
        errors=0
        started=time.perf_counter()
        encoded=[]
        for row in descriptors:
            terms=[engine.bind(roles[key],values[row[key]]) for key in vocabulary]
            x,y,right,bottom=row['bounds']
            phase=engine.fractional_bind(fpe_base,(x+right)/192)
            encoded.append(engine.bundle([*terms,phase]))
        encoding_s=time.perf_counter()-started
        started=time.perf_counter()
        for row,vector in zip(descriptors,encoded):
            for key,choices in vocabulary.items():
                approx=engine.unbind(vector,roles[key])
                recovered=max(choices,key=lambda value:engine.similarity(approx,values[value]))
                errors+=recovered!=row[key]
        retrieval_s=time.perf_counter()-started
        # Compare equal payload bytes, rather than identical nominal dimensions.
        ordered=GHRRHyperdimensionalEngine(dim=dimension//2)
        a=ordered.generate_vector('translate')
        b=ordered.generate_vector('scale')
        ab=ordered.bind(a,b)
        ba=ordered.bind(b,a)
        result.append(dict(dimension=dimension,fhrr_bytes=encoded[0].nbytes,
            ghrr_bytes=ab.nbytes,encoding_s=encoding_s,retrieval_s=retrieval_s,
            decoded_fields=len(descriptors)*len(vocabulary),errors=errors,
            reversed_order_similarity=ordered.similarity(ab,ba)))
    return result
