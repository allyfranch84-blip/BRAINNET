"""Isolated document assembly experiment; synthetic facts, no neural calls/I/O to H-MEM.
Run: python BRAIN/benchmark_document_assembly.py --repeat 7
"""
import argparse
from collections import defaultdict
from dataclasses import dataclass, replace
import hashlib
import heapq
import json
import random
import statistics
import time
import numpy as np
from hyperdimensional import FHRRHyperdimensionalEngine

# Invented water-loop design specification, NOT real engineering guidance.
# Each row supplies atomic slot values, not a ready-made paragraph.
MODULES = [
    ('Reservatório', 'armazenamento da água de processo', 'água de retorno', 'água para a bomba', 'nível dentro da faixa nominal', 'falta de alimentação na entrada', 'leitura do indicador de nível'),
    ('Bomba', 'circulação da água', 'água do reservatório', 'água pressurizada', 'alimentação elétrica disponível', 'ausência de fluxo na saída', 'leitura do sensor de fluxo'),
    ('Filtro', 'retenção de partículas', 'água pressurizada', 'água filtrada', 'elemento filtrante instalado', 'aumento da diferença de pressão', 'comparação das pressões de entrada e saída'),
    ('Trocador', 'transferência de calor', 'água filtrada', 'água com temperatura ajustada', 'circuito térmico disponível', 'temperatura de saída fora da faixa', 'comparação das temperaturas medidas'),
    ('Válvula', 'regulação da passagem', 'água com temperatura ajustada', 'vazão regulada', 'comando de abertura válido', 'divergência entre abertura e comando', 'leitura da posição da válvula'),
    ('Sensor', 'observação da vazão', 'vazão regulada', 'sinal de medição', 'instrumento calibrado', 'perda do sinal de medição', 'comparação com a referência de teste'),
    ('Controlador', 'comparação entre medida e referência', 'sinal de medição', 'comando de correção', 'referência de vazão disponível', 'divergência persistente entre medida e referência', 'registro da decisão de controle'),
    ('Separador', 'separação do fluxo de retorno', 'vazão regulada', 'água de retorno', 'trajeto de retorno desobstruído', 'acúmulo no ramo de retorno', 'observação do fluxo no ramo'),
    ('Monitor', 'registro do estado operacional', 'sinais dos instrumentos', 'registro temporal', 'relógio do sistema disponível', 'interrupção do registro', 'consulta ao histórico de eventos'),
    ('Painel', 'apresentação do estado ao operador', 'registro temporal', 'indicadores de estado', 'comunicação com o monitor disponível', 'indicadores sem atualização', 'comparação com o registro temporal'),
]
ROLES = ('function','input','output','condition','failure','check')
HEADINGS = ('Finalidade','Entrada','Saída','Condição','Falha','Verificação')

@dataclass(frozen=True)
class Block:
    id: str
    section: int
    subject: str
    role: str
    value: str
    context: str
    polarity: bool
    dependencies: tuple
    evidence: tuple

    def slot(self):
        return self.subject, self.role, self.context

    def key(self):
        return self.slot() + (self.value, self.polarity)


def fixture(seed=42):
    rows=[]
    for i,(subject,*values) in enumerate(MODULES):
        for j,(role,value) in enumerate(zip(ROLES,values)):
            ident=f'b{i:02d}-{j}'
            deps=(f'b{i:02d}-{j-1}',) if j else ((f'b{i-1:02d}-5',) if i else ())
            rows.append(Block(ident,i,subject,role,value,'normal',True,deps,(f'SPEC-{i:02d}-{j}',)))
    # Two exact duplicates, one with extra evidence; same wording is NOT the criterion.
    rows += [replace(rows[0],id='dup0',evidence=('SPEC-EXTRA',)), replace(rows[8],id='dup1')]
    # Contradictory claims quarantined, not silently resolved. Isolated from the chain.
    rows += [Block('conf1',10,'Unidade auxiliar','condition','energia disponível','teste',True,(),('SPEC-C1',)),
             Block('conf2',10,'Unidade auxiliar','condition','energia disponível','teste',False,(),('SPEC-C2',))]
    # Same fact under a distinct context must survive.
    rows.append(replace(rows[0],id='context1',context='manutenção',dependencies=(),evidence=('SPEC-M',)))
    # Missing prerequisites and a dependency cycle must not enter the document.
    rows += [replace(rows[0],id='gap',subject='Unidade remota',dependencies=('absent',)),
             replace(rows[0],id='cycle1',subject='Unidade X',dependencies=('cycle2',)),
             replace(rows[0],id='cycle2',subject='Unidade Y',dependencies=('cycle1',))]
    random.Random(seed).shuffle(rows)
    return rows


def signatures(rows, engine):
    cache={}
    def vec(x):
        if x not in cache:cache[x]=engine.generate_vector(x)
        return cache[x]
    roles=[vec('role:'+x) for x in ('subject','role','context','value','polarity')]
    return np.stack([engine.bundle([r*vec('value:'+str(v)) for r,v in zip(roles,b.key())]) for b in rows])


def assemble(rows, engine=None):
    # Exact content and dependencies are authoritative, even in hybrid mode.
    start=time.perf_counter_ns(); rows=sorted(rows,key=lambda b:(b.id.startswith('dup'),b.id))
    by_key={}; aliases={}; dup=[]; candidates=misses=0; matrix=None; vectors=None
    if engine is not None:
        vectors=signatures(rows,engine)
        matrix=(vectors @ vectors.conj().T).real / engine.dim
    for i,b in enumerate(rows):
        previous=by_key.get(b.key())
        if matrix is not None:
            near=np.flatnonzero(matrix[i,:i]>=0.85)
            candidates+=len(near)
            if previous is not None and not any(rows[int(j)].key()==b.key() for j in near):misses+=1
        if previous is None:by_key[b.key()]=b
        else:
            aliases[b.id]=previous.id;dup.append(b.id)
            by_key[b.key()]=replace(previous,evidence=tuple(sorted(set(previous.evidence+b.evidence))),
                                    dependencies=tuple(sorted(set(previous.dependencies+b.dependencies))))
    dedup_ms=(time.perf_counter_ns()-start)/1e6
    start=time.perf_counter_ns()
    slots=defaultdict(list)
    for b in by_key.values():slots[b.slot()].append(b)
    conflicts=sorted(b.id for group in slots.values() if len(group)>1 for b in group)
    live={b.id:replace(b,dependencies=tuple(aliases.get(d,d) for d in b.dependencies)) for b in by_key.values() if b.id not in conflicts}
    missing=[]
    while True:
        bad=[i for i,b in live.items() if any(d not in live for d in b.dependencies)]
        if not bad:break
        for i in bad:missing.append(i);del live[i]
    indeg={i:len(set(b.dependencies)) for i,b in live.items()};nexts=defaultdict(list)
    for i,b in live.items():
        for d in set(b.dependencies):nexts[d].append(i)
    queue=[(b.section,ROLES.index(b.role),i) for i,b in live.items() if indeg[i]==0];heapq.heapify(queue)
    order=[]
    while queue:
        _,_,i=heapq.heappop(queue);order.append(live[i])
        for j in nexts[i]:
            indeg[j]-=1
            if indeg[j]==0:heapq.heappush(queue,(live[j].section,ROLES.index(live[j].role),j))
    unresolved=sorted(set(live)-{b.id for b in order})
    graph_ms=(time.perf_counter_ns()-start)/1e6
    # FPE index is genuinely queried; it is never trusted to rewrite exact order.
    start=time.perf_counter_ns(); hit=None; bytes_used=0
    if engine is not None:
        content=signatures(order,engine)
        base=engine.generate_vector('document:position')
        positions=np.stack([engine.fractional_bind(base,float(i)*1.5) for i in range(len(order))])
        memory=engine.bundle(list(content*positions))
        queries=memory[None,:]*positions.conj()
        score=(queries @ content.conj().T).real / engine.dim
        hit=float(np.mean(np.argmax(score,axis=1)==np.arange(len(order))))
        bytes_used=sum(x.nbytes for x in (matrix,vectors,content,positions,memory,queries,score))
    fpe_ms=(time.perf_counter_ns()-start)/1e6
    return order,{'duplicates':sorted(dup),'conflicts':conflicts,'missing':sorted(missing),'unresolved':unresolved,
        'vector_candidates':int(candidates),'duplicate_candidate_misses':misses,'fpe_top1':hit,'array_bytes':bytes_used,
        'dedup_ms':dedup_ms,'graph_ms':graph_ms,'fpe_ms':fpe_ms}


def render(order):
    # Same deterministic realization in both modes; no text from a model.
    patterns={
        'function': 'No circuito descrito, {s} tem como função {v}.',
        'input': 'Na entrada, {s} recebe {v}; este é o recurso definido para a sua etapa de operação.',
        'output': 'Na saída de {s}, a especificação estabelece {v} como resultado da etapa.',
        'condition': 'Para operar no cenário especificado, {s} requer a seguinte condição: {v}.',
        'failure': 'O cenário de falha associado a {s} é {v}. Essa ocorrência deve ser distinguida da operação nominal.',
        'check': 'A verificação prevista para {s} consiste em {v}. O resultado dessa observação constitui a evidência operacional esperada.'}
    parts=['# Circuito experimental de água\n\nEspecificação fictícia usada exclusivamente para testar a montagem de documentos.'];section=None
    for b in order:
        if b.section!=section:section=b.section;parts.append('## '+b.subject)
        if not b.polarity:line=f'{b.subject}: não se aplica {b.value}.'
        else:line=patterns[b.role].format(s=b.subject,v=b.value)
        if b.context!='normal':line=f'No contexto de {b.context}: '+line
        parts.append(line+' ['+', '.join(b.evidence)+']')
    return '\n\n'.join(parts)


def trial(rows,engine=None):
    start=time.perf_counter_ns();order,stats=assemble(rows,engine);t=time.perf_counter_ns();doc=render(order)
    stats['render_ms']=(time.perf_counter_ns()-t)/1e6;stats['total_ms']=(time.perf_counter_ns()-start)/1e6
    stats['blocks']=len(order);stats['words']=len(doc.split());stats['sha256']=hashlib.sha256(doc.encode()).hexdigest()
    pos={b.id:i for i,b in enumerate(order)}
    assert all(d in pos and pos[d]<pos[b.id] for b in order for d in b.dependencies)
    assert stats['duplicates']==['dup0','dup1'] and stats['conflicts']==['conf1','conf2']
    assert stats['missing']==['gap'] and stats['unresolved']==['cycle1','cycle2']
    assert len(order)==61 and len({b.key() for b in order})==61
    assert 'SPEC-EXTRA' in doc and 'No contexto de manutenção' in doc
    return doc,stats


def main():
    p=argparse.ArgumentParser();p.add_argument('--repeat',type=int,default=7);p.add_argument('--dim',type=int,nargs='+',default=[256,1024,10000]);p.add_argument('--output');a=p.parse_args()
    if not 1<=a.repeat<=30 or any(not 32<=d<=10000 for d in a.dim):p.error('invalid benchmark size')
    rows=fixture();doc,baseline=trial(rows);print(json.dumps({'input_blocks':len(rows),'neural_calls':0,'synthetic':True,'baseline_first':baseline},ensure_ascii=False))
    runs=[trial(rows)[1] for _ in range(a.repeat)]
    print(json.dumps({'mode':'exact','median_ms':statistics.median(r['total_ms'] for r in runs)},ensure_ascii=False))
    for dim in a.dim:
        start=time.perf_counter_ns();engine=FHRRHyperdimensionalEngine(dim=dim);init=(time.perf_counter_ns()-start)/1e6
        out,first=trial(rows,engine);assert out==doc
        runs=[trial(rows,engine)[1] for _ in range(a.repeat)]
        assert all(r['sha256']==baseline['sha256'] and r['duplicate_candidate_misses']==0 for r in runs)
        print(json.dumps({'mode':'hybrid','dim':dim,'engine_init_ms':init,'first':first,'median_ms':statistics.median(r['total_ms'] for r in runs),'median_fpe_ms':statistics.median(r['fpe_ms'] for r in runs)},ensure_ascii=False))
    # Invariance to input order, not a test of semantic truth.
    assert trial(fixture(13))[0]==doc
    if a.output:
        from pathlib import Path
        Path(a.output).write_text(doc,encoding='utf-8')
    print('PASS: exact document invariants and hybrid equality; factual truth, prose quality and live integration not tested.')

if __name__=='__main__':main()
