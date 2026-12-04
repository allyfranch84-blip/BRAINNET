"""Frozen, no-teacher evaluation of learned frame inversion on novel names."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from moac_controlled_learning import examples,FAMILIES
from moac_constructions import interpret_frames,realize_interpretation
from moac_conceptual_memory import ConceptualIndex

def main():
    root=Path(__file__).resolve().parents[1]
    out=root/'docs/validation/moac_bidirectional'
    out.mkdir(parents=True,exist_ok=True)
    train=json.loads((root/'docs/validation/moac_controlled/train.json').read_text(encoding='utf8'))
    learned=examples(train)
    frozen=hashlib.sha256(Path(__file__).with_name('moac_constructions.py').read_bytes()).hexdigest()
    # New strings never used to fit frames. Gold labels are evaluated only.
    tests=[]
    for f,(family,predicate,en,pt,kind) in enumerate(FAMILIES):
        for i in range(3):
            lang='pt' if f%2==0 else 'en'
            subject='Zefira'+chr(97+f)+chr(97+i)
            obj='Taluma'+chr(97+f)+chr(97+i)
            text=subject+' '+(pt if lang=='pt' else en)+' '+obj+'.'
            if family=='condition':text='Quando ativo, '+text
            tests.append(dict(text=text,scope='controlled_'+kind,language=lang,
                subject=subject,object=obj,predicate=predicate,family=family,
                unsupported=family in ('condition','negation')))
    (out/'frozen_test.json').write_text(json.dumps(tests,ensure_ascii=False,indent=2),encoding='utf8')
    results=[]
    for case in tests:
        start=time.perf_counter()
        parsed=interpret_frames(case['text'],case['language'],case['scope'],learned)
        candidate=parsed['candidates'][0] if parsed['status']=='INTERPRETED' else None
        correct=bool(candidate and candidate['subject_surface']==case['subject'] and
            candidate['object_surface']==case['object'] and candidate['predicate']==case['predicate'])
        written=realize_interpretation(candidate,learned) if candidate else None
        reparsed=interpret_frames(written,case['language'],case['scope'],learned) if written else None
        results.append(dict(input=case,parsed=parsed,correct=correct,roundtrip=reparsed,
            abstained=parsed['status']=='ABSTAIN',seconds=time.perf_counter()-start))
    with tempfile.TemporaryDirectory(prefix='moac_bidirectional_') as temp:
        db=Path(temp)/'hmem_test.db';index=ConceptualIndex(db)
        for row in train:
            roles={k:str(row[k]) for k in ('subject','predicate','object','subject_surface','object_surface','language','number','referent_kind','family','negative')}
            index.ingest('controlled',kind='fiction',reference=row['id'],label=row['family'],text=row['sentence'],
                proposals=[dict(kind='relation',roles=roles,gloss='',start=0,end=len(row['sentence']))])
        code='''import sys
from moac_conceptual_memory import ConceptualIndex
from moac_constructions import AlignedExample,interpret_frames
from abstract_understanding import Relation
index=ConceptualIndex(sys.argv[1]);examples=[]
for unit in index.query('controlled','lexical_identity',role='family'):
 r=unit['roles'];examples.append(AlignedExample(Relation(r['subject'],r['predicate'],r['object'],'controlled_'+r['referent_kind']),r['language'],r['number'],r['subject_surface'],r['object_surface'],index.evidence('controlled',unit['unit_id']),unit['unit_id']))
print(interpret_frames('Zefira designa Taluma.','pt','controlled_word',examples)['status'])
'''
        child=subprocess.run([sys.executable,'-c',code,str(db)],cwd=Path(__file__).parent,capture_output=True,text=True,timeout=10)
        persistence=dict(exit_code=child.returncode,result=child.stdout.strip(),error=child.stderr)
    report=dict(frozen_sha256=frozen,results=results,persistence=persistence,
        correct=sum(x['correct'] for x in results),abstained=sum(x['abstained'] for x in results),
        total=len(results),tokens=0,limitations=['Surface roles and predicate only; concept identities unresolved.',
        'Known construction families, novel referents. No factual truth claim.',
        'Conditions/negations abstain; no alternate word order competence measured.'])
    (out/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print({k:v for k,v in report.items() if k!='results'})

if __name__=='__main__':main()
