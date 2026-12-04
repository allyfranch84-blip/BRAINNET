"""Frozen synthetic corpus and held-out compositional evaluation.

Annotations describe an invented world, never verified external facts.
No operational database is opened. Existing H-MEM index is tested in temp.
"""
import json
from pathlib import Path
import tempfile
import subprocess
import sys
from abstract_understanding import Relation
from moac_constructions import AlignedExample,learn_frames,realize_relation
from moac_conceptual_memory import ConceptualIndex

FAMILIES=[
 ('lexical_identity','is_a','denotes','designa','word'),
 ('concept_identity','is_a','represents','representa','concept'),
 ('property','has_part','exhibits','apresenta','entity'),
 ('composition','has_part','incorporates','incorpora','entity'),
 ('classification','is_a','constitutes','constitui','concept'),
 ('inverse','part_of','belongs to','pertence a','entity'),
 ('function','has_function','serves to','serve para','entity'),
 ('process','causes','initiates','inicia','event'),
 ('condition','enables','enables','permite','event'),
 ('negation','causes','does not cause','não causa','event')]

def corpus():
    records=[]
    for f,(name,predicate,en,pt,kind) in enumerate(FAMILIES):
        for i in range(10):
            train=i<7
            # Train cyclic pairs; held-out recombinations use known words but
            # an unseen ordered pair. No evaluation answer enters training.
            subject=f'entity{f}x{i if train else i-7}'
            obj=f'object{f}x{i if train else (i-7+1)%7}'
            lang='pt' if f%2==0 else 'en'
            bridge=pt if lang=='pt' else en
            s='Nexo'+chr(97+f)+chr(97+(i if train else i-7))
            o='Vora'+chr(97+f)+chr(97+(i if train else (i-7+1)%7))
            sentence=f'{s} {bridge} {o}.'
            condition='Quando ativo' if name=='condition' else ''
            if condition:sentence=condition+', '+sentence
            records.append(dict(id=f'{name}-{i}',split='train' if train else 'heldout',
                family=name,language=lang,subject=subject,object=obj,predicate=predicate,
                subject_surface=s,object_surface=o,sentence=sentence,negative=name=='negation',
                condition=condition,referent_kind=kind,context='invented_world',
                verification='EXPERIMENTAL_ANNOTATION',number='singular'))
    return records

def examples(records):
    return [AlignedExample(Relation(r['subject'],r['predicate'],r['object'],'controlled_'+r['referent_kind'],
        negative=r['negative']),r['language'],r['number'],r['subject_surface'],
        r['object_surface'],r['sentence'],r['id']) for r in records]

def main():
    root=Path(__file__).resolve().parents[1]
    out=root/'docs/validation/moac_controlled'
    out.mkdir(parents=True,exist_ok=True)
    records=corpus()
    train=[r for r in records if r['split']=='train']
    heldout=[r for r in records if r['split']=='heldout']
    (out/'train.json').write_text(json.dumps(train,ensure_ascii=False,indent=2),encoding='utf8')
    (out/'heldout.json').write_text(json.dumps(heldout,ensure_ascii=False,indent=2),encoding='utf8')
    learned=examples(train)
    results=[]
    for r in heldout:
        relation=Relation(r['subject'],r['predicate'],r['object'],'controlled_'+r['referent_kind'],negative=r['negative'])
        prediction=realize_relation(relation,r['language'],r['number'],learned)
        results.append(dict(id=r['id'],predicted=prediction,expected=r['sentence'],
            exact=bool(prediction and prediction['text']==r['sentence']),
            abstained=prediction is None,condition_preserved=not r['condition'] or prediction is None))
    with tempfile.TemporaryDirectory(prefix='moac_controlled_') as temp:
        db=Path(temp)/'hmem_test.db'
        index=ConceptualIndex(db)
        for r in train:
            index.ingest('controlled',kind='fiction',reference=r['id'],label=r['family'],text=r['sentence'],
                proposals=[dict(kind='relation',roles={k:r[k] for k in ('subject','predicate','object','context','referent_kind')},
                    gloss='Experimental annotation',start=0,end=len(r['sentence']))])
        code='from moac_conceptual_memory import ConceptualIndex;import sys;print(len(ConceptualIndex(sys.argv[1]).query("controlled","entity0x0")))'
        p=subprocess.run([sys.executable,'-c',code,str(db)],cwd=Path(__file__).resolve().parent,
            capture_output=True,text=True,timeout=10)
        persistence={'exit_code':p.returncode,'found':p.stdout.strip(),'error':p.stderr}
    report=dict(train=len(train),heldout=len(heldout),frames=len(learn_frames(learned)),
        exact=sum(r['exact'] for r in results),abstained=sum(r['abstained'] for r in results),
        results=results,persistence=persistence,
        limitations=['Family templates shared across splits: tests entity recombination only.',
        'No held-out construction family generalization measured.',
        'No independent human review; synthetic annotations.',
        'Generation starts from supplied relation, not unannotated text interpretation.',
        'No PT/EN cross-language transfer measured.'])
    (out/'results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print({k:v for k,v in report.items() if k!='results'})

if __name__=='__main__':main()
