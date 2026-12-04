"""Bounded real 7B acquisition probe on previously retrieved public sources."""
import json
from pathlib import Path
import time
from inference_backend import HTTPInferenceBackend,InferenceRequest
from moac_semantic import teacher_acquisition_unit,source_candidates

def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--output',default='moac_teacher_7b_real_v2.json')
    parser.add_argument('--units',type=int,default=2)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    records=json.loads((root/'docs/reports/moac_acquisition_real.json').read_text(encoding='utf8'))
    backend=HTTPInferenceBackend('http://127.0.0.1:11435','qwen2.5:7b','ollama')
    results=[]
    target=root/'docs/reports'/Path(args.output).name
    for record in records:
        for source in record.get('value',{}).get('response',{}).get('sources',[])[:1]:
            body=source.get('extract','')
            # Preserve sentence boundaries; skip oversized sentences explicitly.
            units=body.split('. ')
            for unit in units[:2]:
                if not 1<=len(unit)<=1200:continue
                usage={}
                def teacher(prompt):
                    fields={k:{'type':'string'} for k in ('subject','object','evidence','context')}
                    fields.update(predicate={'type':'string','enum':['is_a','has_part','part_of','causes','enables','has_function']},
                        negative={'type':'boolean'},number={'type':'string','enum':['singular','plural']},
                        conditions={'type':'array','items':{'type':'string'}})
                    schema={'type':'object','properties':{'relations':{'type':'array','maxItems':4,'items':{
                        'type':'object','properties':fields,'required':list(fields),'additionalProperties':False}}},
                        'required':['relations'],'additionalProperties':False}
                    r=backend.generate(InferenceRequest(prompt=prompt,model='qwen2.5:7b',max_tokens=600,
                        context_tokens=4096,timeout=60,json_output=True,json_schema=schema))
                    usage.update(input_tokens=r.input_tokens,output_tokens=r.output_tokens,finish_reason=r.finish_reason)
                    return r.text
                start=time.perf_counter()
                try:
                    result=teacher_acquisition_unit(unit,teacher)
                except Exception as exc:
                    result={'error':type(exc).__name__,'detail':str(exc)}
                results.append({'title':source['title'],'url':source['url'],'source_unit':unit,
                    'deterministic':source_candidates([{**source,'extract':unit+'.'}],'teacher_probe')[1],
                    'teacher':result,'usage':usage,'seconds':time.perf_counter()-start})
                target.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
                if len(results)>=args.units:return

if __name__=='__main__':main()
