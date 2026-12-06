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
    from moac_visual_codec import scene_properties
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
        lessons.append(dict(id=str(i), properties=scene_properties(observe_scene(image))))
    category = induce_category(mem.conceptual_index, lessons)
    assert category['invariants'] == {'separação 2D': True, 'à esquerda de': True}
    assert [bool(probe(i)) for i in range(4)] == [True, False, False, False]
    assert probe(0)[0]['facts_verified'] is False
    mem._conn.close()
