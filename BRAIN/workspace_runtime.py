"""Bounded on-demand telemetry and conservative motor clarification."""
import os
import re
import time
import unicodedata


def shape_clarification(text):
    normalized = ''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))
    if '?' in normalized or normalized.startswith(('nao ','nunca ','jamais ')):
        return None
    if not re.match(r'^\s*(?:mova|movimente|desenhe|faca|trace|crie|quero que voce (?:faca|desenhe|mova))\b',normalized):
        return None
    if re.search(r'\b(?:mouse|cursor|ponteiro)\b',normalized) and re.search(r'\b(?:quadrado|circulo|triangulo|retangulo|espiral)\b',normalized):
        size = bool(re.search(r'\b(?:\d+\s*(?:px|pixels?)|qualquer tamanho)\b',normalized))
        mode = bool(re.search(r'\b(?:sem (?:pressionar|clicar)|com (?:o )?botao pressionado)\b',normalized))
        questions = []
        if not mode: questions.append('Você quer percorrer o contorno ou desenhar com o botão pressionado?')
        if not size: questions.append('Qual tamanho em pixels? Pode delegar o tamanho.')
        if questions:
            return {'status':'CLARIFICATION_REQUIRED','reply':' '.join(questions)+' Nenhuma ação executada.','dispatched':False,'logs':[]}
        return {'status':'UNAVAILABLE','reply':'Entendi os parâmetros. Este tipo de trajetória ainda não está disponível. O executor local aceita quadrados e triângulos retângulos isósceles sem clicar, com lado ou cateto de 1 a 300 pixels. Outras figuras e desenhos com botão pressionado ainda não são suportados.','dispatched':False,'logs':[]}
    if re.search(r'\b(?:e|depois|para|ate)\s*[.!]?\s*$',normalized):
        return {'status':'CLARIFICATION_REQUIRED','reply':'O pedido parece incompleto. Qual é a ação ou o destino que falta? Nenhuma ação foi executada.','dispatched':False,'logs':[]}
    return None


def on_demand_telemetry(kernel):
    import psutil
    hw = {}
    try:
        mem=psutil.virtual_memory(); proc=psutil.Process(os.getpid())
        hw.update(ram_total_bytes=mem.total,ram_used_bytes=mem.total-mem.available,ram_available_bytes=mem.available,process_rss_bytes=proc.memory_info().rss)
        hw['cpu_total_pct']=psutil.cpu_percent(interval=.10)
        hw['cpu_process_pct']=proc.cpu_percent(interval=.10)
    except (OSError,psutil.Error):
        pass
    # Reuse the CPU measurement already requested by the GUI. No second
    # blocking CPU measurement in the cognitive path.
    if 'cpu_total_pct' in hw:
        kernel._last_on_demand_cpu=(time.monotonic(),hw['cpu_total_pct'])
    lock=getattr(kernel,'_runtime_task_lock',None)
    active=[]; recent=[]
    if lock is not None:
        with lock:
            active=[v.snapshot() for v in getattr(kernel,'_runtime_tasks',{}).values()]
            recent=[v.snapshot() for v in getattr(kernel,'_runtime_recent_tasks',())]
    return {'available':True,'source':'psutil · sob demanda','timestamp':time.time(),'stale':False,'hardware':hw,'inference':{},'kernel':{'running':bool(getattr(kernel,'is_running',False)),'active_tasks':active,'recent_tasks':recent}}



def auxiliary_resource_receipt(kernel, *, clock=time.monotonic, memory_reader=None):
    """Minimal-profile pressure evidence without a worker or screen capture.

    Reuse existing controller thresholds and recent measured CPU telemetry
    when available. Missing metrics remain unknown; this is an instantaneous
    pressure veto for optional work, not a second adaptive controller.
    One lightweight RAM sample per second at most in serial consumers.
    """
    from adaptive_resource_controller import ControllerConfig
    config=ControllerConfig()
    now=clock()
    cached=getattr(kernel,'_auxiliary_ram_sample',None)
    if isinstance(cached,tuple) and len(cached)==2 and 0<=now-cached[0]<1.:
        ram=cached[1]
    else:
        try:
            if memory_reader is None:
                import psutil
                memory_reader=lambda:psutil.virtual_memory().available
            raw=memory_reader()
            ram=float(raw)/(1024*1024) if _finite_measurement(raw) else None
        except Exception:
            ram=None
        kernel._auxiliary_ram_sample=(now,ram)
    cpu=None
    cpu_sample=getattr(kernel,'_last_on_demand_cpu',None)
    if isinstance(cpu_sample,tuple) and len(cpu_sample)==2 and 0<=now-cpu_sample[0]<=config.max_sample_age_seconds:
        value=cpu_sample[1]
        if _finite_measurement(value) and value<=100:cpu=float(value)
    state=('CRITICAL' if ram is not None and ram<config.ram_critical_mb else
           'HIGH_LOAD' if cpu is not None and cpu>=config.cpu_high else
           'NORMAL' if ram is not None and cpu is not None else 'UNKNOWN')
    return {'state':state,'timestamp':now,'source':'on_demand_resource_pressure',
            'ram_available_mb':ram,'cpu_pct':cpu,'action_authorized':False}


def _finite_measurement(value):
    """Finite nonnegative numeric measurement, not a boolean or a guess."""
    import math
    return type(value) in (int,float) and math.isfinite(value) and value>=0



def integration_receipt(bridge):
    """Small status projection of already-initialized owners; no new workers.

    Report readiness separately from observed effect, and avoid querying
    model servers, reading databases or initiating sensor capture here.
    """
    kernel=getattr(bridge,'_kernel',None)
    from wave_auxiliary_budget import resource_receipt
    try:
        resources=resource_receipt(kernel)
        resources={k:resources.get(k) for k in ('state','ram_available_mb','cpu_pct','timestamp')}
        if resources['state'] not in ('IDLE','NORMAL','FOCUSED','HIGH_LOAD','CRITICAL'):
            resources['state']='UNKNOWN'
    except Exception:resources={'state':'UNKNOWN'}
    supervisor={'state':'NOT_INITIALIZED'}
    try:
        owner=getattr(kernel,'inference_supervisor',None)
        if owner is not None:
            s=owner.status()
            supervisor={k:s.get(k) for k in ('state','backend','model','ownership','restarts')}
    except Exception:supervisor={'state':'UNAVAILABLE'}
    moac={'status':'NOT_INITIALIZED'}
    try:
        focus=getattr(bridge,'_moac_focus',None)
        if focus is not None:
            s=focus.snapshot()
            moac={'status':'INITIALIZED','queued':s['queued'],'by_kind':s['by_kind'],
                  'facts_promoted':s['facts_promoted']}
    except Exception:moac={'status':'UNAVAILABLE'}
    perception={'status':'UNAVAILABLE'}
    auxiliary={'status':'UNAVAILABLE'}
    monitor=getattr(getattr(kernel,'vsa',None),'wave_monitor',None)
    if monitor is not None:
        try:perception=monitor.temporal.perceptual_hint()
        except Exception:pass
        try:auxiliary=monitor.auxiliary.snapshot()
        except Exception:pass
    maintenance={'status':'NOT_INITIALIZED'}
    job=getattr(bridge,'_memory_maintenance',None)
    if job is not None:
        try:maintenance=job.integration_hint()
        except Exception:maintenance={'status':'UNAVAILABLE'}
    # Do not lazily instantiate dormant legacy engines for status.
    owned=vars(kernel) if kernel is not None and hasattr(kernel,'__dict__') else {}
    legacy={'pdag':'INITIALIZED' if owned.get('pdag') is not None else 'NOT_INITIALIZED',
            'verifier':'INITIALIZED' if owned.get('verifier') is not None else 'NOT_INITIALIZED',
            'rem':'ENABLED' if owned.get('rem_maintenance_enabled') is True else 'DISABLED'}
    return {'resources':resources,'supervisor':supervisor,'moac':moac,
            'maintenance':maintenance,'legacy':legacy,
            'cache_reclamation':owned.get('_last_cache_reclamation'),
            'perception':perception,'auxiliary':auxiliary,
            'wave_catalog':'CONFIGURED' if os.getenv('BRAINNET_WAVE_PACKET_DIR') else 'NOT_CONFIGURED',
            'native_validation_verified':False,'action_authorized':False}



def reclaim_reproducible_cache(kernel, *, clock=time.monotonic):
    """Reuse the exact FHRR LRU maintenance at an idle task boundary.

    Critical memory pressure is a reason to reclaim, not permission to
    perform optional semantic work. No compression probe or learned data
    deletion. One bounded batch, no worker, no forced GC.
    """
    from wave_auxiliary_budget import resource_receipt
    from adaptive_resource_controller import ControllerConfig
    try:
        resources=resource_receipt(kernel)
        stamp=resources.get('timestamp')
        if (resources.get('state')!='CRITICAL' or not _finite_measurement(stamp)
                or not 0<=clock()-stamp<=ControllerConfig().max_sample_age_seconds):
            return None
        lock=getattr(kernel,'_runtime_task_lock',None)
        if lock is None or not lock.acquire(blocking=False):return None
        try:
            if getattr(kernel,'_runtime_tasks',{}):return None
            engine=getattr(kernel,'vsa',None)
            maintain=getattr(engine,'maintain_token_cache',None)
            if maintain is None:return None
            row=maintain(target_bytes=32*1024**2,max_evict=128,probe=False)
            if row.get('status')=='CACHE_RECLAIMED':
                kernel._last_cache_reclamation=dict(row)
                return row
            return None
        finally:lock.release()
    except Exception:
        return None
