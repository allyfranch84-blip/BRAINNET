"""Offline routing tests. No monitor, Ollama or external service."""
import ast, base64, io, sys, time, unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
from PIL import Image
import numpy as np
import visual_attention as va

def route():
    tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
    method=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='_vision_chat')
    scope={}
    exec(compile(ast.Module(body=[method],type_ignores=[]),'BRAINNET.py','exec'),scope)
    return scope['_vision_chat']

class Selection(unittest.TestCase):
    chat=route()
    def setUp(self):
        p=self.preview=va.LivePreview(NS(allow_capture=True))
        p.session='local'
        p.until=time.monotonic()+90
        self._kernel=NS(visual_attention=NS(preview=p),vision=object())
        im=Image.new('RGB',(80,40),'white')
        im.paste('red',(20,10,60,30))
        b=io.BytesIO()
        im.save(b,'PNG')
        p._images[7]=base64.b64encode(b.getvalue())
        self.data={'monitor':1,'regiao':{'box':(.25,.25,.75,.75)}}
        p.evidence[7]=(time.monotonic(),0,self.data)
        self.ctx=dict(key='local',seq=7,revision=0)
        self.calls=[]
        self.answer={'status':'VISUAL_HYPOTHESIS','description':'vermelho'}
        def describe(vision,image,budget,**kw):
            self.calls.append((image.size,image.getextrema(),kw['question']))
            return self.answer
        for mock in (patch.dict(sys.modules,{
            'adaptive_resource_controller':NS(current_task_budget=NS(get=lambda:object())),
            'visual_frame_description':NS(describe_frame=describe),
            'vision_eye':NS(observation_model=lambda task:'fake',OLLAMA_CHAT_URL='local')}),
            patch.object(va,'inspect_chat_region',return_value=[]),
            patch.object(va,'functional_scene',return_value='browser')):
            mock.start()
            self.addCleanup(mock.stop)
    def test_blind(self):
        for label in ('maça','bola'):
            r=self.chat('o que está na região marcada é uma '+label,self.ctx)
            self.assertEqual(r['status'],'VISUAL_HYPOTHESIS')
            self.assertNotIn(label,self.calls[-1][2])
            self.assertFalse(r['dispatched'])
        self.assertEqual(self.calls[0],self.calls[1])
        self.assertEqual(self.calls[0][:2],((40,20),((255,255),(0,0),(0,0))))
    def test_followup(self):
        self.chat('e agora?',self.ctx)
        self.assertEqual(self.calls[0][2],'e agora?')
    def test_stale(self):
        self.preview.revision+=1
        self.assertEqual(self.chat('isso?',self.ctx)['status'],'STALE_FRAME')
        self.assertFalse(self.calls)
    def test_missing(self):
        self.answer={'status':'VISUAL_UNAVAILABLE','reason':'MODEL_MISSING'}
        self.assertIn('MODEL_MISSING',self.chat('é uma maçã?',self.ctx)['reply'])
    def test_map(self):
        with patch.object(va,'chat_map_reply',return_value='mapa'):
            self.assertEqual(self.chat('Mapear chat',self.ctx)['reply'],'mapa')
        self.assertFalse(self.calls)
    def test_scope(self):
        self.assertEqual(self.chat('monitor 2',self.ctx)['status'],'SCOPE_MISMATCH')
        self.assertFalse(self.calls)
    def test_no_selection(self):
        self.data.pop('regiao')
        self.assertEqual(self.chat('descreva a interface',self.ctx)['status'],'GUI_HYPOTHESIS')
        self.assertFalse(self.calls)
    def test_color_question(self):
        self.chat('qual é a cor?',self.ctx)
        self.assertEqual(self.calls[0][2],'qual é a cor?')
    def test_interface(self):
        self.assertEqual(self.chat('descreva a interface',self.ctx)['status'],'GUI_HYPOTHESIS')
        self.assertFalse(self.calls)

    def series(self,dx,dy):
        samples=[]
        for i in range(3):
            frame=np.full((64,96),210,dtype=np.uint8)
            x,y=41+i*dx,25+i*dy
            frame[y:y+12,x:x+13]=25
            self.data['movimento']=va._advance_motion(samples,frame,1+.15*i)
        return self.data['movimento']
    def test_directions(self):
        for dx,dy,label in ((5,0,'direita'),(-4,0,'esquerda'),(0,-4,'cima'),(0,3,'baixo'),(3,3,'direita e baixo')):
            with self.subTest(label=label):
                self.series(dx,dy)
                r=self.chat('para onde o objeto se moveu?',self.ctx)
                self.assertEqual(r['status'],'MOTION_DIRECTION')
                self.assertIn(label,r['reply'])
                self.assertFalse(self.calls)
    def test_still(self):
        self.assertEqual(self.series(0,0)[0],'MOTION_STABLE')
    def test_flash(self):
        self.assertEqual(va._motion_reading([(i*.1,np.full((32,32),i*60.)) for i in range(3)])[0],'MOTION_CHANGE')
    def test_gap(self):
        samples=[]
        for t in (0,.11,.24,1.1):
            result=va._advance_motion(samples,np.zeros((25,25)),t)
        self.assertEqual(result[0],'MOTION_PENDING')
    def test_visual_and_motion(self):
        self.series(-4,0)
        r=self.chat('que objeto é esse?',self.ctx)
        self.assertIn('vermelho',r['reply'])
        self.assertIn('esquerda',r['reply'])
    def test_motion_no_model(self):
        self.series(4,0)
        self.answer={'status':'VISUAL_UNAVAILABLE'}
        self.assertIn('direita',self.chat('que objeto é esse?',self.ctx)['reply'])
    def test_pending(self):
        self.assertEqual(self.chat('está se mexendo?',self.ctx)['status'],'MOTION_PENDING')
    def test_motion_no_box(self):
        self.data.pop('regiao')
        self.assertEqual(self.chat('qual a direção?',self.ctx)['status'],'TARGET_REQUIRED')
    def test_combined(self):
        self.series(4,0)
        reply=self.chat('que objeto está se movendo e em qual direção?',self.ctx)['reply']
        self.assertIn('vermelho',reply)
        self.assertIn('direita',reply)
        self.assertIn('quadro isolado',self.calls[0][2])
    def test_reversal(self):
        frames=[]
        for i,pos in enumerate((10,15,10)):
            a=np.zeros((50,50))
            a[20:30,pos:pos+10]=180
            frames.append((i*.12,a))
        self.assertEqual(va._motion_reading(frames)[0],'MOTION_CHANGE')
    def test_revision_during_inference(self):
        self.series(4,0)
        def change(*args,**kw):
            self.preview.revision+=1
            return self.answer
        with patch.object(sys.modules['visual_frame_description'],'describe_frame',change):
            reply=self.chat('que objeto está se movendo?',self.ctx)
        self.assertEqual(reply['status'],'STALE_FRAME')
        self.assertNotIn('direita',reply['reply'])

    def follow(self):
        from genesis_scene import SceneAccumulator
        tracker=SceneAccumulator()
        now=time.monotonic()
        for i in range(3):
            shape={'kind':'round','box':[.1+i*.05,.2,.5+i*.05,.6]}
            self.data.update(tracks=va._selected_tracks(tracker,[shape],now-.2+i*.1),captured_at=now)
        return tracker,shape

    def test_continuity(self):
        self.follow()
        result=self.chat('é o mesmo objeto?',self.ctx)
        self.assertEqual(result['status'],'TRACK_HYPOTHESIS')
        self.assertIn('3 quadros',result['reply'])
        self.assertIn('direita',result['reply'])
        self.assertFalse(self.calls)

    def test_expired_track(self):
        tracker,shape=self.follow()
        rows=va._selected_tracks(tracker,[shape],tracker.at+.6)
        self.assertEqual(rows[0]['samples'],1)
        self.assertNotEqual(rows[0]['track'],self.data['tracks'][0]['track'])

    def test_ambiguous_crossing(self):
        tracker,shape=self.follow()
        rows=va._selected_tracks(tracker,[shape,dict(shape,box=[.22,.2,.62,.6])],tracker.at+.05)
        self.assertEqual([row['samples'] for row in rows],[1,1])

    def memory_fixture(self):
        import tempfile
        import genesis_scene
        from hyperdimensional import FHRRHyperdimensionalEngine
        from moac_conceptual_memory import ConceptualIndex
        directory=tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path=Path(directory.name)/'index.db'
        self._active_workspace_chat='chat1'
        text='apple is fruit'
        ConceptualIndex(path).ingest('chat1',kind='document',reference='sample',label='test',
            text=text,proposals=[dict(kind='relation',roles=dict(subject='apple',predicate='is',object='fruit'),
            gloss='',start=0,end=len(text))])
        self._kernel._kiwix_hmem=NS(recall_concept=ConceptualIndex(path,read_only=True).recall_evidenced)
        self.follow()
        row=dict(source='YOLOX',kind='apple',score=.92,track=2,samples=3,box=[.35,.35,.55,.55])
        scene=dict(observed_at=self.data['captured_at'],detector_status='CANDIDATES',candidates=[row])
        mock=patch.object(genesis_scene,'current_scene',return_value=dict(status='OBSERVED_SAMPLE',monitor=1,scene=scene))
        mock.start()
        self.addCleanup(mock.stop)
        task=NS(task_id='test',check_active=lambda:None)
        sys.modules['adaptive_resource_controller'].current_task_budget=NS(get=lambda:task)
        sys.modules['workspace_chat_archive']=NS(concept_scope_available=lambda s:True)
        self._kernel.vsa=FHRRHyperdimensionalEngine(dimension=256)
        return scene

    def test_memory(self):
        self.memory_fixture()
        r=self.chat('o que você lembra desse objeto?',self.ctx)
        self.assertEqual(r['status'],'CONCEPT_HYPOTHESIS',r)
        self.assertIn('apple → is → fruit',r['reply'])
        self.assertTrue(r['semantic_learning_blocked'])
        self.assertFalse(self._kernel.vsa.wave_monitor.scoped.producer_vectors(task_id='test'))
        self.assertFalse(self.calls)

    def test_scope_switch(self):
        self.memory_fixture()
        memory=self._kernel._kiwix_hmem
        recall=memory.recall_concept
        def change(*args,**kwargs):
            self._active_workspace_chat='chat2'
            return recall(*args,**kwargs)
        memory.recall_concept=change
        r=self.chat('memória visual',self.ctx)
        self.assertEqual(r['status'],'STALE_FRAME')
        self.assertNotIn('fruit',r['reply'])

    def test_wrong_box(self):
        scene=self.memory_fixture()
        scene['candidates'][0]['box']=[.7,.7,.9,.9]
        self.assertEqual(self.chat('memória visual',self.ctx)['status'],'INCONCLUSIVE')

    def test_scene_switch(self):
        scene=self.memory_fixture()
        memory=self._kernel._kiwix_hmem
        recall=memory.recall_concept
        def change(*args,**kwargs):
            scene['candidates'][0]['kind']='ball'
            return recall(*args,**kwargs)
        memory.recall_concept=change
        self.assertEqual(self.chat('memória visual',self.ctx)['status'],'STALE_FRAME')

    def test_slow_question_exact_crop(self):
        p=self.preview
        now=time.monotonic()
        with patch.object(va.time,'monotonic',return_value=now) as clock:
            self.assertEqual(p.question('reserve','local',7,0)['status'],'RESERVED')
            p.evidence.clear()
            p._images.clear()
            for i in range(1,13):
                clock.return_value=now+i
                self.assertEqual(p.question('pulse','local',7,0)['status'],'RESERVED')
            r=self.chat('o que é que está na região marcada',self.ctx)
            self.assertEqual(r['status'],'VISUAL_HYPOTHESIS')
            self.assertEqual(self.calls[-1][0],(40,20))
            p.question('release','local',7,0)
            self.assertIsNone(p.pixels('local',7,0))

    def test_no_implicit_fullscreen(self):
        self.data['regiao']=None
        for context in (self.ctx,{}):
            self.assertEqual(self.chat('o que é que está na região marcada',context)['status'],'TARGET_REQUIRED')
        self.assertFalse(self.calls)

    def test_stop_revokes_pending_question(self):
        p=self.preview
        p.question('reserve','local',7,0)
        p.stop('local')
        self.assertIsNone(p._question)
        self.assertEqual(p.question('pulse','local',7,0)['status'],'STALE_FRAME')
        self.assertFalse(p.current('local',0))

    def test_new_selection_revokes_pin(self):
        p=self.preview
        p.question('reserve','local',7,0)
        p.latest={'seq':9,'status':'FRAME','revision':1}
        p.read('local',7,dict(revision=1,box=None))
        self.assertIsNone(p._question)
        self.assertEqual(self.chat('o que é isso?',self.ctx)['status'],'STALE_FRAME')

    def test_no_revival_after_timeout(self):
        p=self.preview
        p.question('reserve','local',7,0)
        with patch.object(va.time,'monotonic',return_value=p.until+1):
            self.assertEqual(p.question('pulse','local',7,0)['status'],'STALE_FRAME')
            self.assertIsNone(p.pixels('local',7,0))

    def test_expired_pin_with_live_session(self):
        p=self.preview
        p.question('reserve','local',7,0)
        p.until=time.monotonic()+90
        with patch.object(va.time,'monotonic',return_value=time.monotonic()+41):
            self.assertIsNone(p.pixels('local',7,0))
            self.assertIsNone(p._question)

    def numbered(self):
        self.data.update(regiao=None,formas_na_tela=['square','round'],
                         shape_boxes=((0,0,1,1),(.35,.35,.65,.65)))

    def test_numbered_crop(self):
        self.numbered()
        for question in ('o que é o objeto 2?', 'forma nº 2', 'contorno #2'):
            result=self.chat(question,self.ctx)
            self.assertIn('Objeto 2',result['reply'])
            size,colors,prompt=self.calls[-1]
            self.assertEqual(size,(28,14))
            self.assertEqual(colors,((255,255),(0,0),(0,0)))
            self.assertNotIn('objeto 2',prompt)

    def test_numbered_invalid(self):
        self.numbered()
        for n in (0,3,9999):
            self.assertEqual(self.chat(f'objeto {n}',self.ctx)['status'],'TARGET_REQUIRED')
        self.data['regiao']={'box':(.25,.25,.75,.75)}
        self.assertEqual(self.chat('objeto 1',self.ctx)['status'],'TARGET_REQUIRED')
        self.assertFalse(self.calls)

    def test_numbered_timeout(self):
        self.numbered()
        self.answer={'status':'VISUAL_UNAVAILABLE','reason':'TimeoutError'}
        result=self.chat('o que é o objeto 2?',self.ctx)
        self.assertIn('centro avermelhado',result['reply'])
        self.assertIn('tempo de espera',result['reply'])
        self.assertNotIn('maçã',result['reply'])
        self.assertEqual(len(self.calls),1)

    def test_numbered_reserved(self):
        self.numbered()
        self.preview.question('reserve','local',7,0)
        self.preview._images.clear()
        self.preview.evidence.clear()
        self.chat('objeto 2',self.ctx)
        self.assertEqual(self.calls[-1][0],(28,14))


    def test_many(self):
        self.numbered()
        self.data.update(shape_boxes=[(i/6,.1,(i+1)/6,.9) for i in range(6)],formas_na_tela=['round']*6)
        def batch(*args,**kw):
            self.calls.append(kw['panels'])
            return dict(status='VISUAL_HYPOTHESIS',items={i:f'tile {i}' for i in kw['panels']})
        with patch.object(sys.modules['visual_frame_description'],'describe_frame',batch):
            r=self.chat('analise todos os objetos',self.ctx)
        self.assertEqual(self.calls,[(1,2,3,4),(5,6)])
        self.assertIn('6/6',r['reply'])
        self.assertIn('tile 6',r['reply'])

    def test_nested_partial(self):
        self.numbered()
        self.answer={'status':'BUDGET_INSUFFICIENT'}
        r=self.chat('compare os objetos 1 e 2',self.ctx)
        self.assertIn('dentro de #1',r['reply'])
        self.assertIn('0/2',r['reply'])

    def test_group_disallowed(self):
        self.numbered()
        self.assertEqual(self.chat('objetos 1, 2 e 3',self.ctx)['status'],'TARGET_REQUIRED')
        self.assertFalse(self.calls)

    def test_session_example(self):
        from hyperdimensional import FHRRHyperdimensionalEngine
        self.numbered()
        self._kernel.vsa=FHRRHyperdimensionalEngine(dimension=1024)
        self._active_workspace_chat='a'
        self.assertEqual(self.chat('aprenda objeto 2 como maçã',self.ctx)['status'],'SESSION_EXAMPLE')
        self.assertFalse(self.calls)
        self.assertIn('maçã',self.chat('objeto 2',self.ctx)['reply'])
        self.assertNotIn('maçã',self.calls[-1][2])
        self._active_workspace_chat='b'
        self.assertNotIn('maçã',self.chat('objeto 2',self.ctx)['reply'])
        self.preview.stop('local')
        self.assertFalse(self.preview.examples)

    def test_appearance_discrimination(self):
        from hyperdimensional import FHRRHyperdimensionalEngine
        engine=FHRRHyperdimensionalEngine(dimension=1024)
        a,b,c=[va._appearance(engine,Image.new('RGB',(n,n),color),'round')
               for n,color in [(30,'red'),(60,'red'),(30,'blue')]]
        self.assertGreater(engine.similarity(a,b),.99)
        self.assertLess(engine.similarity(a,c),.70)

    def test_deep_budget(self):
        self.numbered()
        b=NS(reasoning_mode='DEEP',deadline_monotonic=time.monotonic()+30)
        sys.modules['adaptive_resource_controller'].current_task_budget=NS(get=lambda:b)
        self.chat('descreva o objeto 2 em detalhes',self.ctx)
        self.assertEqual(len(self.calls),2)
        b.deadline_monotonic=time.monotonic()+5
        self.chat('objeto 2',self.ctx)
        self.assertEqual(len(self.calls),3)

    def test_stale_group(self):
        self.numbered()
        def change(*args,**kwargs):
            self.preview.stop('local')
            return dict(status='VISUAL_HYPOTHESIS',items={1:'a',2:'b'})
        with patch.object(sys.modules['visual_frame_description'],'describe_frame',change):
            self.assertEqual(self.chat('objetos 1 e 2',self.ctx)['status'],'STALE_FRAME')

    def test_24_contours_and_motion(self):
        self.data.update(regiao={'box':(0,0,1,1)},formas_na_tela=['square']*24,
            shape_boxes=[(i%6/6,i//6/4,(i%6+1)/6,(i//6+1)/4) for i in range(24)],
            movimento=('MOTION_DIRECTION','direita'))
        def batch(*args,**kw):
            self.calls.append(kw['panels'])
            return dict(status='VISUAL_HYPOTHESIS',items={i:'amostra' for i in kw['panels']})
        with patch.object(sys.modules['visual_frame_description'],'describe_frame',batch):
            result=self.chat('descreva os objetos 1 a 24 e o movimento',self.ctx)
        self.assertEqual(len(self.calls),6)
        self.assertIn('24/24',result['reply'])
        self.assertIn('região inteira: direita',result['reply'])


class FocusBudget(unittest.TestCase):
    def test_focused_inference_limit(self):
        from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
        from visual_frame_description import describe_frame
        from threading import Event
        from unittest.mock import Mock
        vision=Mock()
        vision._consultar_visual_json.side_effect=TimeoutError()
        budget=SharedTaskBudget('t','BALANCED',time.monotonic()+30,Event(),ExecutionLimits(3,2,2,1024))
        result=describe_frame(vision,Image.new('RGB',(960,480)),budget,
            endpoint='http://127.0.0.1:11435/api/chat',model='fixture',valid=lambda:True,
            inventory=lambda **kw:{'status':'MODEL_PRESENT'},focused=True,question='Qual objeto?')
        call=vision._consultar_visual_json.call_args
        self.assertEqual(call.args[0].size,(320,160))
        self.assertEqual(call.args[3],96)
        self.assertLessEqual(call.kwargs['timeout'],28)
        self.assertEqual(result['reason'],'TimeoutError')
        self.assertEqual(vision._consultar_visual_json.call_count,1)

    def test_panel_schema_refuses_incomplete_mapping(self):
        from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits
        from visual_frame_description import describe_frame
        from threading import Event
        from unittest.mock import Mock
        vision=Mock()
        for raw,status in (({'objeto_2':'a'},'INVALID_VISUAL_DESCRIPTION'),
                           ({'objeto_2':'a','objeto_4':'b'},'VISUAL_HYPOTHESIS')):
            vision._consultar_visual_json.return_value=raw
            budget=SharedTaskBudget('t','DEEP',time.monotonic()+60,Event(),ExecutionLimits(8,8,8,2048))
            result=describe_frame(vision,Image.new('RGB',(432,216)),budget,
                endpoint='http://127.0.0.1:11435/api/chat',model='fixture',valid=lambda:True,
                inventory=lambda **kw:{'status':'MODEL_PRESENT'},panels=(4,2),deep=True)
            self.assertEqual(result['status'],status)
            if status=='VISUAL_HYPOTHESIS':self.assertEqual(result['items'],{4:'b',2:'a'})
            self.assertEqual(budget.snapshot()['inference_calls_used'],1)


class PaintObservation(unittest.TestCase):
    chat=route()

    def setUp(self):
        from unittest.mock import Mock
        self.display=dict(number=1,left=-853,top=0,width=853,height=480)
        self.p=va.LivePreview(NS(allow_capture=True))
        self.p.session='preview'
        self.p.until=time.monotonic()+30
        self.ctx=dict(key='preview',seq=13,revision=0,surface='vision')
        self.data=dict(display=self.display,monitor=1,regiao=None)
        self.vision=Mock()
        self._kernel=NS(visual_attention=NS(preview=self.p),vision=self.vision,
                        get_foveal_attention=lambda:self.p.manager)
        self.window=(12,99,123.,'mspaint.exe','Sem título - Paint')
        for mock in (patch.object(va,'preview_displays',return_value=[dict(self.display,number=2,left=0),self.display]),
                     patch.object(va,'_monitor_window',side_effect=lambda *args:self.window),
                     patch.dict(sys.modules,{'adaptive_resource_controller':NS(current_task_budget=NS(get=lambda:object()))})):
            mock.start()
            self.addCleanup(mock.stop)
        self.paint()

    def paint(self,width=0):
        from PIL import ImageDraw
        frame=Image.new('RGB',(853,480),'white')
        draw=ImageDraw.Draw(frame)
        for method,box,color in ((draw.rectangle,(70,104,309,256),'black'),
                                  (draw.ellipse,(531,105,692,266),'#0078d7')):
            method(box,outline=color,width=width or 1,fill=None if width else color)
        self.install(frame)

    def install(self,frame):
        stream=io.BytesIO()
        frame.save(stream,'JPEG',quality=76)
        self.p._images[13]=base64.b64encode(stream.getvalue())
        self.p.evidence[13]=(time.monotonic(),0,self.data)
        self.vision.capture_screen_region.return_value=frame

    def test_question_routes(self):
        for question in ('Qual aplicativo está aberto no monitor 1 agora?',
                         'Leia o texto no monitor 1','Quais formas, cores e posições aparecem no monitor 1?',
                         'Qual o título da janela do ChatGPT no monitor 1?'):
            self.assertEqual(va.observation_request(question)[0],1)
        for question in ('abra o Paint no monitor 1','clique no texto do monitor 1',
                         'crie um texto','qual o título do livro?','/visao monitor 1'):
            self.assertIsNone(va.observation_request(question))

    def icon_panel(self):
        from PIL import ImageDraw

        im=Image.new('RGB',(853,480),'white')
        d=ImageDraw.Draw(im)
        for y in [52,63,74]:
            d.rounded_rectangle((22,y,62,y+4),2,fill='black')
        for i in range(3):
            d.ellipse((115+14*i,60,122+14*i,67),fill='black')
            d.ellipse((207,48+14*i,214,55+14*i),fill='black')
        for x in [285,390]:
            d.ellipse((x,46,x+29,75),outline='black',width=4)
            d.line((x+25,71,x+38,84),fill='black',width=4)
        d.line((398,60,411,60),fill='black',width=3)
        d.line((404,54,404,66),fill='black',width=3)
        d.line((488,52,527,52),fill='black',width=4)
        d.rectangle((501,46,514,50),outline='black',width=3)
        d.line([(493,57),(495,84),(520,84),(522,57)],fill='black',width=3)
        for x in [503,512]:d.line((x,61,x,78),fill='black',width=3)
        d.line([(590,45),(632,64),(590,83),(596,64),(590,45)],fill='black',width=4)
        d.line((596,64,628,64),fill='black',width=3)
        for x in [690,715]:
            d.rounded_rectangle((x,54,x+21,73),8,outline='black',width=4)
        d.line((701,64,725,64),fill='black',width=4)
        return im

    def test_symbol_pixels(self):
        from PIL import ImageOps
        from visual_shape_candidates import symbol_candidates
        im=self.icon_panel()
        for sample in (im,ImageOps.invert(im),im.resize((512,288))):
            self.assertEqual([row['kind'] for row in symbol_candidates(sample)],
              ['barras','pontos_h','pontos_v','lupa','zoom','lixeira','enviar','corrente'])

    def test_adaptive_uia_and_missing_control(self):
        from unittest.mock import Mock
        self._kernel.eye=Mock()
        self._kernel.eye.scan_uia_properties.return_value=[dict(control_type='ButtonControl',name='Menu',
            rect=(-800,10,-750,60),process_id=99,is_offscreen=False,is_password=False,is_enabled=True)]
        q='Identifique os botões no modo adaptativo'
        with patch('gui_vision_adapter.analyze',return_value=dict(status='OK',boxes=[[.1,.1,.2,.2]])) as teacher:
            self.assertIn('Rota adaptativa · UIA',self.chat(q,self.ctx)['reply'])
            teacher.assert_not_called()
            self._kernel.eye.scan_uia_properties.return_value=[]
            self.assertIn('sem controle na UIA',self.chat(q,self.ctx)['reply'])
            teacher.assert_called_once()
            self.data['regiao']=dict(box=(.1,.1,.3,.3))
            with patch.object(va,'_read_words',return_value='Pesquisar'):
                self.assertIn('OCR regional',self.chat(q,self.ctx)['reply'])
            teacher.assert_called_once()

    def test_adaptive_does_not_ignore_icons_outside_uia(self):
        from unittest.mock import Mock
        self._kernel.eye=Mock()
        self._kernel.eye.scan_uia_properties.return_value=[dict(control_type='ButtonControl',name='Menu',
            rect=(-840,40,-780,88),process_id=99,is_offscreen=False,is_password=False,is_enabled=True)]
        self.install(self.icon_panel())
        with patch('gui_vision_adapter.analyze',return_value=dict(status='UNAVAILABLE')) as teacher:
            result=self.chat('Identifique os botões no modo adaptativo',self.ctx)
            teacher.assert_called_once()
        self.assertIn('OmniParser indisponível',result['reply'])
        self.assertIn('lixeira',result['reply'])
        self.assertFalse(result['dispatched'])

    def test_single_ocr_label_cannot_resolve_panel(self):
        self.data['regiao']=dict(box=(0.,0.,1.,1.))
        self.install(self.icon_panel())
        with patch.object(va,'_read_words',return_value='Pesquisar') as reader, \
             patch('gui_vision_adapter.analyze',return_value=dict(status='UNAVAILABLE')) as teacher:
            result=self.chat('Identifique os botões no modo adaptativo',self.ctx)
            reader.assert_not_called()
            teacher.assert_called_once()
        self.assertIn('lixeira',result['reply'])
        self.assertFalse(result['dispatched'])

    def test_adaptive_and_fixed_queries_use_same_frame(self):
        from unittest.mock import Mock
        self._kernel.eye=Mock()
        self.install(Image.new('RGB',(853,480),'white'))
        for label in ['Menu','Pesquisar','Enviar','Excluir',None]:
            rows=[dict(control_type='ButtonControl',name=label,rect=(-810,10,-780,45),
                       process_id=99,is_offscreen=False,is_password=False,is_enabled=True)] if label else []
            self._kernel.eye.scan_uia_properties.return_value=rows
            with patch('gui_vision_adapter.analyze',return_value=dict(status='OK',boxes=[])) as teacher:
                fixed=self.chat('Identifique os botões com OmniParser',self.ctx)
                teacher.assert_called_once()
                teacher.reset_mock()
                adaptive=self.chat('Identifique os botões no modo adaptativo',self.ctx)
                self.assertEqual(teacher.call_count,int(not label))
                for result in (fixed,adaptive):
                    self.assertFalse(result['dispatched'])
                    self.assertIn('quadro 13',result['reply'])
                    if label:self.assertIn(label.lower(),result['reply'])
        self.vision.capture_screen_region.assert_not_called()

    def map_fixture(self):
        from unittest.mock import Mock
        self.install(Image.new('RGB',(853,480),'white'))
        self._kernel.eye=Mock()
        def row(role,rect,name=''):
            return dict(control_type=role,rect=rect,name=name,process_id=99,is_password=False,
                        is_enabled=True,is_offscreen=False,runtime_id=tuple(rect))
        rows=[row('PaneControl',(-850,5,-370,180)),row('ButtonControl',(-805,22,-675,65)),
              row('ButtonControl',(-640,22,-490,65),'Salvar'),row('EditControl',(-810,80,-590,122))]
        self._kernel.eye.scan_uia_properties.return_value=rows
        self.vision.extrair_texto_e_coordenadas.return_value=[
            dict(texto='Pesquisar',x=58,y=30,w=95,h=20,confianca=.99),
            dict(texto='privado',x=55,y=88,w=67,h=20,confianca=.98)]
        return rows

    def test_map_declines_zoom_symbol_named_search(self):
        rows=self.map_fixture()
        rows[1].update(name='Pesquisar',rect=(-805,22,-751,76))
        self.vision.extrair_texto_e_coordenadas.return_value=[]
        frame=Image.new('RGB',(853,480),'white')
        frame.paste(self.icon_panel().crop((383,38,437,92)),(48,22))
        self.install(frame)
        result=self.chat('Plano visual para pesquisar',self.ctx)
        self.assertIn('conflito entre fontes',result['reply'])
        self.assertNotIn('Plano sugerido',result['reply'])

    def test_reference_shapes_are_cached_without_screen_pixels(self):
        from visual_shape_candidates import _icon_library,symbol_candidates
        _icon_library.cache_clear()
        for frame in (self.icon_panel(),Image.new('RGB',(100,100),'white')):
            symbol_candidates(frame)
        self.assertEqual(_icon_library.cache_info().misses,1)
        self.assertFalse(_icon_library()[1].flags.writeable)

    def test_map_external_label_ignores_other_panel_and_low_confidence(self):
        rows=self.map_fixture()
        rows[3].update(rect=(-694,80,-540,122),keyboard_focusable=True,value_readonly=False)
        word=dict(texto='Pesquisar',x=55,y=88,w=87,h=20,confianca=.69)
        self.vision.extrair_texto_e_coordenadas.return_value=[word]
        q='Plano para pesquisar'
        self.assertNotIn('Plano sugerido',self.chat(q,self.ctx)['reply'])
        word['confianca']=.99
        rows.append(dict(rows[0],rect=(-840,70,-700,140)))
        self.assertNotIn('Plano sugerido',self.chat(q,self.ctx)['reply'])

    def test_input_contents_are_not_a_search_label(self):
        rows=self.map_fixture()
        rows[3].update(keyboard_focusable=True,value_readonly=False)
        self.vision.extrair_texto_e_coordenadas.return_value=[
            dict(texto='Pesquisar',x=55,y=88,w=87,h=20,confianca=.98)]
        self.assertNotIn('Plano sugerido',self.chat('Plano para pesquisar',self.ctx)['reply'])

    def test_external_ocr_label_binds_one_field(self):
        rows=self.map_fixture()
        rows[3].update(rect=(-694,80,-540,122),keyboard_focusable=True,value_readonly=False)
        self.vision.extrair_texto_e_coordenadas.return_value=[
            dict(texto='Pesquisar',x=55,y=88,w=87,h=20,confianca=.98)]
        q='Plano para pesquisar'
        self.assertIn('conferir o campo',self.chat(q,self.ctx)['reply'])
        rows.append(dict(rows[3],rect=(-690,80,-550,122),runtime_id=(5,)))
        self.assertNotIn('Plano sugerido',self.chat(q,self.ctx)['reply'])

    def test_non_focusable_search_field_is_excluded(self):
        rows=self.map_fixture()
        rows[3].update(name='Pesquisar',keyboard_focusable=False)
        self.vision.extrair_texto_e_coordenadas.return_value=[]
        self.assertNotIn('Plano sugerido',self.chat('Plano para pesquisar',self.ctx)['reply'])

    def test_send_is_not_upload_or_submit(self):
        rows=self.map_fixture()
        self.vision.extrair_texto_e_coordenadas.return_value=[]
        rows[1].update(rect=(-579,80,-510,120))
        rows[3].update(name='Mensagem',value_readonly=False,keyboard_focusable=True)
        for name in ('Enviar arquivo','Enviar convite','Submit','Send payment'):
            rows[1]['name']=name
            with self.subTest(name=name):
                ans=self.chat('Plano para enviar uma mensagem',self.ctx)
                self.assertNotIn('Plano sugerido',ans['reply'])
                self.assertFalse(ans['dispatched'])

    def test_duplicate_target_in_same_position(self):
        rows=self.map_fixture()
        self.vision.extrair_texto_e_coordenadas.return_value=[]
        rows[1]['name']='Pesquisar'
        rows.append(dict(rows[1],name='Excluir',runtime_id=(45,)))
        self.assertNotIn('Plano sugerido',self.chat('Plano para pesquisar',self.ctx)['reply'])

    def test_reordering_uia_rows_is_not_window_change(self):
        rows=self.map_fixture()
        self._kernel.eye.scan_uia_properties.side_effect=[rows,list(reversed(rows))]
        self.assertIn('Mapa local',self.chat('Mapeie a interface',self.ctx)['reply'])

    def test_transient_name_change_after_ocr(self):
        rows=self.map_fixture()
        self._kernel.eye.scan_uia_properties.side_effect=[rows,[dict(r,name='Excluir') for r in rows]]
        self.assertEqual(self.chat('Plano para pesquisar',self.ctx)['status'],'TARGET_CHANGED')

    def test_live_map_plan_ocr_and_privacy(self):
        self.map_fixture()
        result=self.chat('Plano visual para pesquisar',self.ctx)
        self.assertFalse(result['dispatched'])
        for text in ('painel → botão · pesquisa','OCR associado','salvar','Plano sugerido','recebeu foco'):
            self.assertIn(text,result['reply'])
        self.assertNotIn('privado',result['reply'])
        self.vision.capture_screen_region.assert_not_called()

    def test_live_map_selected_area_negative_monitor(self):
        self.map_fixture()
        self.data['regiao']=dict(box=(40/853,15/480,200/853,75/480))
        self.vision.extrair_texto_e_coordenadas.return_value=[
            dict(texto='Anexar',x=20,y=10,w=44,h=18,confianca=.97),
            dict(texto='arquivo',x=68,y=11,w=45,h=16,confianca=.96)]
        answer=self.chat('Mapeie a interface',self.ctx)['reply']
        self.assertIn('anexar',answer)
        self.assertNotIn('salvar',answer)

    def test_send_plan_requires_same_panel_and_writable_message_field(self):
        rows=self.map_fixture()
        self.vision.extrair_texto_e_coordenadas.return_value=[]
        rows[1].update(name='Enviar',rect=(-579,80,-510,120))
        rows[3].update(name='Mensagem',value_readonly=False,keyboard_focusable=True)
        def plan():
            result=self.chat('Plano visual para enviar uma mensagem',self.ctx)
            self.assertFalse(result['dispatched'])
            return result['reply']
        self.assertIn('pedir confirmação',plan())
        rows[3]['value_readonly']=True
        self.assertNotIn('Plano sugerido',plan())
        rows[3]['value_readonly']=False
        rows.append(dict(rows[0],rect=(-585,70,-500,140)))
        self.assertNotIn('Plano sugerido',plan())

    def test_plan_menu_and_disabled_target(self):
        rows=self.map_fixture()
        self.vision.extrair_texto_e_coordenadas.return_value=[]
        rows[1]['name']='Menu'
        q='Plano para abrir o menu'
        self.assertIn('verificar se o menu abriu',self.chat(q,self.ctx)['reply'])
        rows[1]['is_enabled']=False
        self.assertNotIn('Plano sugerido',self.chat(q,self.ctx)['reply'])

    def test_map_rejects_moved_control_during_ocr(self):
        rows=self.map_fixture()
        self._kernel.eye.scan_uia_properties.side_effect=[rows,rows[1:]]
        self.assertEqual(self.chat('Mapeie a interface',self.ctx)['status'],'TARGET_CHANGED')

    def test_map_conflicting_role_or_duplicate_never_plans(self):
        rows=self.map_fixture()
        rows[1]['name']='Excluir'
        result=self.chat('Plano para pesquisar',self.ctx)
        self.assertIn('conflito entre fontes',result['reply'])
        self.assertNotIn('Plano sugerido',result['reply'])
        rows[1]['name']=''
        rows.append(dict(rows[1],runtime_id=(22,55)))
        result=self.chat('Plano para pesquisar',self.ctx)
        self.assertNotIn('OCR associado',result['reply'])
        self.assertNotIn('Plano sugerido',result['reply'])

    def test_map_no_cross_panel_hint_or_unregistered_label(self):
        from ui_world_model import interpret_ui_world
        rows=[dict(control_type='PaneControl',rect=r) for r in ((0,0,80,80),(80,0,160,80))]
        rows.append(dict(control_type='ButtonControl',name='Mais opções',rect=(45,2,78,28)))
        words=[dict(name='Responder',role='text',registration_id='current',
                    coordinate_space='screen_physical',bbox=(82,4,152,21)),
               dict(name='Excluir',role='text',registration_id='old',
                    coordinate_space='screen_physical',bbox=(46,5,76,20))]
        world=interpret_ui_world(app={'pid':99,'hwnd':20},frame={'window_rect':(0,0,160,200),
            'registration_id':'current'},uia=rows,ocr=words)
        item=world['functional_context'][0]
        self.assertFalse(item['ocr_associated'])
        self.assertIn('window_menu',item['hypotheses'])
        self.assertLess(item['hypotheses'].index('window_menu'),item['hypotheses'].index('message_options'))

    def test_symbol_readout(self):
        self.install(self.icon_panel())
        r=self.chat('Quais símbolos, botões e links aparecem e o que significam?',self.ctx)
        self.assertEqual(r['status'],'OBSERVED_SAMPLE',r)
        for text in ('três barras','três pontos verticais','três pontos horizontais',
                     'lupa','zoom','lixeira','avião de papel','elos','quadro 13'):
            self.assertIn(text,r['reply'])
        self.assertFalse(r['dispatched'])
        self.vision.capture_screen_region.assert_not_called()

    def test_symbol_accessibility(self):
        from unittest.mock import Mock
        def row(role,label,x,enabled=True):
            return dict(control_type=role,name=label,rect=(x,10,x+25,35),process_id=99,
                        is_offscreen=False,is_password=False,is_enabled=enabled)
        records=[row('ButtonControl','Excluir',-800,False),
                 row('ButtonControl','Send message',-740),
                 row('ButtonControl','More options',-700),
                 row('HyperlinkControl','não revelar endereço secreto',-660),
                 row('EditControl','Pesquisar',-620),
                 row('ButtonControl','Copiar link',-560),
                 row('ButtonControl','Zoom in',-500),
                 row('ButtonControl','Abrir menu',-440),
                 row('ButtonControl','Cancelar envio',-400),
                 dict(row('ButtonControl','Delete',-330),is_password=True),
                 dict(row('ButtonControl','Delete',-280),is_offscreen=True),
                 dict(row('ButtonControl','Delete',-230),process_id=12)]
        self._kernel.eye=Mock()
        self._kernel.eye.scan_uia_properties.return_value=records
        self.install(Image.new('RGB',(853,480),'white'))
        result=va.observe_requested(self._kernel,va.observation_request('Teste de reconhecimento no monitor 1'))
        for phrase in ('botão — excluir (desativado)','botão — enviar','mais opções',
                       'link — leva a uma página','campo de pesquisa','copiar link','botão — zoom','botão — menu'):
            self.assertIn(phrase,result['reply'])
        self.assertNotIn('secreto',result['reply'])
        self.assertEqual(result['reply'].count('excluir'),1)
        self.assertFalse(result['dispatched'])
        self.assertEqual(len(self._kernel.eye.method_calls),1)

    def test_symbol_restrict_region(self):
        self.data['regiao']=dict(box=[0.,0.,.1,.3])
        self.install(self.icon_panel())
        r=self.chat('O que significam os símbolos na região marcada?',self.ctx)
        self.assertIn('três barras',r['reply'])
        self.assertNotIn('lixeira',r['reply'])

    def test_symbol_negatives(self):
        from PIL import ImageDraw
        from visual_shape_candidates import symbol_candidates
        im=Image.new('RGB',(853,480),'white')
        d=ImageDraw.Draw(im)
        for i in range(4):d.ellipse((20+i*18,10,27+i*18,17),fill='black')
        d.ellipse((200,30,229,59),outline='black',width=3)
        d.line((100,50,130,50),fill='black',width=3)
        d.line((115,35,115,65),fill='black',width=3)
        self.assertEqual(symbol_candidates(im),[])
        for text in ('clique no botão enviar no monitor 1','abra o link na tela','o que é um link?'):
            self.assertIsNone(va.observation_request(text))

    def test_loupe_role_overrides_appearance(self):
        from unittest.mock import Mock
        self.install(self.icon_panel())
        self._kernel.eye=Mock()
        self._kernel.eye.scan_uia_properties.return_value=[dict(name='Zoom in',control_type='ButtonControl',
            process_id=99,rect=(-580,38,-514,88),is_password=False,is_offscreen=False,is_enabled=True)]
        result=self.chat('Quais ícones aparecem?',self.ctx)
        self.assertIn('lupa · Windows agora indica botão — zoom',result['reply'])
        self.assertNotIn('possível pesquisa',result['reply'])

    def test_symbol_changed_window(self):
        self.install(self.icon_panel())
        with patch.object(va,'_monitor_window',side_effect=[self.window,None]):
            r=self.chat('Quais botões estão na tela?',self.ctx)
        self.assertEqual(r['status'],'TARGET_CHANGED')
        self.assertNotIn('lixeira',r['reply'])

    def test_drawings(self):
        for width in (0,2,4):
            self.paint(width)
            r=self.chat('Quais formas, cores e posições aparecem?',self.ctx)
            self.assertIn('retângulo preto à esquerda',r['reply'])
            self.assertIn('círculo azul à direita',r['reply'])
            self.assertFalse(r['dispatched'])
        self.vision.capture_screen_region.assert_not_called()

    def test_regular_chat_single_capture(self):
        self.vision.extrair_texto_e_coordenadas.return_value=[]
        request=va.observation_request('Quais formas e texto aparecem no monitor 1?')
        r=va.observe_requested(self._kernel,request)
        self.vision.capture_screen_region.assert_called_once_with((-853,0,0,480))
        self.assertIn('círculo azul',r['reply'])
        self.assertEqual(r['status'],'PARTIAL')

    def test_monitor_and_app(self):
        r=self.chat('Qual aplicativo está aberto no monitor 1 agora?',self.ctx)
        self.assertIn('Paint',r['reply'])
        self.assertEqual(self.chat('Leia o texto no monitor 2',self.ctx)['status'],'SCOPE_MISMATCH')
        self.assertEqual(self.chat('Leia o texto nos monitores monitor 1 e monitor 2',self.ctx)['status'],'TARGET_REQUIRED')
        self.vision.capture_screen_region.assert_not_called()
        self.vision.extrair_texto_e_coordenadas.assert_not_called()

    def test_title(self):
        self.window=(12,33,80.,'ChatGPT.exe','Visão da BrainNet – ChatGPT')
        r=self.chat('Qual é o título da janela no monitor 1?',self.ctx)
        self.assertIn('Visão da BrainNet – ChatGPT',r['reply'])
        self.window=(*self.window[:-1],'')
        self.assertIn('Título indisponível',self.chat('qual o título?',self.ctx)['reply'])

    def test_window_switch(self):
        with patch.object(va,'_monitor_window',side_effect=[self.window,None]):
            r=self.chat('Qual o título no monitor 1?',self.ctx)
        self.assertEqual(r['status'],'TARGET_CHANGED')
        self.assertNotIn('Paint',r['reply'])

    def test_ocr_discard_after_selection_change(self):
        def change(image):
            self.p.revision+=1
            return [dict(x=5,y=10,w=60,h=16,texto='antigo',confianca=.99)]
        self.vision.extrair_texto_e_coordenadas.side_effect=change
        r=self.chat('Leia o texto',self.ctx)
        self.assertEqual(r['status'],'TARGET_CHANGED')
        self.assertNotIn('antigo',r['reply'])

    def test_ocr_retry(self):
        from PIL import ImageDraw
        frame=Image.new('RGB',(853,480),'white')
        d=ImageDraw.Draw(frame)
        for x in range(240,342,20):d.rectangle((x,250,x+12,271),fill='black')
        self.install(frame)
        self.vision.extrair_texto_e_coordenadas.side_effect=[[],[dict(x=1,y=1,w=50,h=20,texto='LUA 73',confianca=.95)]]
        r=self.chat('o que está escrito no monitor 1?',self.ctx)
        self.assertIn('LUA 73',r['reply'])
        self.assertLess(self.vision.extrair_texto_e_coordenadas.call_args.args[0].width,853)

    def deskdive(self,mode='ok',cleanup=None):
        """Exercise real pipes with a strict, local substitute for the Rust server."""
        import os,subprocess,tempfile
        folder=tempfile.TemporaryDirectory()
        cleanup=cleanup or self.addCleanup
        cleanup(folder.cleanup)
        exe=Path(folder.name)/'deskdive.exe'
        exe.touch()
        (exe.parent/'sample').write_bytes(self.p._images[13])
        server=r"""
import sys,json,time,os
def receive():
    msg=json.loads(input())
    assert msg['jsonrpc']=='2.0'
    return msg
def reply(req,result):
    print(json.dumps(dict(jsonrpc='2.0',id=req['id'],result=result)),flush=True)
assert 'BRAINNET_DESKDIVE_EXE' not in os.environ
req=receive()
assert req['method']=='initialize'
reply(req,dict(protocolVersion=req['params']['protocolVersion'],serverInfo=dict(name='deskdive')))
assert receive()['method']=='notifications/initialized'
for line in sys.stdin:
    req=json.loads(line)
    assert req['method']=='tools/call'
    assert req['params']==dict(name='desktop_observe',arguments=dict(monitor_id=r'\\.\DISPLAY1',include_image=True))
    mode=sys.argv[1]
    if mode=='timeout':time.sleep(10)
    meta=dict(monitor_id=r'\\.\DISPLAY1',bounds=dict(x=-853,y=0,width=853,height=480),width=853,height=480,roi=None)
    if mode=='monitor':meta['monitor_id']=r'\\.\DISPLAY2'
    if mode=='bounds':meta['bounds']['x']=0
    if mode=='size':meta.update(width=426,height=240)
    with open('sample') as f:data=f.read()
    reply(req,dict(isError=mode=='deny',content=[dict(type='text',text=json.dumps(meta)),
        dict(type='image',mimeType='image/jpeg',data=data)]))
"""
        original=subprocess.Popen
        children=[]
        def spawn(args,**kwargs):
            self.assertEqual(args,[str(exe),'mcp','--headless'])
            self.assertFalse(kwargs['shell'])
            child=original([sys.executable,'-I','-u','-c',server,mode],**kwargs)
            children.append(child)
            return child
        for mock in (patch.dict(os.environ,BRAINNET_DESKDIVE_EXE=str(exe),BRAINNET_VISION_BACKEND='deskdive'),
                     patch.object(subprocess,'Popen',side_effect=spawn)):
            mock.start()
            cleanup(mock.stop)
        return children

    def test_deskdive_chat(self):
        children=self.deskdive()
        request=va.observation_request('Quais formas e cores no monitor 1?')
        r=va.observe_requested(self._kernel,request)
        self.assertIn('Monitor 1 · DeskDive',r['reply'])
        self.assertIn('círculo azul à direita',r['reply'])
        self.assertIn('retângulo preto à esquerda',r['reply'])
        self.assertEqual([c.poll() for c in children],[0])
        self.vision.capture_screen_region.assert_not_called()

    def test_deskdive_reuse_and_cancel(self):
        children=self.deskdive()
        with va._DeskDiveCamera(self.display,lambda:self.p.manager.allow_capture) as camera:
            for _ in range(2):self.assertEqual(camera.image().size,(853,480))
            self.p.manager.allow_capture=False
            with self.assertRaisesRegex(va.DeskDiveUnavailable,'CANCELLED'):camera.image()
        self.assertEqual([c.poll() for c in children],[0])

    def test_deskdive_no_fallback(self):
        from contextlib import ExitStack
        for mode,code in [('monitor','TARGET_CHANGED'),('bounds','TARGET_CHANGED'),('size','INVALID_FRAME'),('deny','REJECTED')]:
            with self.subTest(mode=mode), ExitStack() as stack:
                children=self.deskdive(mode,stack.callback)
                r=va.observe_requested(self._kernel,va.observation_request('Leia o texto no monitor 1'))
                self.assertIn('DESKDIVE_'+code,r['reply'])
                self.assertEqual([c.poll() for c in children],[0])
        self.vision.extrair_texto_e_coordenadas.assert_not_called()
        self.vision.capture_screen_region.assert_not_called()

    def test_deskdive_timeout(self):
        children=self.deskdive('timeout')
        with self.assertRaisesRegex(va.DeskDiveUnavailable,'TIMEOUT'):
            with va._DeskDiveCamera(self.display,lambda:True) as camera:
                camera.timeout=.1
                camera.image()
        self.assertIsNotNone(children[0].poll())

    def test_deskdive_missing_exe(self):
        import os
        with patch.dict(os.environ,BRAINNET_VISION_BACKEND='deskdive',BRAINNET_DESKDIVE_EXE=''):
            r=va.observe_requested(self._kernel,va.observation_request('Leia o texto no monitor 1'))
        self.assertIn('DESKDIVE_EXE_REQUIRED',r['reply'])
        self.vision.capture_screen_region.assert_not_called()

    def test_deskdive_preview(self):
        import threading
        children=self.deskdive()
        self.p.manager._last_foveal_sample=None
        self.p.manager._continuous_vision=NS(mode='economy')
        self.p.show_edges=False
        def encode(ext,array,options):
            buf=io.BytesIO()
            Image.fromarray(array).save(buf,'JPEG')
            return True,buf.getvalue()
        cv=NS(COLOR_RGB2BGRA=1,COLOR_BGRA2BGR=2,IMWRITE_JPEG_QUALITY=3,
              cvtColor=lambda a,k:a,imencode=encode)
        worker=threading.Thread(target=self.p._run,args=('preview',self.display,480))
        with patch.dict(sys.modules,{'cv2':cv,'visual_object_detector':NS(detect_configured=None)}),              patch.object(va,'_preview_analysis',return_value=(np.full((18,32),42,dtype=np.uint8),None,[],None)):
            worker.start()
            try:
                with self.p.condition:
                    self.assertTrue(self.p.condition.wait_for(lambda:self.p.latest is not None,3))
                    self.assertEqual(self.p.latest['status'],'FRAME')
                    self.assertEqual(self.p.evidence[1][2]['backend'],'deskdive')
                    self.assertEqual(self.p.motor_sample[3],bytes([42])*576)
                    self.assertNotIn('motor_sample',self.p.latest)
                    self.assertFalse(self.p.latest['action_authorized'])
                    self.assertEqual(self.p.pixels('preview',1,0).size,(853,480))
            finally:
                self.p.stop()
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(children),1)
        self.assertIsNotNone(children[0].poll())

    def aios(self,answer='{"id":2}',command='/aios apontar monitor 1 forma círculo azul',offset=0):
        import os,json,threading
        import inference_backend
        from unittest.mock import Mock
        self.deskdive()
        budget=Mock(deadline_monotonic=time.monotonic()+60,cancellation_event=threading.Event())
        def motor(gesture,point):
            return dict(status='EFFECT_VERIFIED',own_cursor=dict(window_position_verified=True,
                after=[point[0]+offset,point[1]]))
        self._move_desktop_cursor=Mock(side_effect=motor)
        self.requests=[]
        def respond(req,timeout):
            self.requests.append((req.full_url,json.loads(req.data)))
            data=dict(model='brainnet-qwen3:0.6b-q8',done=True,done_reason='stop',
                      message=dict(content=answer),eval_count=6,prompt_eval_count=90)
            return io.BytesIO(json.dumps(data).encode())
        prompts=NS(OLLAMA_GENERATE_URL='http://127.0.0.1:11435/api/generate')
        with patch.dict(os.environ,BRAINNET_AIOS_MODEL='brainnet-qwen3:0.6b-q8'),              patch.dict(sys.modules,{'assistant_prompts':prompts}),              patch.object(inference_backend,'local_http_opener',return_value=respond):
            result=va.aios_command(self,command,budget)
        self.budget=budget
        return result

    def test_aios_own_pointer(self):
        r=self.aios()
        self.assertEqual(r['status'],'EFFECT_VERIFIED',r)
        self.assertTrue(r['target_pixels_stable'])
        self.assertFalse(r['semantic_verified'])
        self.assertFalse(r['dispatched'])
        gesture,(x,y)=self._move_desktop_cursor.call_args.args
        self.assertEqual(gesture,'point')
        self.assertTrue(-250<x<-230 and 178<y<194)
        self.budget.finish_inference.assert_called_once()
        self.assertEqual(len(self.requests),1)
        url,body=self.requests[0]
        self.assertEqual(url,'http://127.0.0.1:11435/api/chat')
        self.assertEqual(body['format']['properties']['id']['enum'],[0,1,2])
        self.assertTrue(all('images' not in msg for msg in body['messages']))
        self.vision.extrair_texto_e_coordenadas.assert_not_called()

    def test_aios_ocr_locate_only(self):
        self.vision.extrair_texto_e_coordenadas.return_value=[
            dict(x=100,y=305,w=90,h=20,texto='SOL 42',confianca=.99)]
        r=self.aios('{"id":1}','/aios localizar monitor 1 texto SOL 42')
        self.assertEqual(r['status'],'VISUAL_CANDIDATE',r)
        self.assertEqual(r['point'],(-708,315))
        self._move_desktop_cursor.assert_not_called()

    def test_aios_invalid_id(self):
        self.assertEqual(self.aios('{"id":3}')['status'],'INCONCLUSIVE')
        self._move_desktop_cursor.assert_not_called()

    def test_aios_extra_action(self):
        self.assertEqual(self.aios('{"id":2,"click":true}')['status'],'INCONCLUSIVE')
        self._move_desktop_cursor.assert_not_called()

    def test_aios_changed_window(self):
        with patch.object(va,'_monitor_window',side_effect=[self.window,self.window,None]):
            self.assertEqual(self.aios()['status'],'TARGET_CHANGED')
        self._move_desktop_cursor.assert_not_called()

    def test_aios_missed_target(self):
        self.assertEqual(self.aios(offset=20)['status'],'GOAL_UNVERIFIED')

    def test_aios_changed_pixels(self):
        original=va._DeskDiveCamera.image
        def changed(camera):
            frame=original(camera)
            if camera.seq==4:frame.paste('white',(510,90,710,290))
            return frame
        with patch.object(va._DeskDiveCamera,'image',changed):
            self.assertEqual(self.aios()['status'],'GOAL_UNVERIFIED')
        self._move_desktop_cursor.assert_called_once()

    def test_aios_reject_other_commands(self):
        self.assertEqual(self.aios(command='/aios clicar monitor 1 texto OK')['status'],'TARGET_REQUIRED')
        self.assertEqual(self.requests,[])
        self._move_desktop_cursor.assert_not_called()

    def test_aios_chat_dispatch(self):
        tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
        branch=next(node for node in ast.walk(tree) if isinstance(node,ast.If)
                    and any(isinstance(n,ast.Constant) and n.value=='/aios' for n in ast.walk(node.test)))
        branch.orelse=[]
        code=compile(ast.Module(body=[branch],type_ignores=[]),'aios','exec')
        scope=dict(self=self,surface=None,text='/aios localizar monitor 1 forma círculo azul',task_budget=object())
        with patch.object(va,'aios_command') as command:
            exec(code,scope)
            command.assert_called_once_with(self,scope['text'],scope['task_budget'])
            scope.update(surface={'surface':'notes'})
            exec(code,scope)
            command.assert_called_once()


class CursorLearning(unittest.TestCase):
    def setUp(self):
        import threading,contextlib
        from unittest.mock import Mock
        from execution_authority import authorization_scope
        import desktop_own_cursor as motor
        self.motor=motor
        self.token=threading.Event()
        self.stack=contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(authorization_scope(self.token))
        self.display=dict(number=1,left=-853,top=0,width=853,height=480)
        self.window=(101,63,100.,'paint.exe','Documento')
        self.pattern=Mock()
        self.pattern.Invoke.return_value=True
        self.node=NS(IsPassword=False,IsEnabled=True,IsOffscreen=False,ProcessId=63,
            ControlTypeName='ButtonControl',Name='Pincel',AutomationId='paintBrush',
            GetRuntimeId=lambda:[1,22],GetInvokePattern=lambda:self.pattern)
        self.row=dict(name='Pincel',process_id=63,control_type='ButtonControl',
            is_enabled=True,is_offscreen=False,is_password=False,automation_id='paintBrush',runtime_id=(1,22))
        self.resize((-500,100,-460,140))
        self.auto=NS(UIAutomationInitializerInThread=contextlib.nullcontext,ControlFromPoint=lambda x,y:self.node)
        self.manager=NS(allow_capture=True)
        self.scan=Mock(return_value=[self.row])
        self.bridge=NS(_active_workspace_chat='a',_kernel=NS(get_foveal_attention=lambda:self.manager,
            eye=NS(scan_uia_properties=self.scan)),_move_desktop_cursor=Mock(return_value={'status':'EFFECT_VERIFIED',
            'own_cursor':dict(after=(-480,120),window_position_verified=True,trajectory=[(-550,100),(-480,120)])}))
        self.budget=Mock()
        for ctx in (patch.dict(sys.modules,{'uiautomation':self.auto}),
                    patch.object(va,'preview_displays',return_value=[self.display]),
                    patch.object(va,'_monitor_window',side_effect=lambda *a:self.window)):
            self.stack.enter_context(ctx)

    def resize(self,rect):
        self.row['rect']=rect
        self.node.BoundingRectangle=NS(left=rect[0],top=rect[1],right=rect[2],bottom=rect[3])

    def send(self,text):
        return self.motor.mouse_command(self.bridge,'/mouse '+text,self.budget,self.bridge._active_workspace_chat)

    def teach(self,button=1):
        samples=iter([(-550,101),(-520,105),(-480,120)])
        pos=[]
        def cursor():
            pos.append(next(samples))
            return pos[-1]
        api=NS(GetCursorPos=cursor,GetAsyncKeyState=lambda k:32768 if k==button and len(pos)==3 else 0)
        with patch.dict(sys.modules,{'win32api':api}):
            self.assertEqual(self.send('ensinar monitor 1')['status'],'OBSERVED_SAMPLE')

    def confirm_text(self,cmd='clicar monitor 1 botão Pincel'):
        r=self.send(cmd)
        self.assertEqual(r['status'],'AUTHORIZATION_REQUIRED',r)
        self.pattern.Invoke.assert_not_called()
        return 'confirmar '+r['reply'].split()[-1]

    def test_paths_and_intent(self):
        from own_cursor import direct_motion,plan_desktop_motion
        self.assertEqual(direct_motion('mova o mouse em qualquer direção')['gesture'],'any')
        for name in ('quadrado','círculo','retângulo','triângulo','oito'):
            intent=direct_motion('faça um '+name+' com o cursor')
            pts,_=plan_desktop_motion([(-853,0,0,480)],(-850,4),intent['gesture'])
            self.assertGreater(len(set(pts)),15)
            self.assertTrue(all(-853<=x<0 and 0<=y<480 for x,y in pts))
            self.assertIn(pts[-1],pts[:-1])
        for text in ('não mova o cursor','mova meu mouse em qualquer direção','clique esquerdo',
                     'faça um quadrado com o cursor e clique','qual a direção?'):
            self.assertIsNone(direct_motion(text))

    def test_vision_stays_read_only(self):
        self.assertEqual(route()(self,'mova o mouse em qualquer direção',{})['status'],'ACTION_BLOCKED')

    def test_replay_rebinds_and_never_clicks(self):
        from own_cursor import replay_path
        self.teach()
        self.resize((-440,120,-360,140))
        self.assertEqual(self.send('repetir')['status'],'EFFECT_VERIFIED')
        gesture,demo=self.bridge._move_desktop_cursor.call_args.args
        self.assertEqual(gesture,'demonstration')
        self.assertEqual(replay_path([(-853,0,0,480)],demo),[(-470,111),(-440,115),(-400,130)])
        self.pattern.Invoke.assert_not_called()
        self.assertEqual(self.send('esquecer')['status'],'CLEARED')
        self.assertEqual(self.send('repetir')['status'],'TARGET_REQUIRED')

    def test_learned_button(self):
        self.teach()
        self.resize((-700,2,-660,22))
        self.bridge._move_desktop_cursor.return_value['own_cursor']['after']=(-680,12)
        self.assertEqual(self.send(self.confirm_text('clicar aprendido'))['status'],'INVOKE_SENT')
        self.pattern.Invoke.assert_called_once()

    def test_nonleft_demonstration(self):
        self.teach(2)
        self.assertEqual(self.send('clicar aprendido')['status'],'TARGET_REQUIRED')
        self.pattern.Invoke.assert_not_called()

    def test_single_use(self):
        self.assertEqual(self.send('localizar monitor 1 botão Pincel')['status'],'OBSERVED')
        confirm=self.confirm_text()
        self.assertEqual(self.send(confirm)['status'],'INVOKE_SENT')
        self.assertEqual(self.send(confirm)['status'],'EXPIRED')
        self.pattern.Invoke.assert_called_once()

    def test_changed_target(self):
        confirm=self.confirm_text()
        self.resize((-480,120,-390,180))
        self.assertEqual(self.send(confirm)['status'],'TARGET_CHANGED')
        self.pattern.Invoke.assert_not_called()

    def test_ambiguous_occluded_and_disabled(self):
        self.scan.return_value=[self.row,self.row]
        self.assertEqual(self.send('clicar monitor 1 botão Pincel')['status'],'TARGET_CHANGED')
        self.scan.return_value=[self.row]
        self.node.IsEnabled=False
        self.assertEqual(self.send('clicar monitor 1 botão Pincel')['status'],'TARGET_CHANGED')
        self.auto.ControlFromPoint=lambda *args:None
        self.assertEqual(self.send('clicar monitor 1 botão Pincel')['status'],'TARGET_CHANGED')
        self.pattern.Invoke.assert_not_called()

    def test_expiry_and_chat_isolation(self):
        confirm=self.confirm_text()
        self.bridge._active_workspace_chat='b'
        self.assertEqual(self.send(confirm)['status'],'EXPIRED')
        self.bridge._active_workspace_chat='a'
        with patch.object(self.motor.time,'monotonic',return_value=time.monotonic()+31):
            self.assertEqual(self.send(confirm)['status'],'EXPIRED')
        self.pattern.Invoke.assert_not_called()

    def test_revocation(self):
        confirm=self.confirm_text()
        self.token.set()
        self.assertEqual(self.send(confirm)['status'],'UNAVAILABLE')
        self.pattern.Invoke.assert_not_called()

    def test_numbered_memories(self):
        self.teach(1)
        self.teach(4)
        self.assertEqual(self.send('clicar aprendido')['status'],'TARGET_REQUIRED')
        self.assertEqual(self.send('clicar aprendido 1')['status'],'AUTHORIZATION_REQUIRED')
        self.assertEqual(self.send('repetir 3')['status'],'TARGET_REQUIRED')
        self.bridge._active_workspace_chat='b'
        self.assertEqual(self.send('repetir 1')['status'],'TARGET_REQUIRED')
        self.pattern.Invoke.assert_not_called()

    def test_route_before_observation(self):
        import re
        from own_cursor import direct_motion
        from unittest.mock import Mock
        tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
        node=next(n for n in ast.walk(tree) if isinstance(n,ast.If) and 'self._vision_chat(text, workspace_context)' in ast.unparse(n.body[0]) and isinstance(n.body[0],ast.Assign))
        code=compile(ast.Module(body=[node],type_ignores=[]),'bridge','exec')
        self.bridge._route_own_cursor=Mock(return_value={'status':'MOVED'})
        for text in ('mova o mouse em qualquer direção','faça um quadrado com o cursor'):
            scope=dict(self=self.bridge,text=text,workspace_context=None,surface=None,re=re,direct_motion=direct_motion)
            exec(code,scope)
            self.assertEqual(scope['result']['status'],'MOVED')
        self.assertEqual(self.bridge._route_own_cursor.call_count,2)

    def test_idle_timer_and_shape_execution(self):
        from unittest.mock import Mock
        import threading
        class Event:
            def __iadd__(self,fn):
                self.run=fn
                return self
        class Timer:
            def __init__(self):self.Tick=Event()
            def Start(self):
                self.running=True
                if self.Interval==16:
                    for _ in range(130):
                        if not self.running:break
                        self.Tick.run()
            def Stop(self):self.running=False
            def Dispose(self):pass
        rect=(-853,0,0,480)
        api=NS(MonitorFromPoint=lambda *a:1,GetMonitorInfo=lambda h:dict(Device='screen',Monitor=rect))
        controller=self.motor.DesktopOwnCursor(None)
        controller.marker=Mock()
        controller.marker.move.side_effect=lambda pt:pt
        controller._invoke=lambda fn:fn(NS(FormClosed=Event()))
        controller._topology=lambda:[dict(id='screen',rect=rect)]
        with patch.dict(sys.modules,{'win32api':api,'System.Windows.Forms':NS(Timer=Timer)}):
            result=controller.run('quadrado',None,(-425,240),threading.Event(),time.monotonic()+4)
            self.assertEqual(result['status'],'PATH_OBSERVED')
            self.assertIn((-535,130),result['trajectory'])
            timer=controller.idle_timer
            self.assertEqual(timer.Interval,8000)
            timer.Tick.run()
            controller.marker.dim.assert_called_once()
            controller.marker.hide.assert_not_called()
            self.assertEqual(timer.Interval,12000)
            timer.Tick.run()
            controller.marker.hide.assert_called_once()

    def test_uncertain_invoke_never_retried(self):
        confirm=self.confirm_text()
        self.pattern.Invoke.side_effect=OSError()
        result=self.send(confirm)
        self.assertTrue(result['dispatched'])
        self.assertFalse(result['goal_verified'])
        self.assertEqual(self.send(confirm)['status'],'EXPIRED')
        self.pattern.Invoke.assert_called_once()

    def learner(self):
        self.manager.preview=va.LivePreview(self.manager)
        self.manager.preview.session='camera'
        self.manager.preview.until=time.monotonic()+60
        self.learning=self.bridge._visual_mouse=self.motor.VisualMouseLearning(self.bridge,self.manager)
        self.now=time.monotonic()
        self.api=NS(GetCursorPos=lambda:self.pos,GetAsyncKeyState=lambda k:32768 if k==self.down else 0)
        self.pos=(-480,120)
        self.down=0
        self.base=bytes(576)

    def sample(self,x,down=0,grid=None):
        self.now+=.1
        self.pos=(x,120)
        self.down=down
        self.manager.preview.motor_sample=('camera',self.display,self.now,self.base if grid is None else grid)
        with patch.object(self.motor.time,'monotonic',return_value=self.now):
            self.learning.step(self.auto,self.api,self.now)

    def approach(self,start=-550):
        self.sample(start)
        self.sample(-510)
        self.sample(-480,1)

    def test_automatic_learning_and_replay(self):
        self.learner()
        self.approach()
        self.assertIsNone(self.learning.snapshot()['index'])
        changed=bytearray(self.base)
        changed[4*32+14]=60
        self.sample(-480,grid=changed)
        self.assertEqual(self.learning.snapshot()['changes'],1)
        self.approach(-540)
        self.sample(-480)
        self.assertEqual(self.learning.snapshot()['samples'],2)
        self.assertEqual(self.learning.snapshot()['changes'],1)
        self.pattern.Invoke.assert_not_called()
        self.bridge._move_desktop_cursor.assert_not_called()
        self.assertEqual(self.send('repetir')['status'],'EFFECT_VERIFIED')
        _,(_,_,offsets)=self.bridge._move_desktop_cursor.call_args.args
        self.assertEqual(offsets[0],(-65,0))
        self.assertEqual(self.send('clicar aprendido')['status'],'TARGET_REQUIRED')
        self.assertEqual(self.send('clicar aprendido 1')['status'],'AUTHORIZATION_REQUIRED')
        self.pattern.Invoke.assert_not_called()

    def test_automatic_forget_pause_and_switch(self):
        self.learner()
        self.approach()
        self.send('esquecer')
        self.sample(-480)
        self.assertIsNone(self.learning.snapshot()['index'])
        self.approach()
        self.bridge._active_workspace_chat='b'
        self.sample(-480)
        self.assertIsNone(self.learning.snapshot()['index'])
        self.approach()
        self.learning.configure('paused')
        self.sample(-480)
        self.assertEqual(self.learning.snapshot()['status'],'PAUSED')
        self.assertIsNone(self.learning.snapshot()['index'])

    def test_automatic_requires_fresh_matching_vision(self):
        self.learner()
        self.approach()
        self.assertIsNone(self.learning.source(self.now+1))
        self.manager.preview.stop()
        self.sample(-480)
        self.assertIsNone(self.learning.snapshot()['index'])
        self.manager.preview.session='camera'
        self.approach()
        self.manager.allow_capture=False
        self.sample(-480)
        self.assertIsNone(self.learning.snapshot()['index'])

    def test_automatic_never_learns_from_password_or_outside_monitor(self):
        self.learner()
        self.node.IsPassword=True
        self.approach()
        self.sample(-480)
        self.assertIsNone(self.learning.snapshot()['index'])
        self.node.IsPassword=False
        self.sample(-550)
        self.sample(20)
        self.sample(-480,1)
        self.sample(-480)
        self.assertIsNone(self.learning.snapshot()['index'])

    def test_background_visual_grid(self):
        from visual_continuity import ContinuousVision
        self.learner()
        self.manager.preview.stop()
        worker=self.manager._continuous_vision=ContinuousVision()
        self.addCleanup(worker.close)
        self.assertIsNone(self.learning.source(self.now))
        self.learning.mode='waves'
        self.assertIsNone(self.learning.source(self.now))
        worker.start(rect=(-853,0,0,480),capture=lambda rect:Image.new('RGB',(853,480),'white'),
                     valid=lambda:True,seconds=3,fps=5,authorized=True,monitor=1)
        deadline=time.monotonic()+1
        while worker.motor_sample is None and time.monotonic()<deadline:time.sleep(.01)
        context,at,grid=self.learning.source(time.monotonic())
        self.assertEqual(context[-1],self.display)
        self.assertEqual(grid,bytes([255])*576)
        self.assertNotIn('motor_sample',worker.snapshot())
        worker.stop()
        self.assertIsNone(self.learning.source(time.monotonic()))

    def test_automatic_without_authority_thread(self):
        from unittest.mock import Mock
        import threading
        self.learner()
        self.api.GetCursorPos=Mock(return_value=(-480,120))
        self.manager.preview.motor_sample=('camera',self.display,time.monotonic(),self.base)
        with patch.dict(sys.modules,{'win32api':self.api}):
            self.learning.configure()
            thread=self.learning.thread
            for _ in range(50):
                if self.api.GetCursorPos.called:break
                time.sleep(.01)
            self.learning.configure('paused')
            thread.join(1)
            self.assertTrue(self.api.GetCursorPos.called)
            self.assertFalse(thread.is_alive())
            self.pattern.Invoke.assert_not_called()
            self.bridge._move_desktop_cursor.assert_not_called()

    def test_learning_settings_trusted_shell(self):
        tree=ast.parse(Path(__file__).with_name('BRAINNET.py').read_text(encoding='utf-8-sig'))
        methods=[node for node in ast.walk(tree) if isinstance(node,ast.FunctionDef)
                 and node.name in ('_mouse_learning','vision_preview','get_genesis_status')]
        namespace={}
        exec(compile(ast.Module(body=methods,type_ignores=[]),'bridge','exec'),namespace)
        for name,method in namespace.items():
            if name!='__builtins__':setattr(self.bridge,name,method.__get__(self.bridge))
        self.bridge._kernel.visual_attention=self.manager
        self.bridge._preview_origin='http://127.0.0.1:5197'
        self.bridge._window=NS(get_current_url=lambda:'https://example.org')
        api=self.bridge.vision_preview
        self.assertEqual(api('mouse_mode',display='waves',authorized=True)['status'],'DENIED')
        self.bridge._window.get_current_url=lambda:self.bridge._preview_origin
        self.assertEqual(api('mouse_mode',display='waves')['status'],'DENIED')
        self.assertEqual(api('mouse_mode',display='paused',authorized=True)['status'],'PAUSED')
        self.assertEqual(self.bridge.get_genesis_status()['mouse']['mode'],'paused')

    def test_automatic_preserves_manual_examples(self):
        self.learner()
        for _ in range(8):self.teach()
        self.approach()
        self.sample(-480)
        self.assertEqual(self.learning.snapshot()['status'],'FULL')
        self.assertEqual(self.send('repetir 1')['status'],'EFFECT_VERIFIED')

    def menu(self):
        self.node.Name=self.row['name']='Menu'
        self.expansion=NS(ExpandCollapseState=0)
        self.node.GetExpandCollapsePattern=lambda:self.expansion

    def test_focus_in_other_monitor_is_not_success(self):
        self.node.Name=self.row['name']='Pesquisar'
        self.auto.GetFocusedControl=lambda:self.node
        edit=NS(GetRuntimeId=lambda:(2,42),NativeWindowHandle=101,ProcessId=63,
                ControlTypeName='EditControl',HasKeyboardFocus=True,IsPassword=False,
                BoundingRectangle=NS(left=20,right=90,top=40,bottom=70),IsOffscreen=False,Name='Pesquisar')
        def invoke(waitTime):
            self.auto.GetFocusedControl=lambda:edit
            return True
        self.pattern.Invoke.side_effect=invoke
        confirm=self.confirm_text('planejar monitor 1 pesquisa')
        with patch.object(self.motor.time,'sleep'):
            answer=self.send(confirm)
        self.assertFalse(answer['goal_verified'])
        self.pattern.Invoke.assert_called_once()

    def test_replan_on_moved_target_needs_new_authorization(self):
        self.menu()
        confirm=self.confirm_text('planejar monitor 1 menu')
        self.resize((-400,100,-360,140))
        answer=self.send(confirm)
        self.assertIn('(-380, 120)',answer['replan'])
        self.assertEqual(self.send(confirm)['status'],'EXPIRED')
        self.pattern.Invoke.assert_not_called()

    def test_no_cross_monitor_tracking_or_duplicate_identity(self):
        self.learner()
        self.sample(-480)
        worker=self.learning
        self.scan.return_value.append(dict(self.row,rect=(-400,100,-360,140)))
        with patch.object(self.motor.time,'monotonic',return_value=self.now):
            worker.tracking=worker.source(self.now)[0]
            worker.refresh_scene(worker.tracking)
            self.assertFalse(worker.scene['tracks'])
            self.assertIsNone(worker.describe_state('a',dict(self.display,number=2)))
            self.learning.configure('paused')
            self.assertIsNone(worker.scene)

    def test_goal_effect_survives_provider_disconnect(self):
        self.menu()
        confirm=self.confirm_text('planejar monitor 1 menu')
        def invoke(waitTime):
            self.expansion.ExpandCollapseState=1
            raise OSError('lost acknowledgement')
        self.pattern.Invoke.side_effect=invoke
        answer=self.send(confirm)
        self.assertTrue(answer['goal_verified'])
        self.assertTrue(self.bridge._mouse_sessions['a']['interactions'][-1]['transport_failed'])
        self.pattern.Invoke.assert_called_once()

    def test_static_gui_throttled_and_refreshed(self):
        self.learner()
        self.sample(-480)
        worker=self.learning
        worker.tracking=worker.source(self.now)[0]
        for jump in (0,.9,.9,.9):
            self.now+=jump
            worker.manager.preview.motor_sample=('camera',self.display,self.now,self.base)
            with patch.object(self.motor.time,'monotonic',return_value=self.now):
                worker.refresh_scene(worker.tracking)
        self.assertEqual(self.scan.call_count,2)

    def test_goal_menu_verified_without_transport_ack(self):
        self.menu()
        confirm=self.confirm_text('planejar monitor 1 menu')
        def invoke(waitTime):
            self.expansion.ExpandCollapseState=1
            return None
        self.pattern.Invoke.side_effect=invoke
        answer=self.send(confirm)
        self.assertTrue(answer['goal_verified'],answer)
        self.assertEqual(self.send(confirm)['status'],'EXPIRED')
        self.pattern.Invoke.assert_called_once()

    def test_goal_menu_not_toggled_if_already_open(self):
        self.menu()
        confirm=self.confirm_text('planejar monitor 1 menu')
        self.expansion.ExpandCollapseState=1
        self.assertEqual(self.send(confirm)['status'],'ALREADY_SATISFIED')
        self.assertEqual(self.send('planejar monitor 1 menu')['status'],'ALREADY_SATISFIED')
        self.pattern.Invoke.assert_not_called()

    def test_goal_fails_closed_on_duplicate_or_movement(self):
        self.menu()
        confirm=self.confirm_text('planejar monitor 1 menu')
        self.scan.return_value.append(dict(self.row,runtime_id=(9,)))
        self.assertEqual(self.send(confirm)['status'],'TARGET_CHANGED')
        self.assertEqual(self.send('planejar monitor 1 menu')['status'],'TARGET_REQUIRED')
        self.scan.return_value.pop()
        confirm=self.confirm_text('planejar monitor 1 menu')
        self.resize((-400,100,-360,140))
        self.assertEqual(self.send(confirm)['status'],'TARGET_CHANGED')
        self.pattern.Invoke.assert_not_called()

    def test_replan_never_dispatches_again(self):
        self.menu()
        confirm=self.confirm_text('planejar monitor 1 menu')
        with patch.object(self.motor.time,'sleep'):
            answer=self.send(confirm)
        self.assertFalse(answer['goal_verified'])
        self.assertIn('sem efeito',answer['replan'])
        self.assertEqual(self.send('planejar monitor 1 menu')['status'],'REPLAN_REQUIRED')
        self.pattern.Invoke.assert_called_once()

    def test_search_plan_requires_focus_transition(self):
        self.node.Name=self.row['name']='Pesquisar'
        self.auto.GetFocusedControl=lambda:self.node
        edit=NS(GetRuntimeId=lambda:(2,42),NativeWindowHandle=101,ProcessId=63,
                ControlTypeName='EditControl',HasKeyboardFocus=True,IsPassword=False,
                BoundingRectangle=self.node.BoundingRectangle,IsOffscreen=False,Name='Pesquisar')
        def invoke(waitTime):
            self.auto.GetFocusedControl=lambda:edit
            return True
        self.pattern.Invoke.side_effect=invoke
        confirm=self.confirm_text('planejar monitor 1 pesquisa')
        self.assertEqual(self.send(confirm)['effect'],'search_focused')
        self.assertEqual(self.send('planejar monitor 1 pesquisa')['status'],'ALREADY_SATISFIED')
        self.pattern.Invoke.assert_called_once()

    def test_tracking_session_window_and_privacy(self):
        self.learner()
        self.sample(-480)
        worker=self.learning
        worker.tracking=worker.source(self.now)[0]
        def refresh():
            with patch.object(self.motor.time,'monotonic',return_value=self.now):
                worker.refresh_scene(worker.tracking)
                return self.send('estado')['reply']
        self.scan.return_value.append(dict(self.row,is_password=True,runtime_id=(2,),name='secreto'))
        first=refresh()
        self.assertIn('1 novos',first)
        self.assertNotIn('secreto',first)
        self.assertNotIn('Pincel',first)
        self.resize((-400,100,-360,140))
        self.sample(-480,grid=bytes([19])*576)
        self.assertIn('1 deslocados',refresh())
        self.window=(101,63,999.,'paint.exe','Documento')
        self.assertEqual(self.send('estado')['status'],'UNAVAILABLE')
        self.sample(-480,grid=bytes([20])*576)
        self.assertIn('1 novos',refresh())
        self.scan.return_value=[]
        self.sample(-480,grid=bytes([21])*576)
        self.assertIn('1 ausentes',refresh())
        self.bridge._active_workspace_chat='b'
        self.assertEqual(self.send('estado')['status'],'UNAVAILABLE')
        self.pattern.Invoke.assert_not_called()

    def test_stopped_tracking_discards_inflight_scan(self):
        self.learner()
        self.sample(-480)
        worker=self.learning
        worker.tracking=worker.source(self.now)[0]
        def cancel(*args,**kwargs):
            worker.stop_tracking()
            return [self.row]
        self.scan.side_effect=cancel
        worker.refresh_scene(worker.tracking)
        self.assertIsNone(worker.scene)

    def test_tracking_worker_stops_with_command(self):
        self.learner()
        self.manager.preview.motor_sample=('camera',self.display,time.monotonic(),self.base)
        self.assertEqual(self.send('acompanhar')['status'],'STARTED')
        try:
            for _ in range(60):
                if self.learning.scene:break
                time.sleep(.01)
            self.assertEqual(self.send('estado')['status'],'OBSERVED')
        finally:
            thread=self.learning.observer
            self.send('parar acompanhamento')
            if thread:thread.join(2)
        self.assertIsNone(self.learning.scene)
        self.assertIsNone(self.learning.observer)
        self.pattern.Invoke.assert_not_called()

    def test_appearance_and_model_conflict_suspend_plan(self):
        self.menu()
        self.learner()
        memory=self.hmem()
        a,b=self.icons()
        for _ in range(5):
            memory.ui_review('a',a,'menu_expanded',1)
            memory.ui_review('a',b,'search_focused',2)
        self.assertEqual(memory.ui_forecast('a',a),'menu_expanded')
        self.assertIsNone(memory.ui_forecast('b',a))
        self.sample(-480)
        worker=self.learning
        worker.tracking=worker.source(self.now)[0]
        frame=Image.new('L',(853,480),255)
        for i,icon in enumerate((a,b)):
            frame.paste(icon,(353,100))
            self.sample(-480,grid=bytes([i+1])*576)
            with patch.object(self.motor,'_motor_frame',return_value=frame),patch.object(self.motor.time,'monotonic',return_value=self.now):
                worker.refresh_scene(worker.tracking)
                if i:
                    self.assertIn('1 mudanças visuais',self.send('estado')['reply'])
                    self.assertEqual(self.send('planejar monitor 1 menu')['status'],'REPLAN_REQUIRED')
        self.pattern.Invoke.assert_not_called()

    def test_transfer_needs_two_reviewed_demonstrations(self):
        button,_=self.motor._button_at(self.auto,self.display,(-480,120))
        e=dict(action='left',window=self.window,target=button[1:],reviewed=True,observed=time.monotonic(),
               outcome='menu_expanded',before=bytes(9))
        state={'interactions':[e]}
        self.assertEqual(self.motor._prediction(state,button,'invoke',bytes(9)),'unknown')
        state['interactions'].append(dict(e))
        self.assertEqual(self.motor._prediction(state,button,'invoke',bytes(9)),'menu_expanded')
        self.assertEqual(self.motor._prediction(state,button,'invoke',bytes([80])*9),'unknown')
        self.pattern.Invoke.assert_not_called()

    def test_verified_menu_marker(self):
        from unittest.mock import Mock
        self.menu()
        marker=self.bridge._desktop_own_cursor=Mock()
        marker._invoke.side_effect=lambda cb:cb(None)
        def invoke(waitTime):
            marker.stop_idle.assert_called_once()
            marker.schedule_idle.assert_not_called()
            self.expansion.ExpandCollapseState=1
            return True
        self.pattern.Invoke.side_effect=invoke
        r=self.send(self.confirm_text('clicar monitor 1 botão Menu'))
        self.assertEqual(r['effect'],'menu_expanded')
        self.assertTrue(r['goal_verified'])
        marker.schedule_idle.assert_called_once()
        self.assertIn('BrainNet · ativação',self.send('histórico')['reply'])

    def test_already_open_is_not_an_effect(self):
        self.menu()
        self.expansion.ExpandCollapseState=1
        r=self.send(self.confirm_text('clicar monitor 1 botão Menu'))
        self.assertFalse(r['goal_verified'])
        self.pattern.Invoke.assert_called_once()

    def test_search_must_have_new_focus(self):
        self.node.Name=self.row['name']='Pesquisar'
        self.auto.GetFocusedControl=lambda:self.node
        edit=NS(GetRuntimeId=lambda:(2,42),NativeWindowHandle=101,ProcessId=63,
                ControlTypeName='EditControl',HasKeyboardFocus=True,IsPassword=False,
                BoundingRectangle=self.node.BoundingRectangle,IsOffscreen=False,Name='Pesquisar')
        def invoke(waitTime):
            self.auto.GetFocusedControl=lambda:edit
            return True
        self.pattern.Invoke.side_effect=invoke
        r=self.send(self.confirm_text('clicar monitor 1 botão Pesquisar'))
        self.assertEqual(r['effect'],'search_focused')
        self.pattern.Invoke.reset_mock()
        r=self.send(self.confirm_text('clicar monitor 1 botão Pesquisar'))
        self.assertFalse(r['goal_verified'])

    def test_cancel_before_invoke_on_cursor_miss(self):
        self.bridge._move_desktop_cursor.return_value={'status':'GOAL_UNVERIFIED'}
        self.assertFalse(self.send(self.confirm_text())['dispatched'])
        self.pattern.Invoke.assert_not_called()

    def test_hover_is_not_press(self):
        self.learner()
        for x in (-550,-480,-480,-480,-540):self.sample(x)
        events=self.bridge._mouse_sessions['a']['interactions']
        self.assertEqual([e['event'] for e in events],['hover'])
        self.assertFalse(events[0]['effect'])
        self.assertIsNone(self.learning.snapshot()['index'])

    def hmem(self):
        from hmem_engine import HMemEngine
        import tempfile
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        memory=HMemEngine(None,str(Path(folder.name)/'ui.db'))
        self.addCleanup(memory._conn.close)
        self.bridge._kernel._kiwix_hmem=memory
        self.bridge._get_kiwix_hmem=lambda:memory
        return memory

    def test_visual_effect_teaches_one_prototype(self):
        from PIL import ImageDraw
        self.menu()
        self.learner()
        memory=self.hmem()
        im=Image.new('RGB',(853,480),'white')
        for y in (108,117,126):ImageDraw.Draw(im).rectangle((360,y,385,y+3),fill='black')
        stream=io.BytesIO()
        im.save(stream,'JPEG')
        p=self.manager.preview
        p.latest={'seq':3}
        p._images[3]=base64.b64encode(stream.getvalue())
        for x in (-550,-480,-480,-480):self.sample(x)
        self.sample(-480,1)
        self.expansion.ExpandCollapseState=1
        self.sample(-480,grid=bytes([92])*576)
        e=self.bridge._mouse_sessions['a']['interactions'][-1]
        self.assertEqual((e['actor'],e['event'],e['key'],e['demo']),('human','press',1,1))
        self.assertNotEqual(e['before'],e['after'])
        self.assertTrue(e['learned'])
        self.assertEqual(e['effect'],'menu_expanded')
        crop=im.crop((353,100,393,140))
        self.assertEqual(memory.ui_recall('a',crop)[0][0],'menu_expanded')
        self.bridge._kernel.visual_attention=self.manager
        self.manager.mouse_learner=self.learning
        report=va._symbol_report(self.bridge._kernel,im,self.display,(0,0,1,1),self.window,lambda:None)
        self.assertIn('Semelhança na H-MEM · expansão de menu',report)
        self.assertFalse(memory.ui_recall('b',crop))
        self.assertFalse(memory.ui_learn('a',crop,'changed'))
        self.assertTrue(memory.ui_learn('a',crop,'search_focused'))
        self.assertEqual(len(memory._ui_memory['a']['confusions']),1)
        self.send('esquecer')
        self.assertFalse(memory.ui_recall('a',crop))

    def test_hover_effect_blocks_attribution(self):
        self.menu()
        self.learner()
        for x in (-550,-480,-480,-480):self.sample(x)
        self.expansion.ExpandCollapseState=1
        self.sample(-540)
        self.expansion.ExpandCollapseState=0
        for x in (-480,-480,-480):self.sample(x)
        self.sample(-480,1)
        self.expansion.ExpandCollapseState=1
        with patch.object(self.motor,'_button_crop',return_value=Image.new('L',(20,20))):
            self.sample(-480)
        hover,click=self.bridge._mouse_sessions['a']['interactions']
        self.assertEqual(hover['outcome'],'menu_expanded')
        self.assertEqual(click['controls'],(hover['id'],))
        self.assertTrue(click['confounded'])
        self.assertNotIn('outcome',click)
        self.assertIn('também ocorreu sem clique',self.send('historico')['reply'])

    def test_control_review_and_temporal_order(self):
        self.menu()
        self.learner()
        memory=self.hmem()
        crop=self.icons()[0]
        target=(self.window,(1,22),self.row['rect'])
        with patch.object(self.motor,'_button_crop',return_value=crop):
            for x in [-550]+[-480]*11+[-540]:self.sample(x)
            with patch.object(self.motor.time,'monotonic',return_value=self.now):
                memory.ui_propose('a',target,crop,crop)
            for x in (-480,-480,-480):self.sample(x)
            self.sample(-480,1)
            self.expansion.ExpandCollapseState=1
            self.sample(-480)
        hover,click=self.bridge._mouse_sessions['a']['interactions']
        self.assertTrue(click['reviewed'])
        self.assertLess(hover['observed'],click['started'])
        self.assertLess(click['started'],click['observed'])
        self.assertEqual(len(memory._ui_memory['a']['examples']['menu_expanded']),2)
        self.assertEqual(click['prediction'],'menu_expanded')

    @staticmethod
    def icons():
        from PIL import ImageDraw
        a,b=[Image.new('L',(40,40),255) for _ in range(2)]
        for y in (8,18,28):ImageDraw.Draw(a).rectangle((5,y,34,y+3),fill=0)
        d=ImageDraw.Draw(b)
        d.ellipse((5,5,27,27),outline=0,width=3)
        d.line((24,24,35,35),fill=0,width=4)
        return a,b

    def test_student_review_and_policy(self):
        mem=self.hmem()
        a,b=self.icons()
        mem.ui_propose('a','other',a,a)
        self.assertIsNone(mem.ui_student('a',a))
        self.assertFalse(mem.ui_review('a',a,'pixels_changed','here'))
        for _ in range(6):
            for crop,effect in ((a,'menu_expanded'),(b,'search_focused')):
                mem.ui_review('a',crop,effect,'here')
        self.assertEqual(len(mem._ui_memory['a']['examples']['menu_expanded']),6)
        self.assertEqual(mem.ui_student('a',a),'menu_expanded')
        self.assertEqual(mem.ui_student('a',b),'search_focused')
        self.assertIsNone(mem.ui_student('b',a))
        self.assertEqual(mem.ui_policy('a'),'student')
        mem.forget_ui('a')
        self.assertIsNone(mem.ui_student('a',a))

    def test_teacher_pairing_and_uncertain_button(self):
        self.learner()
        mem=self.hmem()
        kernel=self.bridge._kernel
        kernel.visual_attention=self.manager
        self.manager.mouse_learner=self.learning
        im=Image.new('L',(853,480),255)
        a,b=self.icons()
        im.paste(a,(353,100))
        box=(354/853,101/480,392/853,139/480)
        route={}
        va._symbol_report(kernel,im,self.display,(0,0,1,1),self.window,lambda:None,[box],routing=route)
        self.assertFalse(route['resolved'])
        memory,_,scope,target,control,icon=route['proposals'][0]
        memory.ui_propose(scope,target,control,icon)
        self.assertNotIn('examples',mem._ui_memory['a'])
        for _ in range(6):
            mem.ui_review('a',a,'menu_expanded',target)
            mem.ui_review('a',b,'search_focused',target)
        route={}
        answer=va._symbol_report(kernel,im,self.display,(0,0,1,1),self.window,lambda:None,routing=route)
        self.assertIn('Hipótese do aluno local',answer)
        self.assertTrue(route['resolved'])
        self.scan.return_value=[self.row,dict(self.row,runtime_id=(2,55))]
        route={}
        va._symbol_report(kernel,im,self.display,(0,0,1,1),self.window,lambda:None,[box],routing=route)
        self.assertNotIn('proposals',route)

    def test_no_uia_requires_agreement_on_selected_crop(self):
        self.learner()
        mem=self.hmem()
        kernel=self.bridge._kernel
        kernel.visual_attention=self.manager
        self.manager.mouse_learner=self.learning
        a,b=self.icons()
        for _ in range(6):
            for im,label in ((a,'menu_expanded'),(b,'search_focused')):
                mem.ui_review('a',im,label,1)
                mem.ui_learn('a',im,label)
        for selected in (False,True):
            route={'regional':selected}
            va._symbol_report(kernel,a,self.display,(0,0,.05,.1),None,lambda:None,routing=route)
            self.assertEqual(route['resolved'],selected)
        mem.ui_learn('a',a,'search_focused')
        with patch.object(type(mem),'ui_recall',return_value=(('search_focused',.9),)):
            route={'regional':True}
            va._symbol_report(kernel,a,self.display,(0,0,.05,.1),None,lambda:None,routing=route)
            self.assertFalse(route['resolved'])

    def test_student_translation_and_unseen_shapes(self):
        from PIL import ImageDraw,ImageOps
        memory=self.hmem()
        def draw(w,x,y):
            a,b=[Image.new('L',(40,40),255) for _ in range(2)]
            for j in (8,18,28):
                ImageDraw.Draw(a).rectangle((5+x,j+y,34+x,j+y+w),fill=0)
            d=ImageDraw.Draw(b)
            d.ellipse((5+x,5+y,27+x,27+y),outline=0,width=w)
            d.line((24+x,24+y,35+x,35+y),fill=0,width=w+1)
            return a,b
        labels=('menu_expanded','search_focused')
        for w in (2,3,4):
            for im,label in zip(draw(w,0,0),labels):
                memory.ui_review('a',im,label,1)
                memory.ui_learn('a',im,label)
        for x in (-2,-1,1,2):
            for y in (-2,-1,1,2):
                for w in (2,3,4):
                    for im,label in zip(draw(w,x,y),labels):
                        for sample in (im,ImageOps.invert(im)):
                            self.assertEqual(memory.ui_student('a',sample),label)
        panel=PaintObservation().icon_panel()
        for x,label in ((42,'menu_expanded'),(305,'search_focused')):
            self.assertEqual(memory.ui_student('a',panel.crop((x-27,38,x+27,92))),label)
        for x in (132,210,410,508,610,706):
            self.assertIsNone(memory.ui_student('a',panel.crop((x-27,38,x+27,92))))

    def test_hover_opens_and_closes_before_exit(self):
        self.menu()
        self.learner()
        for x in (-550,-480,-480,-480):self.sample(x)
        self.expansion.ExpandCollapseState=1
        self.sample(-480)
        self.expansion.ExpandCollapseState=0
        for _ in range(7):self.sample(-480)
        self.sample(-540)
        for _ in range(3):self.sample(-480)
        self.sample(-480,1)
        self.expansion.ExpandCollapseState=1
        self.sample(-480)
        hover,press=self.bridge._mouse_sessions['a']['interactions']
        self.assertEqual(hover['outcome'],'menu_expanded')
        self.assertTrue(press['confounded'])
        self.assertNotIn('learned',press)

    def test_other_window_during_press_discards_episode(self):
        self.learner()
        self.approach()
        self.window=(101,63,101.,'paint.exe','Documento')
        self.sample(-480)
        self.assertIsNone(self.learning.snapshot()['index'])
        self.assertFalse(getattr(self.bridge,'_mouse_sessions',{}))

    def test_mouse_chord_is_not_a_single_click(self):
        self.learner()
        self.approach()
        self.sample(-480,2)
        self.sample(-480)
        self.assertIsNone(self.learning.snapshot()['index'])

    def test_invalid_timing_never_updates_memory(self):
        self.learner()
        memory=self.hmem()
        button,_=self.motor._button_at(self.auto,self.display,(-480,120))
        for end in (1.,2.,5.1,float('nan')):
            state={}
            event=self.motor._episode(state,'human','press',button,(),1,None,None,effect='menu_expanded')
            self.motor._attribute(state,event,'left',2.,end)
            self.motor._learn_effect(self.bridge,'a',event,self.icons()[0])
        self.assertFalse(memory._ui_memory)

    def test_policy_needs_both_classes_and_recent_evidence(self):
        mem=self.hmem()
        a,b=self.icons()
        for _ in range(8):
            mem.ui_review('a',a,'menu_expanded',1)
            mem.ui_learn('a',a,'menu_expanded')
        self.assertIsNone(mem.ui_policy('a'))
        for _ in range(6):
            mem.ui_review('a',b,'search_focused',2)
            mem.ui_review('a',a,'menu_expanded',1)
        self.assertEqual(mem.ui_policy('a'),'student')
        mem.ui_review('a',b,'menu_expanded',2)
        self.assertIsNone(mem.ui_policy('a'))

    def test_zoom_cannot_use_search_shortcut(self):
        self.learner()
        memory=self.hmem()
        kernel=self.bridge._kernel
        kernel.visual_attention=self.manager
        self.manager.mouse_learner=self.learning
        patch_image=PaintObservation().icon_panel().crop((383,38,437,92))
        with patch.object(type(memory),'ui_policy',return_value='student'), \
             patch.object(type(memory),'ui_student',return_value='search_focused'), \
             patch.object(type(memory),'ui_recall',return_value=(('search_focused',.98),)):
            route={'regional':True}
            answer=va._symbol_report(kernel,patch_image,self.display,(0,0,.05,.1),None,
                                     lambda:None,routing=route)
            self.assertIn('zoom',answer)
            self.assertFalse(route['resolved'])
            self.assertNotIn('foco em pesquisa',answer)

    def test_lists_and_layers_are_not_menu_examples(self):
        from PIL import ImageDraw,ImageOps
        from visual_shape_candidates import symbol_candidates
        mem=self.hmem()
        a,b=self.icons()
        for _ in range(4):
            mem.ui_review('a',a,'menu_expanded',1)
            mem.ui_review('a',b,'search_focused',2)
        for kind in ('list','layers'):
            im=Image.new('L',(40,40),255)
            d=ImageDraw.Draw(im)
            for y in (6,17,28):
                if kind=='list':
                    d.rectangle((4,y,8,y+4),fill=0)
                    d.rectangle((12,y,35,y+4),fill=0)
                else:
                    d.polygon([(5,y+5),(10,y),(35,y),(30,y+5)],fill=0)
            for sample in (im,ImageOps.mirror(im),ImageOps.invert(im)):
                self.assertIsNone(mem.ui_student('a',sample))
                self.assertFalse({'barras','pontos_v'} & {row['kind'] for row in symbol_candidates(sample)})

    def test_student_recognizes_resized_jpeg_and_rejects_zoom(self):
        from PIL import ImageDraw,ImageOps
        memory=self.hmem()
        a,b=self.icons()
        for _ in range(4):
            memory.ui_review('a',a,'menu_expanded',1)
            memory.ui_review('a',b,'search_focused',2)
        zoom=b.copy()
        ImageDraw.Draw(zoom).line((10,16,22,16),fill=0,width=3)
        for im,expected in ((a,'menu_expanded'),(b,'search_focused'),(zoom,None)):
            for n in (32,48,64):
                for sample in (im,ImageOps.invert(im)):
                    stream=io.BytesIO()
                    sample.resize((n,n),Image.Resampling.LANCZOS).save(stream,'JPEG',quality=70)
                    with Image.open(stream) as decoded:
                        self.assertEqual(memory.ui_student('a',decoded),expected,(n,expected))

    def test_persistence_in_fresh_process_then_forget(self):
        import subprocess
        mem=self.hmem()
        a,b=self.icons()
        self.assertEqual(self.send('persistir')['status'],'UPDATED')
        for _ in range(5):
            mem.ui_review('a',a,'menu_expanded',('sensitive title',1))
            mem.ui_review('a',b,'search_focused',('sensitive title',2))
        def restart():
            code="""import sys
from hmem_engine import HMemEngine
from test_selected_vision import CursorLearning
m=HMemEngine(None,sys.argv[1])
a,b=CursorLearning.icons()
print(m.ui_student('a',a),m.ui_student('a',b),m.ui_student('other',a),m.ui_policy('a'))
m._conn.close()
"""
            return subprocess.check_output([sys.executable,'-c',code,mem.db_path],
                     cwd=Path(__file__).parent,text=True,timeout=30).strip()
        self.assertEqual(restart(),'menu_expanded search_focused None None')
        self.assertNotIn(b'sensitive title',Path(mem.db_path).read_bytes())
        self.send('esquecer')
        self.assertEqual(restart(),'None None None None')

    def test_memory_default_temporary_and_corrupt_data(self):
        mem=self.hmem()
        a,b=self.icons()
        for _ in range(4):
            mem.ui_review('a',a,'menu_expanded',1)
            mem.ui_review('a',b,'search_focused',2)
        def count():return mem._conn.execute('SELECT count(*) FROM ui_student_v1').fetchone()[0]
        self.assertEqual(count(),0)
        self.send('persistir')
        self.assertEqual(count(),1)
        self.send('temporário')
        self.assertEqual(count(),0)
        self.assertEqual(mem.ui_student('a',a),'menu_expanded')
        self.send('persistir')
        mem._conn.execute("UPDATE ui_student_v1 SET weights=x'01'")
        mem._ui_memory.clear()
        self.assertIsNone(mem.ui_student('a',a))

    def test_restored_hypothesis_needs_new_verification(self):
        self.learner()
        kernel=self.bridge._kernel
        kernel.visual_attention=self.manager
        self.manager.mouse_learner=self.learning
        memory=self.hmem()
        self.send('persistir')
        a,b=self.icons()
        for _ in range(5):
            memory.ui_review('a',a,'menu_expanded',1)
            memory.ui_review('a',b,'search_focused',2)
        memory._ui_memory.clear()
        kernel._kiwix_hmem=None
        route={'regional':True}
        answer=va._symbol_report(kernel,a,self.display,(0,0,.05,.1),None,lambda:None,routing=route)
        self.assertIn('sem confirmação',answer)
        self.assertFalse(route['resolved'])
        self.pattern.Invoke.assert_not_called()

    def test_stale_writer_cannot_restore_forgotten_student(self):
        memory=self.hmem()
        memory.ui_persist('a',True)
        old=type(memory)(None,memory.db_path)
        self.addCleanup(old._conn.close)
        a,b=self.icons()
        old.ui_review('a',a,'menu_expanded',1)
        memory.forget_ui('a')
        old.ui_review('a',b,'search_focused',2)
        self.assertEqual(memory._conn.execute('SELECT count(*) FROM ui_student_v1').fetchone()[0],0)

    def test_atomic_checkpoint_rejects_concurrent_reenrollment(self):
        mem=self.hmem()
        mem.ui_persist('a',True)
        prior=mem._ui_bank('a')
        peer=type(mem)(None,mem.db_path)
        self.addCleanup(peer._conn.close)
        peer.forget_ui('a')
        peer.ui_persist('a',True)
        self.assertFalse(mem._save_student('a',prior))
        self.assertEqual(mem._ui_bank('a')['revision'],peer._ui_bank('a')['revision'])

    def test_late_review_does_not_overwrite_newer_checkpoint(self):
        memory=self.hmem()
        memory.ui_persist('a',True)
        old=type(memory)(None,memory.db_path)
        self.addCleanup(old._conn.close)
        a,b=self.icons()
        old.ui_student('a',a)
        for _ in range(4):
            memory.ui_review('a',a,'menu_expanded',1)
            memory.ui_review('a',b,'search_focused',2)
        old.ui_review('a',a,'menu_expanded',1)
        memory._ui_memory.clear()
        self.assertEqual(memory.ui_student('a',b),'search_focused')

    def test_contrastive_ambiguity_disables_student(self):
        mem=self.hmem()
        a,b=self.icons()
        for _ in range(4):
            mem.ui_review('a',a,'menu_expanded',1)
            mem.ui_review('a',b,'search_focused',2)
        self.assertEqual(mem.ui_student('a',a),'menu_expanded')
        mem.ui_review('a',a,'search_focused',3)
        self.assertIsNone(mem.ui_student('a',a))

    def test_move_reuses_prediction_not_permission_and_corrects_failure(self):
        button,_=self.motor._button_at(self.auto,self.display,(-480,120))
        scene=bytes(9)
        row=dict(window=self.window,target=button[1:],action='left',observed=time.monotonic(),
                 before=scene,reviewed=True,outcome='menu_expanded')
        state={'interactions':[row]*4}
        moved=(*button[:-1],(-400,100,-360,140))
        predict=self.motor._prediction
        self.assertEqual(predict(state,moved,'left',scene),'menu_expanded')
        self.assertEqual(predict(state,moved,'left',None),'unknown')
        self.assertEqual(predict(state,moved,'left',bytes([80])*9),'unknown')
        state['interactions']+=[dict(row,outcome='unchanged',reviewed=False)]*2
        self.assertEqual(predict(state,moved,'left',scene),'unchanged')
        self.pattern.Invoke.assert_not_called()

    def test_failure_transition_same_screen(self):
        self.menu()
        self.learner()
        for x in (-550,-480,-480,-480):self.sample(x)
        self.sample(-480,1)
        for _ in range(8):self.sample(-480)
        state=self.bridge._mouse_sessions['a']
        event=state['interactions'][-1]
        self.assertEqual(event['outcome'],'unchanged')
        button=(self.window,*event['target'])
        predict=self.motor._prediction
        self.assertEqual(predict(state,button,'left'),'unchanged')
        self.assertEqual(predict(state,button,'invoke'),'menu_expanded')
        self.assertEqual(predict(state,button,'right'),'unknown')
        other=(self.window,(1,23),'find','Pesquisar',(-450,100,-410,140))
        self.assertEqual(predict(state,other,'left'),'search_focused')
        self.assertEqual(predict(state,button,'left',bytes([120])*9),'menu_expanded')

    def test_change_before_press_is_not_evidence(self):
        self.menu()
        self.learner()
        for x in (-550,-480,-480,-480):self.sample(x)
        self.expansion.ExpandCollapseState=1
        self.sample(-480,1)
        self.sample(-480)
        self.assertIsNone(self.bridge._mouse_sessions['a']['interactions'][-1]['effect'])

    def test_delayed_menu_effect(self):
        self.menu()
        self.learner()
        for x in (-550,-480,-480,-480):self.sample(x)
        self.sample(-480,1)
        self.sample(-480)
        self.assertIsNotNone(self.learning.pending)
        self.expansion.ExpandCollapseState=1
        self.sample(-480)
        self.assertEqual(self.bridge._mouse_sessions['a']['interactions'][-1]['effect'],'menu_expanded')

    def test_pixel_change_alone_cannot_teach(self):
        self.menu()
        self.learner()
        memory=self.hmem()
        self.approach()
        self.sample(-480,grid=bytes([50])*576)
        self.assertFalse(memory._ui_memory)
        self.assertIn('sem efeito confirmado',self.send('historico')['reply'])

    def test_context_from_crop_and_registered_neighbour(self):
        from ui_world_model import interpret_ui_world
        from PIL import ImageDraw
        im=Image.new('RGB',(200,100),'white')
        for x in [10,23,36]:ImageDraw.Draw(im).ellipse((x,14,x+6,20),fill='black')
        def interpret(registration):
            result=interpret_ui_world(app={'pid':12,'hwnd':22},frame={'window_rect':(0,0,200,100),
                'registration_id':'x'},image=im,uia=[dict(control_type='ButtonControl',rect=(0,0,50,32))],
                ocr=[dict(name='Responder',role='text',registration_id=registration,
                          coordinate_space='screen_physical',bbox=(51,4,105,26))])
            self.assertFalse(result['action_authorized'])
            return result['functional_context'][0]['hypotheses']
        self.assertEqual(interpret('x')[:2],('message_options','window_menu'))
        self.assertEqual(interpret('old')[0],'window_menu')
