"""Controlled learned operator boundaries; no generated code is executed."""
import hashlib
import json
from pathlib import Path
import time
from moac_constructions import learn_operator_frames,interpret_composed,realize_composed
from moac_controlled_learning import examples

def training():
    # Annotation corpus, not parser branches; boundaries are induced generically.
    forms={'not':('Não ({a})','Not ({a})'),
        'possible':('É possível ({a})','Possibly ({a})'),
        'and':('({a}) e ({b})','({a}) and ({b})'),
        'or':('({a}) ou ({b})','({a}) or ({b})'),
        'if':('Se ({a}), então ({b})','If ({a}), then ({b})'),
        'cause':('({a}) causa ({b})','({a}) causes ({b})'),
        'before':('({a}) antes de ({b})','({a}) before ({b})')}
    rows=[]
    for op,templates in forms.items():
        for lang,template in zip(('pt','en'),templates):
            for a,b in [('Luma','Sora'),('Nara','Pera')]:
                parts=[a] if '{b}' not in template else [a,b]
                rows.append(dict(operator=op,language=lang,text=template.format(a=a,b=b),parts=parts))
    return rows

def main():
    root=Path(__file__).resolve().parents[1]
    out=root/'docs/validation/moac_operators';out.mkdir(parents=True,exist_ok=True)
    data=json.loads((root/'docs/validation/moac_controlled/train.json').read_text(encoding='utf8'))
    learned=examples(data);annotations=training();frames=learn_operator_frames(annotations)
    frozen=hashlib.sha256(Path(__file__).with_name('moac_constructions.py').read_bytes()).hexdigest()
    cases=[
        ('pt','Não (Zefa designa Talu)','not'),
        ('pt','É possível (Zefa designa Talu)','possible'),
        ('pt','Se (Zefa designa Talu), então (Mera designa Vela)','if'),
        ('pt','Não (É possível (Zefa designa Talu))','not'),
        ('pt','(Zefa designa Talu) e (Não (Mera designa Vela))','and'),
        ('pt','(Zefa designa Talu) ou (Mera designa Vela)','or'),
        ('pt','(Zefa designa Talu) causa (Mera designa Vela)','cause'),
        ('pt','(Zefa designa Talu) antes de (Mera designa Vela)','before'),
        ('pt','Se (Não (Zefa designa Talu)), então (É possível (Mera designa Vela))','if'),
        ('pt','Talu é designado por Zefa',None),
        ('pt','Se Zefa designa Talu e Mera designa Vela',None)]
    results=[]
    for lang,text,expected in cases:
        start=time.perf_counter();parsed=interpret_composed(text,lang,'controlled_word',learned,frames)
        node=parsed['candidates'][0] if parsed['status']=='INTERPRETED' else None
        written=realize_composed(node,lang,frames,lambda r:r['subject_surface']+' designa '+r['object_surface']) if node else None
        again=interpret_composed(written,lang,'controlled_word',learned,frames) if written else None
        results.append(dict(text=text,expected_operator=expected,parsed=parsed,
            correct=(node.get('operator')==expected) if node else expected is None,
            roundtrip_equal=bool(again and again==parsed),seconds=time.perf_counter()-start))
    report=dict(frozen_sha256=frozen,frames=len(frames),annotations=annotations,results=results,
        correct=sum(r['correct'] for r in results),tokens=0,
        limitations=['Controlled parentheses disambiguate scope.','Gold outer operator only; not full semantic accuracy.',
        'No code transfer, free text acquisition or operational persistence measured.'])
    (out/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print('frames',len(frames),'correct',report['correct'],'of',len(results),'roundtrips',sum(r['roundtrip_equal'] for r in results))

if __name__=='__main__':main()
