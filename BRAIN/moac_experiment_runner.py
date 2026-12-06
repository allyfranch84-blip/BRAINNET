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
    parser.add_argument('--foundation-repeats', type=int, choices=range(1, 51), default=1,
                        metavar='1..50')
    parser.add_argument('--check-map', action='store_true', help='Inspect the concept SVG in the isolated WebView')
    parser.add_argument('--scenario', choices=['baseline','memory','acquisition','inverse','operators','writing','foundations','categories','grounding'], default='baseline')
    parser.add_argument('--memory', help='Existing H-MEM experiment database; never an operational database')
    parser.add_argument('--teach-constructions', action='store_true')
    parser.add_argument('--authorize-test-toggle', action='store_true',
        help='Enable activation of the isolated fixture control with explicit authorization')
    parser.add_argument('--reconstruct-scene', action='store_true', help='Controlled grounding canvas only')
    args = parser.parse_args()
    if args.scenario in ('foundations','categories','grounding'):
        memory=Path(args.memory).resolve() if args.memory else None
        if not memory or not memory.is_file() or memory.name!='hmem_test.db':
            parser.error('Foundations requires an existing experimental hmem_test.db')
        from moac_conceptual_memory import ConceptualIndex
        from fundamental_concepts import teach
        if args.teach_constructions:
            if args.scenario=='categories':
                from fundamental_concepts import induce_category
                induce_category(ConceptualIndex(memory),[
                    {'id':'a','properties':{'shape':'round','color':'blue'}},
                    {'id':'b','properties':{'shape':'round','color':'green'}},
                    {'id':'c','properties':{'shape':'square','color':'yellow'}}])
            else:
                teach(ConceptualIndex(memory))
        os.environ['BRAINNET_EXPERIMENT_FOUNDATIONS']=str(memory)
    if args.scenario=='operators':
        from moac_conceptual_memory import ConceptualIndex
        if not args.memory or not Path(args.memory).is_file():
            parser.error('--memory must identify the existing test H-MEM')
        memory=Path(args.memory).resolve()
        if memory.name!='hmem_test.db':parser.error('Only hmem_test.db is allowed')
        if args.teach_constructions:
            from moac_constructions import persist_construction_examples
            from moac_controlled_learning import examples
            corpus=Path(__file__).resolve().parents[1]/'docs/validation/moac_controlled/train.json'
            persist_construction_examples(ConceptualIndex(memory),examples(json.loads(corpus.read_text(encoding='utf8'))))
        os.environ['BRAINNET_EXPERIMENT_OPERATOR_MEMORY']=str(memory)
    import webview
    original_create = webview.create_window
    original_start = webview.start
    output = Path(args.output).resolve()
    if output.exists():
        output=output.with_name(output.stem+'_'+uuid.uuid4().hex[:10]+output.suffix)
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
        if args.scenario=='foundations':
            messages=['O que é identidade?', 'Explique propriedade'] * args.foundation_repeats
        if args.scenario=='grounding':
            from fundamental_concepts import record_grounded_entity
            identity='dom-root-'+uuid.uuid4().hex
            sample = """(() => {
                const node = document.querySelector('#root');
                const rect = node?.getBoundingClientRect();
                return {node_token:node && node === window.__groundedRoot ? 'same-root' : null,
                    bounds:rect ? [rect.x,rect.y,rect.width,rect.height] : null,
                    observed_ms:performance.now()};
            })()"""
            window.evaluate_js("window.__groundedRoot = document.querySelector('#root'); true")
            first=window.evaluate_js(sample)
            time.sleep(.15)
            second=window.evaluate_js(sample)
            records.append({'grounding':record_grounded_entity(
                ConceptualIndex(memory),identity,[first,second])})
            # Render a controlled canvas in the real WebView. The learner receives
            # only PNG pixels and supervision labels, never drawing parameters.
            import base64
            from io import BytesIO
            from PIL import Image
            from fundamental_concepts import describe_rendered_object, revise_invariants, induce_category
            scenes=[('ellipse',12,12,'#c02020',8),('ellipse',20,20,'#2050c0',20),
                    ('rect',16,16,'#239050',35),('ellipse',13,22,'#6020a0',16),
                    ('ellipse',17,17,'#aa5010',24)]
            from moac_visual_codec import visual_intent
            intention='Produza um quadrado azul.'
            scenes.append(visual_intent(intention))
            measures=[]
            for shape,w,h,color,x in scenes:
                script="""(() => {
                    const [shape,w,h,color,x]=%s;
                    const canvas=document.createElement('canvas');
                    canvas.width=96;canvas.height=96;
                    const ctx=canvas.getContext('2d');
                    ctx.fillStyle='white';ctx.fillRect(0,0,96,96);
                    ctx.fillStyle=color;
                    if(shape==='ellipse'){
                        ctx.beginPath();ctx.ellipse(x+w,40,w,h,0,0,2*Math.PI);ctx.fill();
                    }else ctx.fillRect(x,20,w*2,h*2);
                    return canvas.toDataURL('image/png');
                })()""" % json.dumps([shape,w,h,color,x])
                png=window.evaluate_js(script).split(',',1)[1]
                with Image.open(BytesIO(base64.b64decode(png))) as img:
                    measures.append(describe_rendered_object(img))
            features=[{k:m[k] for k in ('fill_band','aspect')} for m in measures]
            before=revise_invariants(features[:2],[])
            after=revise_invariants(features[:2],features[2:4])
            from fundamental_concepts import classify
            active={r['property']:r['value'] for r in after if r['status']=='CANDIDATE' and 'property' in r}
            for row in after:
                if row['status']=='CANDIDATE':
                    active.update(row.get('invariants',{}))
            category=induce_category(ConceptualIndex(memory),[
                {'id':identity+str(i),'properties':{k:v for k,v in p.items() if k in active}}
                for i,p in enumerate(features[:4])]) if active else None
            records.append({'pixel_experiment':{'descriptors':measures,'before':before,'after':after,
                'category':category,'heldout':classify(features[4],active) if active else 'ABSTAIN'}})
            from moac_visual_codec import measure_codec
            if args.reconstruct_scene:
                # Detached canvas only. No screenshot or access to the user's DOM.
                from moac_visual_codec import remember_scene, recall_scene
                from hmem_engine import HMemEngine
                from hyperdimensional import FHRRHyperdimensionalEngine
                compound = window.evaluate_js("""(() => {
                    const c=document.createElement('canvas'); c.width=160; c.height=120;
                    const g=c.getContext('2d');
                    g.fillStyle='white'; g.fillRect(0,0,160,120);
                    g.fillStyle='teal'; g.fillRect(9,8,138,104);
                    g.fillStyle='white'; g.fillRect(15,14,126,92);
                    g.fillStyle='purple'; g.fillRect(48,32,35,54);
                    return c.toDataURL('image/png');
                })()""")
                hm = HMemEngine(FHRRHyperdimensionalEngine(dimension=256), str(memory))
                try:
                    with Image.open(BytesIO(base64.b64decode(compound.split(',', 1)[1]))) as image:
                        episode = remember_scene(hm, image, identity, 1)
                    _, report = recall_scene(hm, episode, identity)
                    records.append({'reconstruction': report, 'episode': episode})
                finally:
                    hm._conn.close()
            records.append({'codec_metrics':measure_codec(measures),
                'composition_probe':{'intent':intention,'source':'controlled experiment input',
                    'pixel_descriptor':measures[-1],
                    'shape_hypothesis':'quadrado' if measures[-1]['fill_band']=='dense'
                        and measures[-1]['aspect']=='balanced' else 'indeterminado'}})
            from fundamental_concepts import assess_continuity
            # Controlled alternatives reuse real WebView pixel measurements.
            # Duplicate descriptors model ambiguous candidates, not two tracked nodes.
            records.append({'association_probe':{
                'kind':'controlled alternatives over observed pixel geometry',
                'single':assess_continuity(measures[:2],[measures[4]],radius=22),
                'missing':assess_continuity(measures[:2],[],radius=22),
                'ambiguous':assess_continuity(measures[:2],[measures[4],measures[4]],radius=22)}})
            from fundamental_concepts import propose_toggle_transfer
            from ui_scene_graph import build_scene_graph
            registration='passive-'+uuid.uuid4().hex
            scan="""((purpose) => Array.from(
                document.querySelectorAll('button[aria-pressed]')).flatMap(button => {
                    const r=button.getBoundingClientRect();
                    const pressed=button.getAttribute('aria-pressed');
                    if(!r.width || !r.height || !['true','false'].includes(pressed)) return [];
                    return [{role:'button', bbox:[r.left,r.top,r.right,r.bottom],
                        state:{enabled:!button.disabled && button.getAttribute('aria-disabled')!=='true',
                            pressed:pressed==='true',
                            purpose_match:purpose !== null &&
                                button.getAttribute('aria-label') === purpose},
                        coordinate_space:'viewport_css'}];
                }))(%s)"""
            observed=window.evaluate_js(scan % 'null')
            scene=build_scene_graph(app={'process_name':'MasterShell'},
                frame={'registration_id':registration},
                dom=[dict(row,registration_id=registration) for row in observed])
            index=ConceptualIndex(memory)
            baseline=propose_toggle_transfer(index,scene)
            records.append({'passive_transfer':baseline,'structural_candidates':len(observed)})
            if baseline['status']=='AMBIGUOUS':
                import psutil
                from adaptive_resource_controller import (
                    AdaptiveResourceController, PerceptualSignals, ResourceSample,
                )
                sample=ResourceSample(cpu_pct=psutil.cpu_percent(interval=.1),
                    ram_available_mb=psutil.virtual_memory().available / 2**20,
                    active_tasks=1,timestamp=time.monotonic(),sources={'cpu':'psutil','ram':'psutil'})
                decision=AdaptiveResourceController().update(sample,
                    PerceptualSignals(explicit_request=True,uncertainty_high=True,roi_identified=True))
                followup={'status':'DEFERRED_RESOURCE_PRESSURE','effect_verified':False}
                elapsed_ms=None
                if decision['state'] not in ('HIGH_LOAD','CRITICAL'):
                    started=time.perf_counter()
                    rows=window.evaluate_js(scan % json.dumps('Modo de pesquisa'))
                    registration='purpose-'+uuid.uuid4().hex
                    refined=build_scene_graph(app={'process_name':'MasterShell'},
                        frame={'registration_id':registration},
                        dom=[dict(row,registration_id=registration) for row in rows])
                    followup=propose_toggle_transfer(index,refined,require_purpose=True)
                    elapsed_ms=(time.perf_counter()-started)*1000
                records.append({'purpose_followup':followup,'resource_decision':decision,
                    'intent':'Identificar o controle do modo de pesquisa sem ativá-lo',
                    'followup_ms':elapsed_ms})
            if args.authorize_test_toggle:
                from ui_scene_graph import build_scene_graph
                from fundamental_concepts import record_affordance_trial
                control_id='local-toggle-'+uuid.uuid4().hex
                dom=window.evaluate_js("""(() => {
                    const b=document.createElement('button');
                    b.id=%s; b.textContent='Controle de ensaio';
                    b.setAttribute('aria-pressed','false');
                    b.style.cssText='position:fixed;right:24px;top:90px;z-index:99999';
                    b.addEventListener('click',()=>b.setAttribute('aria-pressed',
                        String(b.getAttribute('aria-pressed')!=='true')));
                    document.body.append(b);
                    const r=b.getBoundingClientRect();
                    return {role:b.tagName.toLowerCase(), name:b.textContent,
                        bbox:[r.left,r.top,r.right,r.bottom],state:{enabled:!b.disabled},
                        coordinate_space:'viewport_css',registration_id:b.id,reference:b.id};
                })()""" % json.dumps(control_id))
                if dom['role']!='button' or not dom['state']['enabled']:
                    raise RuntimeError('Unexpected test control')
                scene=build_scene_graph(app={'process_name':'MasterShell experiment'},
                    frame={'registration_id':control_id},dom=[dom])
                target='document.getElementById('+json.dumps(control_id)+')'
                read=target+".getAttribute('aria-pressed')==='true'"
                before=window.evaluate_js(read)
                time.sleep(.15)
                unchanged=window.evaluate_js(read)
                window.evaluate_js(target+'.click(); true')
                after=window.evaluate_js(read)
                window.evaluate_js(target+'.remove(); true')
                records.append({'affordance_trial':record_affordance_trial(
                    ConceptualIndex(memory),control_id,scene,before,unchanged,after)})
            save()
            messages=['O que é entidade?']
            if category:
                messages.append('Explique '+category['name'])
        if args.scenario=='categories':
            # Resolve the persisted category through the map.
            graph=ConceptualIndex(memory).graph('fundamentos_v8')
            names={n['id']:n['label'] for n in graph['nodes']}
            messages=['Explique '+names[e['source']] for e in graph['edges'] if e['label']=='has_invariants'][:1]
        for index, question in enumerate(questions if args.scenario=='baseline' else []):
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
        if args.scenario=='writing':
            messages=['/veiculo teste limite 800','/modelo usar qwen2.5:1.5b',
                '/veiculo modo auto','O que é célula?','O que é membrana celular?',
                '/veiculo modo llm','Explique célula',
                '/veiculo modo memoria','Explique célula',
                '/veiculo modo complementar','Explique célula e membrana celular']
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
        if args.scenario in ('foundations','categories','grounding'):
            window.evaluate_js('window.pywebview.api.workspace_concept_graph().then(value => { window.__foundationGraph = value; })')
            graph=None
            for _ in range(20):
                graph=window.evaluate_js('window.__foundationGraph')
                if graph is not None:
                    break
                time.sleep(.25)
            records.append({'graph_api':graph})
            if args.check_map:
                try:
                    window.evaluate_js("window.moacExperiment.openConceptMap()")
                    for _ in range(30):
                        if window.evaluate_js("Boolean(document.querySelector('.bn-concept-map [data-map-node]'))"):
                            break
                        time.sleep(.2)
                    window.evaluate_js("Array.from(document.querySelectorAll('.bn-concept-map button')).find(b=>b.textContent==='3D')?.click()")
                    time.sleep(.4)
                    records.append({'map_dom':window.evaluate_js("""(() => {
                        const map=document.querySelector('.bn-concept-map');
                        const svg=map?.querySelector('svg[aria-label="Mapa de relações reais"]');
                        return {nodes:svg?.querySelectorAll('[data-map-node]').length ?? 0,
                            labels:svg?.querySelectorAll('[data-map-node] text').length ?? 0,
                            grid:svg?.querySelectorAll('line[pointer-events="none"]').length ?? 0,
                            mode3d:[...(map?.querySelectorAll('button[aria-pressed=true]')??[])].some(b=>b.textContent==='3D')};
                    })()""")})
                    window.evaluate_js("""(() => {
                        const svg=document.querySelector('.bn-concept-map svg[aria-label="Mapa de relações reais"]');
                        if(!svg)return;
                        const position=()=>[...svg.querySelectorAll('line[pointer-events="none"]')]
                            .map(l=>[l.getAttribute('x1'),l.getAttribute('y1')]).join(';');
                        const drag=(button,dx,dy)=>{
                            const r=svg.getBoundingClientRect(), x=r.left+r.width*.46, y=r.top+r.height*.38;
                            for(const [type,a,b] of [['pointerdown',0,0],['pointermove',dx,dy],['pointerup',dx,dy]])
                                svg.dispatchEvent(new PointerEvent(type,{pointerId:1,button,bubbles:true,clientX:x+a,clientY:y+b}));
                        };
                        const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
                        (async()=>{
                            const initial=position(); drag(0,0,65); await frame(); await frame();
                            const vertical=position(); drag(0,65,0); await frame(); await frame();
                            const horizontal=position(); drag(2,30,30); await frame(); await frame();
                            const panned=position(); svg.dispatchEvent(new WheelEvent('wheel',{deltaY:-100,cancelable:true}));
                            await frame(); await frame();
                            window.__mapProbe={vertical:initial!==vertical,horizontal:vertical!==horizontal,
                                pan:horizontal!==panned,zoom:panned!==position()};
                        })();
                    })()""")
                    for _ in range(25):
                        result=window.evaluate_js("window.__mapProbe ?? null")
                        if result is not None:
                            break
                        time.sleep(.2)
                    records.append({'map_synthetic_gestures':result})
                except Exception as exc:
                    records.append({'map_status':'ERROR','error':type(exc).__name__})
        records.append({'status':'EXPERIMENT_COMPLETE'}); save()
        if args.scenario in ('foundations','categories','grounding'):
            window.destroy()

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
