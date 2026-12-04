"""Evaluate both installed teachers against frozen synthetic annotations."""
import json
from pathlib import Path
import time
from inference_backend import HTTPInferenceBackend,InferenceRequest
from moac_semantic import teacher_acquisition_unit

def main():
    out=Path(__file__).resolve().parents[1]/'docs/validation/moac_controlled'
    cases=json.loads((out/'heldout.json').read_text(encoding='utf8'))
    results=[]
    target=out/'teachers_real.json'
    for model in ('qwen2.5:1.5b','qwen2.5:7b'):
        backend=HTTPInferenceBackend('http://127.0.0.1:11435',model,'ollama')
        for case in cases:
            usage={};start=time.perf_counter();prompts=[]
            def teacher(prompt):
                prompts.append(prompt)
                response=backend.generate(InferenceRequest(prompt=prompt,model=model,max_tokens=256,
                    context_tokens=4096,timeout=30,json_output=True))
                usage.update(input_tokens=response.input_tokens,output_tokens=response.output_tokens,
                    finish_reason=response.finish_reason)
                return response.text
            try:
                response=teacher_acquisition_unit(case['sentence'],teacher)
                exact=any(r['subject']==case['subject_surface'] and r['object']==case['object_surface']
                    and r['predicate']==case['predicate'] and r['negative']==case['negative']
                    and bool(r['conditions'])==bool(case['condition']) for r in response['proposals'])
            except Exception as exc:
                response={'error':type(exc).__name__,'detail':str(exc)};exact=False
            results.append(dict(id=case['id'],model=model,prompt=prompts,response=response,
                exact=exact,usage=usage,seconds=time.perf_counter()-start))
            target.write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    print('completed',len(results))

if __name__=='__main__':main()
