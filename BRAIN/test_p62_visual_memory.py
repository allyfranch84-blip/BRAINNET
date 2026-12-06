"""Reserved synthetic scenes. Expected relations stay outside the learner."""
import json
from pathlib import Path
import subprocess
import sys
from time import perf_counter, process_time

import pytest
from fundamental_concepts import teach
from hmem_engine import HMemEngine
from hyperdimensional import FHRRHyperdimensionalEngine
from moac_visual_codec import observe_scene, recall_scene, remember_scene
from PIL import Image, ImageDraw
def sample(k):
    im=Image.new('RGB',(160,120),'white')
    d=ImageDraw.Draw(im)
    if k==0:
        d.rectangle((10,12,62,82),'navy')
        d.ellipse((94,40,134,80),'orange')
    elif k==1:
        d.polygon([(24,9),(64,26),(31,49)],'green')
        d.rectangle((13,67,91,96),'purple')
    elif k==2:
        d.rectangle((8,7,148,113),width=7,outline='teal',fill=None)
        d.ellipse((60,35,90,65),'maroon')
    else:
        d.rectangle((20,30,54,70),'blue')
        d.rectangle((55,30,118,70),'red')
    return im


def test_reconstruction(tmp_path):
    from PIL import ImageChops
    import psutil
    start, cpu = perf_counter(), process_time()
    path = tmp_path / 'hmem_test.db'
    mem = HMemEngine(FHRRHyperdimensionalEngine(dimension=256), str(path))
    assert not mem.conceptual_index.query('fundamentos_v8', 'entidade', role='subject')
    teach(mem.conceptual_index)
    ids = []
    for k, relation in enumerate(('à esquerda de', 'acima de', 'contém em projeção', 'contato 2D')):
        source = sample(k)
        t = perf_counter()
        key = remember_scene(mem, source, 'controlled', k)
        saved = perf_counter()
        ids.append(key)
        drawing, receipt = recall_scene(mem, key, 'controlled')
        end = perf_counter()
        print(k, 'encode/store ms', 1000*(saved-t), 'recall/render/verify ms', 1000*(end-saved))
        graph = receipt['graph']
        assert len(graph['parts']) == 2 and graph['function'] == 'ABSTAIN'
        assert all(graph['anchors'].values()) and receipt['consistent']
        assert relation in [edge[1] for edge in graph['relations']]
        assert not ImageChops.difference(source, drawing).getbbox()
        with pytest.raises(ValueError):
            recall_scene(mem, key, 'other')
    mem._conn.close()
    # No image, training data or renderer parameters cross the process boundary.
    subprocess.run([sys.executable, '-c', """
import json, sys
from hmem_engine import HMemEngine
from hyperdimensional import FHRRHyperdimensionalEngine
from moac_visual_codec import recall_scene
mem = HMemEngine(FHRRHyperdimensionalEngine(dimension=256), sys.argv[1])
for i,key in enumerate(json.loads(sys.argv[2])):
    drawing, receipt = recall_scene(mem, key, 'controlled')
    assert receipt['consistent']
    drawing.save(sys.argv[1]+str(i)+'.png')
""", str(path), json.dumps(ids)], cwd=Path(__file__).parent, timeout=30, check=True)
    for k in range(4):
        with Image.open(str(path)+str(k)+'.png') as restored:
            assert not ImageChops.difference(sample(k), restored).getbbox()
    print('elapsed, parent CPU seconds, RSS bytes', perf_counter()-start, process_time()-cpu,
          psutil.Process().memory_info().rss)


def test_abstention():
    assert not observe_scene(Image.new('RGB', (40,40), 'white'))['parts']
    with pytest.raises(ValueError):
        observe_scene(Image.linear_gradient('L').convert('RGB'))
    with pytest.raises(ValueError):
        observe_scene(Image.new('RGB', (600,600), 'white'))


def test_transfer_without_teaching_the_reserved_images(tmp_path):
    from fundamental_concepts import induce_category
    from moac_visual_codec import predicate_summary
    mem = HMemEngine(FHRRHyperdimensionalEngine(dimension=256), str(tmp_path / 'hmem_test.db'))
    def probe(i):
        key = remember_scene(mem, sample(i), 'transfer', i)
        return mem.get_episodic_node(key)['payload']['hypotheses']

    assert not any(probe(i) for i in range(4))
    lessons = []
    for i, x in enumerate((39, 52, 31)):
        image = Image.new('RGB', (96, 72), 'white')
        draw = ImageDraw.Draw(image)
        draw.rectangle((5, 5, 30, 25), 'black')
        draw.rectangle((x, 5, 80, 25), 'gold')
        lessons.append(dict(id=str(i), properties=predicate_summary(observe_scene(image))))
    category = induce_category(mem.conceptual_index, lessons)
    assert category['invariants'] == {'separação 2D': True, 'à esquerda de': True}
    assert [bool(probe(i)) for i in range(4)] == [True, False, False, False]
    assert probe(0)[0]['facts_verified'] is False
    mem._conn.close()




def frames(i):
    # Only RGB frames cross the perception boundary.
    k = i % 5
    x = 29 + i % 17
    for t in range(3):
        im = Image.new('RGB', (92, 80), 'white')
        d = ImageDraw.Draw(im)
        y = 0 if k == 1 else 9*t
        if k == 4:
            y = 0
        if k == 3:
            y = 16
        if k == 4 and t == 2:
            d.rectangle((x-12, 0, x+20, 79), 'gray')
        else:
            top = y if i % 2 else 0
            bottom = 79 if i % 2 else 79-y
            if k == 2:
                d.rectangle((x+19, 0, x+23, 79), 'purple')
            d.rectangle((x, top, x+4+i%7, bottom), ('navy','green','maroon')[i%3])
            if i % 3:
                d.rectangle((x-5, 30, x+2, 38+i%8), ('navy','green','maroon')[i%3])
        d.ellipse((3+t*3, 56, 10+t*3, 63), 'orange')
        yield im


def test_temporal(tmp_path):
    from moac_visual_codec import (temporal_observation, abstract_drawing, match_structure,
                                   transfer_transition, teach_transition)
    from time import perf_counter
    import psutil
    path = str(tmp_path/'hmem_test.db')
    mem = HMemEngine(FHRRHyperdimensionalEngine(dimension=256), path)
    def lesson(gaps):
        for gap in gaps:
            image = Image.new('RGB',(110,90),'white')
            draw = ImageDraw.Draw(image)
            draw.rectangle((40,0,44,89-gap),'black')
            draw.rectangle((5,40,12,45),'pink')
            yield image
    ids = [teach_transition(mem,temporal_observation(lesson(gaps)),'lessons',i)
           for i,gaps in enumerate(((0,5,10),(0,0,0),(8,8,8)))]
    mem._conn.close()
    mem = HMemEngine(FHRRHyperdimensionalEngine(dimension=256), path)
    start=perf_counter()
    counts=[0,0,0]
    analogies = 0
    for i in range(40):
        # Independent visibility metadata, unavailable pixels are not negative evidence.
        result=temporal_observation(frames(i), incomplete={2} if i%5==4 else set())
        match = transfer_transition(mem,ids,'lessons',result)
        if match:
            assert not match['causal'] and not match['facts_verified']
            analogies += 1
        expected=[True,False,False,False,None][i%5]
        assert result['opening'] is expected and not result['causal']
        counts[[True,False,None].index(expected)] += 1
    print(counts,analogies,perf_counter()-start,psutil.Process().memory_info().rss)
    assert 0 < analogies <= 32
    mem._conn.close()
    graph=result['states'][0]['graph']
    assert match_structure(graph, graph)
    assert abstract_drawing(graph,(92,80),2).size==(184,160)


def test_direction_and_incidence():
    from moac_visual_codec import match_structure
    def graph(pairs):
        return dict(nodes={i:dict(concept='entidade') for i in range(4)},
                    edges=[dict(subject=a, predicate='liga', object=b) for a,b in pairs])
    pattern=graph([(0,1),(0,2),(2,3)])
    assert match_structure(pattern,graph([(3,0),(3,1),(1,2)]))
    assert not match_structure(pattern,graph([(0,1),(1,2),(2,3)]))


def test_same_millisecond(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setattr('hmem_engine.time.time',lambda:1700000000.)
    path=str(tmp_path/'hmem_test.db')
    engines=[HMemEngine(FHRRHyperdimensionalEngine(dimension=256),path) for _ in range(4)]
    def write(m):
        return [m.record_episodic_node('entidade',{},'test','parallel',1) for _ in range(25)]
    with ThreadPoolExecutor(4) as pool:
        ids={key for batch in pool.map(write,engines) for key in batch}
    assert len(ids)==100
    assert all(engines[0].get_episodic_node(key) for key in ids)
    for m in engines:
        m._conn.close()


def test_lossy_attention_separate_from_exact_memory():
    from moac_visual_codec import simplify_canvas
    from PIL import ImageEnhance
    canvas = ImageEnhance.Brightness(sample(0)).enhance(.88)
    blurred = canvas.resize((120,90)).resize(canvas.size)
    with pytest.raises(ValueError):
        observe_scene(blurred)
    graph = observe_scene(simplify_canvas(blurred))
    assert len(graph['parts']) == 2
    assert any(r == 'à esquerda de' for _,r,_ in graph['relations'])
    with pytest.raises(ValueError):
        simplify_canvas(Image.new('RGB',(50,50),'black'))
