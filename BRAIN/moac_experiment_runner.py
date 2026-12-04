"""Opt-in real PyWebView experiments through React's compositor callback."""
import argparse
import json
import os
from pathlib import Path
import runpy
import threading
import time
import uuid


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', required=True)
    parser.add_argument('--port', type=int, default=5198)
    parser.add_argument('--timeout', type=float, default=120)
    parser.add_argument('--scenario', choices=['baseline','memory','acquisition','inverse','operators'], default='baseline')
    args = parser.parse_args()
    if args.scenario=='operators':
        import tempfile
        from moac_conceptual_memory import ConceptualIndex
        from moac_constructions import learn_operator_frames
        from moac_operator_probe import training
        memory=Path(tempfile.mkdtemp(prefix='moac_operator_hmem_'))/'hmem_test.db'
        frames=learn_operator_frames(training())
        body=json.dumps(frames,ensure_ascii=False)
        ConceptualIndex(memory).ingest('experiment',kind='fiction',reference='operator_annotations',
            label='Experimental learned boundaries',text=body,proposals=[dict(kind='relation',
                roles={'subject':'operator_frame','predicate':'represents','object':f['operator']},
                gloss=json.dumps(f,ensure_ascii=False),start=0,end=len(body)) for f in frames])
        os.environ['BRAINNET_EXPERIMENT_OPERATOR_MEMORY']=str(memory)
    import webview
    original_create = webview.create_window
    original_start = webview.start
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    records = []

    def create(*a, **kw):
        kw['url'] = f'http://127.0.0.1:{args.port}/?moac_experiment=1'
        return original_create(*a, **kw)

    def save():
        output.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf-8')

    def controller():
        window = webview.windows[0]
        deadline = time.monotonic()+45
        while time.monotonic()<deadline:
            try:
                if window.evaluate_js('Boolean(window.moacExperiment?.ready() && window.pywebview?.api)'):
                    break
            except Exception:
                pass
            time.sleep(1)
        else:
            records.append({'status':'GUI_NOT_READY'}); save(); return

        questions = [
            'Explique como o isolamento térmico reduz a transferência de calor.',
            'Explique a relação entre polinização e reprodução das plantas.',
            'Explique por que índices aceleram consultas em bancos de dados.',
            'Explique a diferença entre uma fonte histórica e sua interpretação.'
        ]
        messages = ['/veiculo teste limite 800', '/modelo usar qwen2.5:1.5b']
        for index, question in enumerate(questions):
            for mode in (['hibrido','llm'] if index%2==0 else ['llm','hibrido']):
                messages.extend(['/veiculo modo '+mode, question])
        if args.scenario=='memory':
            messages=['/veiculo modo auto','O que é célula?',
                'O que é membrana celular?','/veiculo modo memoria','Explique célula',
                '/veiculo modo complementar','Explique célula e membrana celular']
        if args.scenario=='acquisition':
            messages=[]
            for first,second in [('célula','membrana celular'),('átomo','elétron'),('algoritmo','estrutura de dados')]:
                messages.extend(['/veiculo modo auto','O que é '+first+'?',
                    'O que é '+second+'?','/veiculo modo memoria','Explique '+first,
                    'Explique '+first+' e '+second])
        if args.scenario=='inverse':
            messages=['/veiculo ler Zefira designa Taluma.',
                '/veiculo ler Meruna incorporates Selora.',
                '/veiculo ler Meruna does not cause Selora.',
                '/veiculo ler Quando ativo, Meruna permite Selora.']
        if args.scenario=='operators':
            messages=['/veiculo operadores Não (Zefa designa Talu)',
                '/veiculo operadores Se (Não (Zefa designa Talu)), então (É possível (Mera designa Vela))',
                '/veiculo operadores (Zefa designa Talu) antes de (Mera designa Vela)']
        for text in messages:
            job = uuid.uuid4().hex
            started = time.monotonic()
            script = ('window.__moacJob={id:'+json.dumps(job)+',state:"RUNNING"};'
                'window.moacExperiment.run('+json.dumps(text)+').then(value=>'
                '{window.__moacJob={id:'+json.dumps(job)+',state:"DONE",value}})'
                '.catch(error=>{window.__moacJob={id:'+json.dumps(job)+',state:"ERROR",error:String(error)}});true')
            try:
                window.evaluate_js(script)
                while time.monotonic()-started<args.timeout:
                    result = window.evaluate_js('window.__moacJob')
                    if result and result.get('id')==job and result.get('state')!='RUNNING':
                        records.append({'input':text,'elapsed_s':time.monotonic()-started,**result})
                        save(); break
                    time.sleep(1)
                else:
                    window.evaluate_js('window.pywebview.api.stop_execution()')
                    records.append({'input':text,'status':'TIMEOUT','elapsed_s':time.monotonic()-started})
                    save(); return  # never overlap an unconfirmed cancellation
            except Exception as exc:
                records.append({'input':text,'status':'CONTROLLER_ERROR','error':str(exc)})
                save(); return
        records.append({'status':'EXPERIMENT_COMPLETE'}); save()

    def start(*a, **kw):
        return original_start(controller, *a, **kw)

    webview.create_window = create
    webview.start = start
    os.environ.update(BRAINNET_MINIMAL='1', BRAINNET_MANAGE_INFERENCE='0',
        BRAINNET_ADAPTIVE_OBSERVE='0', BRAINNET_GLOBAL_PROPRIOCEPTION='0',
        BRAINNET_MOTOR_SEMANTIC='1', BRAINNET_MOAC_EXPERIMENT='1')
    runpy.run_path(str(Path(__file__).with_name('BRAINNET.py')), run_name='__main__')


if __name__ == '__main__':
    main()
