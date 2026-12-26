"""Single-owner inference startup and bounded recovery for the desktop launcher."""
import os
import json
import shutil
import stat
import re
import subprocess
import threading
import time
import logging
import http.client
from pathlib import Path
from urllib.request import Request
from inference_backend import local_http_opener, _local_endpoint
from urllib.parse import urlsplit
import psutil
from model_role import generation_blocked, catalog_roles

LOG=logging.getLogger(__name__)

class InferenceSupervisor:
    def __init__(self):
        self.kind=os.getenv('BRAINNET_INFERENCE_BACKEND','ollama').casefold()
        if self.kind not in ('ollama','llamacpp'):
            raise ValueError('unknown inference backend')
        self.model=os.getenv('BRAINNET_MOTOR_MODEL','qwen2.5:1.5b')
        self.endpoint=('http://127.0.0.1:11435' if self.kind=='ollama' else 'http://127.0.0.1:8080')
        self.proc=None
        self.manager=None
        self.stop_event=threading.Event()
        self.lock=threading.RLock()
        self.state='STOPPED'
        self.error=None
        self.attempts=0
        self.worker=None
        self.external=False
        self.recovery_requested=threading.Event()
        # The existing inference owner also manages the optional visual specialist.
        # The minimal kernel uses these methods without launching its text backend.
        self.deskforge_manager=None
        self.deskforge_port=8080
        self.deskforge_lock=threading.Lock()
        self.deskforge_last_use=0.0
        self.deskforge_retry_at=0.0
        self.deskforge_failures=0
        self.deskforge_state='STOPPED'
        self.deskforge_reason=None
        self.deskforge_ready_source=None
        self.deskforge_preloading=threading.Event()
        self.deskforge_preload_cancel=threading.Event()
        self.deskforge_preload_state='PENDING'
        self.deskforge_preload_ms=None
        self.deskforge_preload_lock=threading.Lock()
        self.deskforge_ram_min_mib=7168
        self.deskforge_last_ram_mib=None
        self.deskforge_last_required_ram_mib=None
        self.deskforge_idle_limit_s=180
        self.cpu_intent_state='NOT_TESTED'
        self.cpu_intent_model=None
        self.cpu_intent_lock=threading.Lock()

    @staticmethod
    def deskforge_assets():
        # No automatic downloads, scans of the disk, or discovery of arbitrary executables.
        # These are the independent build and GGUF files already installed locally.
        return tuple(Path(os.environ.get(env) or default) for env,default in (
            ('BRAINNET_DESKFORGE_EXE','A:/llama_cpp/b13638/llama-server.exe'),
            ('BRAINNET_DESKFORGE_GGUF','A:/Modelos/DeskForge/DeskForge-Q4_K_M.gguf'),
            ('BRAINNET_DESKFORGE_MMPROJ','A:/Modelos/DeskForge/mmproj.gguf')))

    def deskforge_configured(self):
        try:
            return (self.kind != 'llamacpp' and
                    os.getenv('BRAINNET_DESKFORGE_AUTOSTART','1')=='1' and
                    all(p.is_file() for p in self.deskforge_assets()))
        except OSError:
            return False

    def deskforge_preload(self,*,idle=lambda:True):
        """One startup attempt, no screenshot or generation. GUI never waits."""
        from adaptive_resource_controller import SharedTaskBudget,ExecutionLimits,BudgetExhausted
        from desktop_visual_grounding import _DESKFORGE_FLIGHT
        if not self.deskforge_preload_lock.acquire(blocking=False):return 'BUSY'
        try:
            if self.deskforge_preload_state not in ('PENDING','DEFERRED'):return self.deskforge_preload_state
            if (self.stop_event.is_set() or os.getenv('BRAINNET_DESKFORGE_PRELOAD','1')!='1'
                    or os.getenv('BRAINNET_DESKFORGE','auto').strip().casefold() not in ('auto','1')
                    or not self.deskforge_configured()):
                self.deskforge_preload_state='DISABLED_OR_UNCONFIGURED';return self.deskforge_preload_state
            if not idle():self.deskforge_preload_state='DEFERRED';return 'DEFERRED'
            self.deskforge_preloading.set()
            if not _DESKFORGE_FLIGHT.acquire(blocking=False):
                self.deskforge_preloading.clear()
                self.deskforge_preload_state='DEFERRED';return 'DEFERRED'
            started=time.monotonic()
            self.deskforge_preload_state='STARTING'
            try:
                if not idle():self.deskforge_preload_state='DEFERRED';return 'DEFERRED'
                if self.deskforge_preload_cancel.is_set() or self.stop_event.is_set():
                    self.deskforge_preload_state='CANCELLED';return 'CANCELLED'
                budget=SharedTaskBudget('deskforge-startup','FAST',started+70,
                    self.deskforge_preload_cancel,ExecutionLimits(1,1,1,128))
                self.deskforge_preload_state=self.ensure_deskforge(budget,
                    report=lambda state,message:LOG.info('[DESKFORGE_PRELOAD] %s %s',state,message))
                return self.deskforge_preload_state
            except BudgetExhausted:
                self.deskforge_preload_state='CANCELLED';return 'CANCELLED'
            except Exception as exc:
                self.deskforge_preload_state='UNAVAILABLE';LOG.warning('DeskForge preload: %s',type(exc).__name__)
                return self.deskforge_preload_state
            finally:
                self.deskforge_preload_ms=round((time.monotonic()-started)*1000)
                LOG.info('DeskForge preload complete state=%s elapsed_ms=%s',self.deskforge_preload_state,self.deskforge_preload_ms)
                _DESKFORGE_FLIGHT.release()
                self.deskforge_preloading.clear()
        finally:self.deskforge_preload_lock.release()

    def deskforge_snapshot(self):
        """Lifecycle receipt only; no network probes on the GUI polling path."""
        return {'state':self.deskforge_state,'reason':self.deskforge_reason,
                'endpoint':self.deskforge_endpoint,'preload':self.deskforge_preload_state,
                'preload_ms':self.deskforge_preload_ms,'ready_source':self.deskforge_ready_source,
                'ownership':'owned' if self.deskforge_manager is not None else
                    'external' if self.deskforge_state=='READY' else 'none',
                'resident_policy':'adaptive' if self.deskforge_resident_enabled() else 'idle_90s',
                'idle_limit_s':self.deskforge_idle_limit_s,
                'idle_age_s':max(0,round(time.monotonic()-self.deskforge_last_use)) if self.deskforge_manager is not None else None,
                'required_ram_mib':self.deskforge_ram_min_mib,'last_ram_mib':self.deskforge_last_ram_mib,
                'last_required_ram_mib':self.deskforge_last_required_ram_mib}

    @staticmethod
    def deskforge_resident_enabled():
        return os.getenv('BRAINNET_DESKFORGE_RESIDENT','1')=='1'

    def deskforge_prepare_text(self,model,context_tokens,budget,*,cpu_only=False):
        """Do not stack an unconfirmed cold text allocation on our specialist.
        A resident Ollama model with sufficient known context may coexist.
        No other process or external server is stopped.
        """
        from desktop_visual_grounding import _DESKFORGE_FLIGHT
        budget.check_active()
        if self.deskforge_preloading.is_set():
            self.deskforge_preload_cancel.set()
            until=min(time.monotonic()+5,budget.deadline_monotonic)
            while self.deskforge_preloading.is_set() and time.monotonic()<until:
                budget.check_active();time.sleep(.05)
            if self.deskforge_preloading.is_set():return 'VISUAL_BUSY'
        if self.deskforge_manager is None:return 'NOT_OWNED'
        def canonical(name):
            return name if ':' in name.rsplit('/',1)[-1] else name+':latest'
        try:
            rows=self._json('/api/ps',timeout=min(.5,max(.05,budget.deadline_monotonic-time.monotonic()))).get('models',[])
            resident=any(isinstance(row,dict) and isinstance(row.get('name'),str)
                         and canonical(row['name'])==canonical(model)
                         and type(row.get('size_vram')) is int and row['size_vram']>0
                         and type(row.get('context_length')) is int and row['context_length']>=context_tokens
                         for row in rows)
            if cpu_only:
                from conversation_policy import observed_cpu_residency
                if observed_cpu_residency(rows,model,context_tokens) and psutil.virtual_memory().available>=3072*1024**2:return 'CPU_TEXT_ALREADY_RESIDENT'
            elif resident and psutil.virtual_memory().available>=3072*1024**2:return 'TEXT_ALREADY_RESIDENT'
        except Exception:pass
        # Only a catalog-confirmed tiny model with bounded context is allowed
        # to allocate beside DeskForge. Physical free VRAM is remeasured;
        # the margin is conservative admission, not a guarantee of GPU fit.
        try:
            free_ram=psutil.virtual_memory().available
            if type(context_tokens) is int and 0<context_tokens<=16384 and free_ram>=5632*1024**2:
                rows=self._json('/api/tags',timeout=min(.5,max(.05,budget.deadline_monotonic-time.monotonic()))).get('models',[])
                for row in rows:
                    if not isinstance(row,dict) or not isinstance(row.get('name'),str) or canonical(row['name'])!=canonical(model):continue
                    size=row.get('size')
                    detail=row.get('details')
                    param=str(detail.get('parameter_size','')) if isinstance(detail,dict) else ''
                    count=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*([MB])\s*',param,re.I)
                    if not count or type(size) is not int or not 0<size<=1280*1024**2:break
                    millions=float(count[1])*(1000 if count[2].upper()=='B' else 1)
                    if not 0<millions<=1000:break
                    if budget.deadline_monotonic-time.monotonic()<7:break
                    if cpu_only and context_tokens<=4096 and psutil.virtual_memory().available>=5632*1024**2:
                        from conversation_policy import CPU_INTENT_MODELS
                        if model in CPU_INTENT_MODELS:return 'TINY_CPU_ADMITTED'
                        break
                    vram=self._deskforge_free_vram(self.deskforge_assets()[0])
                    required=max(2560,(size+1024**2-1)//1024**2+1536)
                    budget.check_active()
                    if vram is not None and vram>=required and psutil.virtual_memory().available>=5632*1024**2:
                        LOG.info('DeskForge coexistence tiny model free_vram_mib=%s required_mib=%s context=%s',vram,required,context_tokens)
                        return 'TINY_TEXT_ADMITTED'
                    break
        except Exception:pass
        budget.check_active()
        if not _DESKFORGE_FLIGHT.acquire(blocking=False):return 'VISUAL_BUSY'
        try:
            if self.deskforge_manager is None:return 'NOT_OWNED'
            return 'RELEASED_FOR_TEXT' if self.deskforge_idle(force=True,reason='TEXT_MODEL_COLD_OR_UNCONFIRMED') else 'VISUAL_BUSY'
        finally:_DESKFORGE_FLIGHT.release()

    def cpu_intent_preload(self,*,idle=lambda:True):
        """One bounded empty Ollama request, no generated tokens or input.
        Never restart a server, pull a model, or evict another workload.
        """
        from conversation_policy import cpu_intent_catalog,cpu_intent_profile,observed_cpu_residency
        if not self.cpu_intent_lock.acquire(blocking=False):return 'BUSY'
        try:
            if self.kind!='ollama' or os.getenv('BRAINNET_CPU_INTENT','1')!='1':
                self.cpu_intent_state='DISABLED';return self.cpu_intent_state
            if self.stop_event.is_set() or not idle():return 'DEFERRED'
            if psutil.virtual_memory().available<5632*1024**2:
                self.cpu_intent_state='RAM_PRESSURE';return self.cpu_intent_state
            rows=self._json('/api/tags',timeout=2).get('models',[])
            model=cpu_intent_catalog(rows)
            profile=cpu_intent_profile(model,psutil.virtual_memory().available,psutil.cpu_count(logical=False))
            if not profile:
                self.cpu_intent_state='MODEL_UNAVAILABLE';return self.cpu_intent_state
            self.cpu_intent_model=model
            if self.stop_event.is_set() or not idle():return 'DEFERRED'
            # Don't skip the empty request if already resident: refresh the
            # same model/context/thread lease without an extra generation.
            self.cpu_intent_state='LOADING'
            response=self._json('/api/generate',{'model':model,'keep_alive':profile['keep_alive'],'stream':False,
                'options':{'num_gpu':0,'num_ctx':profile['context'],'num_thread':profile['num_thread']}},timeout=15)
            if response.get('done') is not True:
                self.cpu_intent_state='LOAD_UNCONFIRMED';return self.cpu_intent_state
            rows=self._json('/api/ps',timeout=2).get('models',[])
            self.cpu_intent_state='CPU_RESIDENT' if observed_cpu_residency(rows,model) else 'RESIDENCY_UNCONFIRMED'
            return self.cpu_intent_state
        except Exception:
            self.cpu_intent_state='UNAVAILABLE';return self.cpu_intent_state
        finally:self.cpu_intent_lock.release()

    def cpu_intent_receipt(self,model=None):
        from conversation_policy import observed_cpu_residency
        target=model or self.cpu_intent_model
        if not target or self.kind!='ollama':return {'state':self.cpu_intent_state,'model':target}
        try:
            rows=self._json('/api/ps',timeout=.5).get('models',[])
            state='CPU_RESIDENT' if observed_cpu_residency(rows,target) else 'RESIDENCY_UNCONFIRMED'
        except Exception:state='RESIDENCY_UNCONFIRMED'
        self.cpu_intent_state=state;self.cpu_intent_model=target
        return {'state':state,'model':target}

    def tiny_visual_fallback(self,budget,*,allow_cold=False):
        """Return a verified local tiny VLM and an admissible context, or None.
        Never load a larger substitute; no image is read here. A resident
        model is preferred; cold admission is only after measured recovery.
        """
        from model_role import unique_named_rows
        budget.check_active()
        if self.kind!='ollama' or self.stop_event.is_set() or self.deskforge_manager is not None:return None
        if psutil.virtual_memory().available<3584*1024**2:return None
        try:
            def remaining():
                budget.check_active()
                return min(.8,max(.05,budget.deadline_monotonic-time.monotonic()))
            installed=unique_named_rows(self._json('/api/tags',timeout=remaining()).get('models',[]))
            resident=unique_named_rows(self._json('/api/ps',timeout=remaining()).get('models',[]))
            candidates=[]
            for name,row in installed.items():
                if 'cloud' in name.casefold():continue
                size=row.get('size');details=row.get('details')
                param=str(details.get('parameter_size','')) if isinstance(details,dict) else ''
                match=re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*([MB])\s*',param,re.I)
                if not match or type(size) is not int or not 0<size<=1280*1024**2:continue
                count=float(match[1])*(1000 if match[2].upper()=='B' else 1)
                if not 0<count<=1000:continue
                current=resident.get(name,{})
                ctx=current.get('context_length')
                warm=type(ctx) is int and 4096<=ctx<=65536 and type(current.get('size_vram')) is int and current['size_vram']>0
                if warm or allow_cold:candidates.append((not warm,0 if name.startswith('qwen3.5') else 1,size,name,ctx if warm else 4096))
            # At most four metadata probes. Prefer the exact previously measured
            # tiny Qwen3.5, then smaller compatible local models.
            for cold,_,size,name,ctx in sorted(candidates)[:4]:
                info=self._json('/api/show',{'model':name},timeout=remaining())
                caps=info.get('capabilities')
                if not isinstance(caps,list) or not {'vision','completion'}.issubset(caps):continue
                if cold:
                    if not allow_cold or psutil.virtual_memory().available<5632*1024**2:return None
                    if budget.deadline_monotonic-time.monotonic()<15:return None
                    vram=self._deskforge_free_vram(self.deskforge_assets()[0])
                    if vram is None or vram<max(2560,(size+1024**2-1)//1024**2+1536):return None
                budget.check_active()
                if psutil.virtual_memory().available<(5632 if cold else 3584)*1024**2:return None
                return {'model':name,'context_tokens':ctx,'resident':not cold}
        except Exception:
            budget.check_active()
        return None

    @staticmethod
    def _deskforge_free_vram(executable):
        """Read the selected adapter's actual free MiB; unknown is not free."""
        try:
            result=subprocess.run([str(executable),'--list-devices'],
                stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,
                errors='replace',timeout=5,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            rows=re.findall(r'^\s*Vulkan0:\s+[^\r\n]+?\((\d+) MiB, (\d+) MiB free\)\s*$',
                            result.stdout,re.MULTILINE)
            if result.returncode!=0 or len(rows)!=1:return None
            total,free=map(int,rows[0])
            return free if 0<=free<=total else None
        except (OSError,subprocess.TimeoutExpired,ValueError):
            return None

    @property
    def deskforge_endpoint(self):
        return 'http://127.0.0.1:'+str(self.deskforge_port)

    @staticmethod
    def _deskforge_at(port,method,path,payload,timeout):
        from desktop_visual_grounding import _deskforge_http,DESKFORGE_PORTS
        if type(port) is not int or port not in DESKFORGE_PORTS:
            raise ValueError('DESKFORGE_PORT_NOT_ALLOWED')
        # Keep the original transport contract on the primary port.
        if port==DESKFORGE_PORTS[0]:
            return _deskforge_http(method,path,payload,timeout)
        return _deskforge_http(method,path,payload,timeout,port=port)

    def deskforge_transport(self,method,path,payload,timeout):
        """Same selected loopback endpoint for readiness, slot, inference, idle."""
        if self.stop_event.is_set():raise ValueError('DESKFORGE_SHUTDOWN')
        return self._deskforge_at(self.deskforge_port,method,path,payload,timeout)

    def _deskforge_catalog(self,port,timeout=1.):
        from desktop_visual_grounding import _deskforge_model_id
        try:
            return _deskforge_model_id(self._deskforge_at(port,'GET','/v1/models',None,timeout))
        except (OSError,ValueError,TypeError,http.client.HTTPException):
            return None

    def deskforge_available(self):
        # Assets make the route eligible, not a READY receipt.
        # Without autostart, an external specialist can still be used.
        if self.deskforge_configured():
            return True
        from desktop_visual_grounding import DESKFORGE_PORTS
        if not self.deskforge_lock.acquire(blocking=False):
            return self.deskforge_manager is not None or self.deskforge_state=='READY'
        try:
            ports=(self.deskforge_port,)+tuple(p for p in DESKFORGE_PORTS if p!=self.deskforge_port)
            return any(self._deskforge_catalog(p) is not None for p in ports)
        finally:self.deskforge_lock.release()

    @staticmethod
    def _deskforge_port_open(port=8080):
        """True means bind unavailable or unconfirmed, not necessarily listener.

        An empty Get-NetTCPConnection result is not proof of bindability:
        reserved/excluded ports can fail an actual bind. Conversely Windows
        connection timeout/generic OSError need not mean a listener exists.
        """
        import errno
        import socket
        from desktop_visual_grounding import DESKFORGE_PORTS
        if type(port) is not int or port not in DESKFORGE_PORTS:return True
        try:
            with socket.create_connection(('127.0.0.1',port),timeout=.3):
                LOG.info('DeskForge port=%s tcp=CONNECTED bind=NOT_TESTED',port)
                return True
        except OSError as exc:
            code=getattr(exc,'winerror',None) or getattr(exc,'errno',None)
            refused=(isinstance(exc,ConnectionRefusedError) or code in (errno.ECONNREFUSED,10061))
            tcp_reason='CONNECTION_REFUSED' if refused else 'CONNECTION_UNKNOWN'
            LOG.info('DeskForge port=%s tcp=%s error_code=%s',port,tcp_reason,code)
        # Confirm loopback bind itself, not merely connection failure. This
        # transient exclusive socket is not listened on and is always closed.
        # Do not set SO_REUSEADDR: that could mask an existing owner.
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
                if hasattr(socket,'SO_EXCLUSIVEADDRUSE'):
                    probe.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                probe.bind(('127.0.0.1',port))
            LOG.info('DeskForge port=%s tcp=%s bind=AVAILABLE',port,tcp_reason)
            return False
        except OSError as exc:
            code=getattr(exc,'winerror',None) or getattr(exc,'errno',None)
            LOG.info('DeskForge port=%s tcp=%s bind=UNAVAILABLE error_code=%s',port,tcp_reason,code)
            return True

    def _deskforge_result(self,status,reason=None):
        self.deskforge_state=status
        self.deskforge_reason=reason
        LOG.info('DeskForge lifecycle state=%s endpoint=%s reason=%s',status,self.deskforge_endpoint,reason)
        return status

    def _stop_deskforge_owned(self):
        if self.deskforge_manager is not None:
            self.deskforge_manager.stop(timeout=2)
            self.deskforge_manager=None

    def ensure_deskforge(self,budget,*,report=lambda *a:None):
        """Called only under the visual single-flight guard, before screenshot capture."""
        from adaptive_resource_controller import BudgetExhausted
        from desktop_visual_grounding import DESKFORGE_PORTS,_deskforge_model_id
        from inference_backend import LlamaProcessManager,validate_model_artifacts
        if not self.deskforge_lock.acquire(blocking=False):
            return 'VISUAL_BUSY'
        started=False
        try:
            budget.check_active()
            if self.stop_event.is_set():return 'VISUAL_UNAVAILABLE'
            if os.getenv('BRAINNET_DESKFORGE','auto').strip().casefold() not in ('auto','1'):
                return 'VISUAL_UNAVAILABLE'
            def probe(port):
                budget.check_active()
                model=self._deskforge_catalog(port)
                budget.check_active()
                return model

            # Owned servers keep their port. Never start a second model while
            # our process is alive, even if its catalog is not ready.
            if self.deskforge_manager is not None:
                state=self.deskforge_manager.status()['state']
                if state not in ('crashed','degraded','stopped','start_failed'):
                    if probe(self.deskforge_port):
                        self.deskforge_last_use=time.monotonic()
                        self.deskforge_ready_source='OWNED_RESIDENT'
                        return self._deskforge_result('READY')
                    return self._deskforge_result('VISUAL_BUSY','OWNED_SERVER_NOT_READY')
                self._stop_deskforge_owned()
                self.deskforge_failures+=1
                self.deskforge_retry_at=time.monotonic()+60

            def reuse(port):
                self.deskforge_port=port
                self.deskforge_last_use=time.monotonic()
                self.deskforge_ready_source='EXTERNAL_RESIDENT'
                report('OBSERVED','DeskForge: servidor compatível externo em '+self.deskforge_endpoint+'.')
                return self._deskforge_result('READY')

            # A confirmed external specialist remains on its endpoint.
            primary,alternative=DESKFORGE_PORTS
            if self.deskforge_state=='READY' and self.deskforge_port==alternative:
                if probe(alternative):
                    return reuse(alternative)
            if probe(primary):
                return reuse(primary)
            primary_busy=self._deskforge_port_open(primary)
            selected_port=primary
            if primary_busy:
                # Only one dedicated loopback fallback. No completion calls
                # or images ever go to a listener with an invalid catalog.
                LOG.info('DeskForge port %s occupied by incompatible/unconfirmed service; checking %s',primary,alternative)
                report('PROCESSING','DeskForge: 8080 indisponível; verificando porta local alternativa 18080.')
                if probe(alternative):
                    return reuse(alternative)
                if self._deskforge_port_open(alternative):
                    report('INCOMPLETE','DeskForge: portas 8080 e 18080 indisponíveis (bind recusado ou listener incompatível).')
                    return self._deskforge_result('VISUAL_UNAVAILABLE','PORT_OCCUPIED')
                selected_port=alternative
            elif self._deskforge_port_open(alternative):
                # Reuse a previously external alternative even if primary is
                # free, instead of allocating a second model unnecessarily.
                if probe(alternative):
                    return reuse(alternative)
            budget.check_active()
            self.deskforge_port=selected_port
            if not self.deskforge_configured():
                return self._deskforge_result('VISUAL_UNAVAILABLE','ASSETS_OR_BACKEND_UNAVAILABLE')
            if self.deskforge_failures>=2 or time.monotonic()<self.deskforge_retry_at:
                return self._deskforge_result('VISUAL_UNAVAILABLE','RESTART_BACKOFF')
            # Keep enough memory for Windows, text model, CPU projector and
            # the visual request. No inferred free VRAM from nominal card size.
            if budget.deadline_monotonic-time.monotonic()<40:
                return self._deskforge_result('VISUAL_BUDGET_INSUFFICIENT')
            required_ram=max(self.deskforge_ram_min_mib,8192 if self.deskforge_preloading.is_set() else 7168)
            self.deskforge_last_required_ram_mib=required_ram
            available=psutil.virtual_memory().available//1024**2
            self.deskforge_last_ram_mib=available
            if available<required_ram:
                LOG.warning('DeskForge RAM before start available_mib=%s required_mib=%s',available,required_ram)
                return self._deskforge_result('VISUAL_RESOURCE_PRESSURE','RAM_START_MARGIN')
            exe,model,projector=self.deskforge_assets()
            if model.stat().st_size>3*1024**3 or projector.stat().st_size>768*1024**2:
                return self._deskforge_result('VISUAL_UNAVAILABLE','ASSET_SIZE_OUTSIDE_PROFILE')
            validate_model_artifacts(str(model),str(projector),require_vision=True)
            vram=self._deskforge_free_vram(exe)
            LOG.info('DeskForge preflight free_vram_mib=%s required_mib=4608',vram)
            if vram is None or vram<4608:
                return self._deskforge_result('VISUAL_RESOURCE_PRESSURE','VRAM_UNKNOWN_OR_LOW')
            budget.check_active()
            if self.stop_event.is_set():return 'VISUAL_UNAVAILABLE'
            if budget.deadline_monotonic-time.monotonic()<35:
                return self._deskforge_result('VISUAL_BUDGET_INSUFFICIENT')
            available=psutil.virtual_memory().available//1024**2
            self.deskforge_last_ram_mib=available
            if available<required_ram:
                return self._deskforge_result('VISUAL_RESOURCE_PRESSURE','RAM_START_MARGIN')
            start_ram=available
            self.deskforge_manager=LlamaProcessManager(str(exe),str(model),endpoint=self.deskforge_endpoint,
                projector=str(projector),device='vulkan',device_name='Vulkan0',
                context_size=2048,gpu_layers=99,concurrency=1,max_starts=1)
            report('PROCESSING','DeskForge: '+('pré-carregando na inicialização' if self.deskforge_preloading.is_set() else 'iniciando sob demanda')+' em '+self.deskforge_endpoint+'.')
            startup=self.deskforge_manager.start()
            if startup!='started':
                self.deskforge_manager=None
                # Another process may have won the race. Verify its model;
                # never claim ownership of an unrelated external service.
                if startup=='external' and probe(self.deskforge_port):
                    return reuse(self.deskforge_port)
                return self._deskforge_result('VISUAL_UNAVAILABLE','PORT_CHANGED')
            started=True
            self._deskforge_result('STARTING')
            deadline=min(time.monotonic()+30,budget.deadline_monotonic-28)
            while time.monotonic()<deadline and not self.stop_event.is_set():
                budget.check_active()
                available=psutil.virtual_memory().available//1024**2
                self.deskforge_last_ram_mib=available
                self.deskforge_last_required_ram_mib=3584
                if available<3584:
                    self._stop_deskforge_owned()
                    self.deskforge_retry_at=time.monotonic()+120
                    self.deskforge_ram_min_mib=max(self.deskforge_ram_min_mib,min(10240,start_ram+1024))
                    LOG.warning('DeskForge RAM fall from %s to %s MiB; next cold start requires %s MiB',
                                start_ram,available,self.deskforge_ram_min_mib)
                    return self._deskforge_result('VISUAL_RESOURCE_PRESSURE','RAM_DURING_START')
                self.deskforge_manager.raise_if_failed()
                try:
                    health=self.deskforge_transport('GET','/health',None,
                        min(1.,max(.05,deadline-time.monotonic())))
                    if not isinstance(health,dict) or health.get('status')!='ok':
                        raise ValueError('DESKFORGE_NOT_READY')
                    _deskforge_model_id(self.deskforge_transport('GET','/v1/models',None,
                        min(1.,max(.05,deadline-time.monotonic()))))
                    self.deskforge_manager.raise_if_failed()
                    budget.check_active()
                    self.deskforge_last_use=time.monotonic()
                    self.deskforge_failures=0
                    self.deskforge_ready_source='STARTUP_PRELOAD' if self.deskforge_preloading.is_set() else 'COLD_START'
                    return self._deskforge_result('READY')
                except (OSError,ValueError,TypeError,http.client.HTTPException):
                    self.stop_event.wait(.25)
            raise TimeoutError('DESKFORGE_START_TIMEOUT')
        except BudgetExhausted:
            if started:self._stop_deskforge_owned()
            self._deskforge_result('STOPPED','CANCELLED')
            raise
        except Exception as exc:
            self.deskforge_failures+=1
            self.deskforge_retry_at=time.monotonic()+60
            if self.deskforge_manager is not None:
                try:self._stop_deskforge_owned()
                except Exception:LOG.exception('DeskForge owned cleanup failed')
            return self._deskforge_result('VISUAL_UNAVAILABLE',type(exc).__name__)
        finally:
            self.deskforge_lock.release()

    def deskforge_touch(self):
        self.deskforge_last_use=time.monotonic()

    def deskforge_idle(self,*,force=False,reason=None):
        """Periodic kernel maintenance, under the visual single-flight guard."""
        with self.deskforge_lock:
            manager=self.deskforge_manager
            if manager is None:return False
            if manager.status()['state'] in ('crashed','degraded','stopped','start_failed'):
                self._stop_deskforge_owned()
                self.deskforge_failures+=1
                self.deskforge_retry_at=time.monotonic()+60
                self._deskforge_result('STOPPED','PROCESS_EXIT')
                return True
            available=psutil.virtual_memory().available
            pressured=available<3072*1024**2
            # Warm, not permanent: retain weights briefly between requests,
            # then release only our idle server. Never claim partial GPU use.
            self.deskforge_idle_limit_s=180 if (self.deskforge_resident_enabled()
                and self.deskforge_state=='READY' and available>=5120*1024**2) else 90
            if not force and not pressured:
                if time.monotonic()-self.deskforge_last_use<self.deskforge_idle_limit_s:return False
            try:
                slots=self.deskforge_transport('GET','/slots',None,1.)
                if isinstance(slots,dict):slots=slots.get('value')
                if not isinstance(slots,list) or len(slots)!=1 or slots[0].get('is_processing') is not False:
                    return False
            except (OSError,ValueError,TypeError,AttributeError,http.client.HTTPException):
                return False
            self._stop_deskforge_owned()
            if pressured:self.deskforge_retry_at=time.monotonic()+60
            self._deskforge_result('STOPPED','RAM_PRESSURE' if pressured else (reason or 'VISUAL_FALLBACK') if force else 'IDLE')
            return True

    def _json(self,path,data=None,timeout=3):
        req=Request(_local_endpoint(self.endpoint)+path,data=json.dumps(data).encode() if data is not None else None,
                    headers={'Content-Type':'application/json'})
        with local_http_opener()(req,timeout=timeout) as response:
            return json.load(response)

    def _port_free(self):
        port=urlsplit(self.endpoint).port
        return not any(c.status=='LISTEN' and c.laddr and c.laddr.port==port for c in psutil.net_connections(kind='tcp'))

    @staticmethod
    def _catalog_model_roles(rows):
        if not isinstance(rows, list):
            raise ValueError('Catálogo Ollama inválido')
        roles = catalog_roles(rows)
        if len(roles) != len(rows) or any(not name.strip() for name in roles):
            raise ValueError('Catálogo Ollama inválido ou ambíguo')
        return roles

    def _selected_catalog_name(self, roles):
        if self.model in roles:
            return self.model
        if ':' not in self.model.rsplit('/',1)[-1] and self.model+':latest' in roles:
            return self.model+':latest'
        return None

    def _require_catalog_generator(self, roles):
        name = self._selected_catalog_name(roles)
        if name is None:
            raise RuntimeError('Configured local model not installed')
        if roles[name] in ('EMBEDDING_ONLY','NO_COMPLETION'):
            raise RuntimeError('Configured model has no text generation capability in catalog')
        return name

    def _ollama_catalog(self):
        version = self._json('/api/version').get('version')
        rows = self._json('/api/tags').get('models')
        if not isinstance(version, str) or not version.strip():
            raise ValueError('Resposta incompatível com a API Ollama')
        return version, self._catalog_model_roles(rows)

    def _attach_ollama(self):
        if generation_blocked(self.model):
            raise RuntimeError('Configured model is embedding-only, not a text generator')
        _, roles = self._ollama_catalog()
        self._require_catalog_generator(roles)
        self.state = 'AVAILABLE'
        self.error = None

    def preflight(self, *, probe=False):
        """On-demand observation. Only an explicit probe may load the selected model."""
        if self.kind != 'ollama':
            raise ValueError('O preflight de catálogo requer o backend ollama')
        expected = Path('A:/OLLAMA_MODELS')
        default = Path.home() / '.ollama' / 'models'
        store = Path(os.environ.get('OLLAMA_MODELS') or default)
        report = {'endpoint': self.endpoint, 'selected_model': self.model, 'version': None,
                  'models': None, 'selected_installed': None, 'selected_role': None, 'resident': None,
                  'inference': 'NOT_TESTED', 'vulkan': 'UNVERIFIED', 'errors': {},
                  'expected_store_exists': expected.is_dir(), 'disk_free_bytes': {}}
        try:
            report['junction_to_expected'] = (getattr(default.lstat(), 'st_reparse_tag', None) ==
                stat.IO_REPARSE_TAG_MOUNT_POINT and default.samefile(expected))
            report['client_store_matches_expected'] = store.samefile(expected)
        except OSError as exc:
            report['errors']['storage'] = type(exc).__name__
        for drive in ('A:/', 'C:/'):
            try:
                report['disk_free_bytes'][drive] = shutil.disk_usage(drive).free
            except OSError as exc:
                report['errors'][drive] = type(exc).__name__
        try:
            report['version'], roles = self._ollama_catalog()
            report['models'] = list(roles)
            selected = self._selected_catalog_name(roles)
            report['selected_installed'] = selected is not None
            report['selected_role'] = roles.get(selected)
        except (OSError, ValueError, AttributeError) as exc:
            report['errors']['server'] = str(exc)
            return report
        try:
            rows = self._json('/api/ps')['models']
            if not isinstance(rows, list):
                raise ValueError('Resposta /api/ps inválida')
            report['resident'] = [{k: row.get(k) for k in ('name','size','size_vram','expires_at')} for row in rows]
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            report['errors']['resident'] = str(exc)
        if probe and report['selected_installed'] and (generation_blocked(self.model)
                or report['selected_role'] in ('EMBEDDING_ONLY','NO_COMPLETION')):
            report['inference'] = 'BLOCKED_MODEL_ROLE'
            report['errors']['generation'] = 'Configured model has no text generation capability in catalog'
            return report
        if probe and report['selected_installed']:
            started = time.monotonic()
            try:
                reply = self._json('/api/generate', {'model': self.model, 'prompt': 'Responda OK',
                    'stream': False, 'options': {'num_ctx': 1024, 'num_predict': 8, 'temperature': 0}}, timeout=60)
                report['inference'] = 'PASS_REAL' if reply.get('done') is True and str(reply.get('response') or '').strip() else 'INCONCLUSIVE'
                report['usage'] = {k: reply.get(k) for k in ('load_duration','eval_count','eval_duration','prompt_eval_count')}
            except (OSError, ValueError, AttributeError) as exc:
                report['inference'] = 'FAIL'
                report['errors']['generation'] = str(exc)
            report['elapsed_ms'] = round((time.monotonic() - started) * 1000, 2)
        return report

    def _spawn(self):
        if not self._port_free():
            raise RuntimeError('Configured port occupied; refusing to kill unknown owner')
        if self.kind=='ollama':
            executable=shutil.which('ollama.exe') or shutil.which('ollama')
            if not executable:
                raise RuntimeError('ollama.exe not found')
            env=os.environ.copy()
            env.update(OLLAMA_HOST='127.0.0.1:11435',OLLAMA_NUM_PARALLEL='1')
            # Only configure a server we are starting; do not restart or
            # reconfigure an already running external Ollama.
            slots='2' if os.getenv('BRAINNET_CPU_INTENT','1')=='1' and getattr(psutil.virtual_memory(),'total',0)>=12*1024**3 else '1'
            env.setdefault('OLLAMA_MAX_LOADED_MODELS',slots)
            env.setdefault('OLLAMA_VULKAN','1')
            # Preserve configured model directory; never substitute an invented path.
            log=Path(__file__).resolve().parent/'development_logs'/'ollama_supervisor.log'
            log.parent.mkdir(exist_ok=True)
            with log.open('a',encoding='utf-8') as out:
                self.proc=subprocess.Popen([executable,'serve'],env=env,stdout=out,stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        else:
            from inference_backend import LlamaProcessManager
            executable=os.getenv('BRAINNET_LLAMA_EXE') or shutil.which('llama-server.exe')
            gguf=os.getenv('BRAINNET_LLAMA_GGUF')
            if not executable or not gguf:
                raise RuntimeError('Configure BRAINNET_LLAMA_EXE and BRAINNET_LLAMA_GGUF')
            device=os.getenv('BRAINNET_LLAMA_DEVICE','vulkan')
            self.manager=LlamaProcessManager(executable,gguf,endpoint=self.endpoint,
                device=device,
                gpu_layers=int(os.getenv('BRAINNET_LLAMA_GPU_LAYERS','0' if device=='cpu' else '20')),
                context_size=4096,concurrency=1,load_mode=os.getenv('BRAINNET_LLAMA_LOAD_MODE') or None)
            if self.manager.start()!='started':
                raise RuntimeError('llama-server not owned by supervisor')

    def _alive(self):
        if self.kind=='ollama':
            return self.proc is not None and self.proc.poll() is None
        return self.manager is not None and self.manager.status()['state'] not in ('crashed','degraded','stopped','blocked','external')

    def _warmup(self):
        if generation_blocked(self.model):
            raise RuntimeError('Configured model is embedding-only, not a text generator')
        deadline=time.monotonic()+45
        while not self.stop_event.is_set() and time.monotonic()<deadline:
            if not self._alive():
                raise RuntimeError('Inference process exited during startup')
            try:
                self._json('/api/version' if self.kind=='ollama' else '/health')
                break
            except (OSError,ValueError):
                self.stop_event.wait(.5)
        else:
            raise RuntimeError('Server readiness timeout')
        if self.kind=='ollama':
            roles=self._catalog_model_roles(self._json('/api/tags').get('models'))
            self._require_catalog_generator(roles)
            result=self._json('/api/generate',{'model':self.model,'prompt':'Responda apenas OK',
                'stream':False,'options':{'num_ctx':4096,'num_predict':8,'temperature':0}},timeout=60)
            if result.get('done') is not True or not str(result.get('response','')).strip():
                raise RuntimeError('Generation not confirmed')
        else:
            result=self._json('/v1/chat/completions',{'model':self.model,'messages':[{'role':'user','content':'Responda apenas OK'}],
                'stream':False,'max_tokens':8,'temperature':0},timeout=60)
            if not str(result['choices'][0]['message'].get('content','')).strip():
                raise RuntimeError('Generation not confirmed')
        self.state='READY'
        self.error=None

    def _stop_owned(self):
        if self.manager is not None:
            self.manager.stop()
            self.manager=None
        if self.proc is not None:
            try:
                parent=psutil.Process(self.proc.pid)
                # Check Popen handle first; do not act on a recycled PID.
                children=parent.children(recursive=True) if self.proc.poll() is None else []
                for child in children:
                    try: child.terminate()
                    except psutil.NoSuchProcess: pass
                if self.proc.poll() is None:
                    self.proc.terminate()
                    try: self.proc.wait(timeout=4)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        self.proc.wait(timeout=3)
                _,alive=psutil.wait_procs(children,timeout=3)
                for child in alive:
                    try: child.kill()
                    except psutil.NoSuchProcess: pass
            except psutil.NoSuchProcess:
                pass
            self.proc=None

    def start(self,*,reset=False):
        with self.lock:
            if self.stop_event.is_set():
                return False
            if generation_blocked(self.model):
                self.state='UNAVAILABLE'
                self.error='Configured model is embedding-only, not a text generator'
                return False
            self.state='STARTING'
            try:
                # The legacy reset flag never grants ownership of other sessions.
                if self.proc is not None or self.manager is not None:
                    if self._alive() and not reset and not self.recovery_requested.is_set():
                        self.state = 'READY'
                        return True
                    self._stop_owned()
                if self.kind == 'ollama' and (self.external or not self._port_free()):
                    self.external = True
                    self._attach_ollama()
                    return True
                self._spawn()
                self._warmup()
                self.recovery_requested.clear()
                LOG.info('Inference READY backend=%s model=%s endpoint=%s',self.kind,self.model,self.endpoint)
                return True
            except Exception as exc:
                self.error=f'{type(exc).__name__}: {exc}'
                self.state='UNAVAILABLE'
                LOG.error('Inference unavailable: %s',self.error)
                # Only clean up children created by this supervisor.
                try: self._stop_owned()
                except Exception: LOG.exception('Owned startup cleanup failed')
                return False

    def monitor(self):
        while not self.stop_event.wait(5):
            with self.lock:
                if self.external:
                    if self.state == 'UNAVAILABLE':
                        try:
                            self._attach_ollama()
                        except (OSError, ValueError, RuntimeError, AttributeError) as exc:
                            self.error = str(exc)
                    continue
                if self._alive() and not self.recovery_requested.is_set():
                    # Do not restart a live server merely because it is busy.
                    continue
                if self.attempts>=2:
                    self.state='RESTART_LIMIT'
                    return
                self.attempts+=1
                if self.recovery_requested.is_set():
                    try: self._stop_owned()
                    except Exception:
                        LOG.exception('Owned recovery cleanup failed')
                        self.state='UNAVAILABLE'
                        return
                    self.recovery_requested.clear()
            if self.stop_event.wait(5*self.attempts):
                return
            self.start()

    def launch(self,*,reset=False):
        # Called once from the actual main entrypoint, never on import.
        self.start(reset=reset)
        self.worker=threading.Thread(target=self.monitor,daemon=True,name='inference-supervisor')
        self.worker.start()

    def backend(self,model):
        from inference_backend import HTTPInferenceBackend,ModelUnavailable,BackendUnavailable
        if self.external and self.state=='AVAILABLE':
            return HTTPInferenceBackend(self.endpoint,model,self.kind)
        if self.state!='READY' or not self._alive():
            raise BackendUnavailable(self.error or self.state)
        if self.kind=='llamacpp' and model!=self.model:
            raise ModelUnavailable('Independent server has only the configured model loaded')
        return HTTPInferenceBackend(self.endpoint,model,self.kind,supervisor=self.manager)

    def report_failure(self,exc):
        # Do not treat a slow inference, invalid JSON or missing model as crash.
        # Only request recovery after the server health probe also fails.
        from inference_backend import BackendUnavailable,ProcessFailed
        if not isinstance(exc,(BackendUnavailable,ProcessFailed)):
            return
        with self.lock:
            if self.state not in ('READY', 'AVAILABLE'):
                return
            try:
                self._json('/api/version' if self.kind=='ollama' else '/health',timeout=3)
            except Exception:
                self.error=f'{type(exc).__name__}: {exc}'
                self.state='UNAVAILABLE'
                if not self.external:
                    self.recovery_requested.set()

    def status(self):
        return {'backend':self.kind,'endpoint':self.endpoint,'model':self.model,
                'state':self.state if self._alive() else 'STOPPED' if self.state=='READY' else self.state,
                'ownership':'external' if self.external else ('owned' if self.proc or self.manager else 'none'),
                'error':self.error,'restarts':self.attempts}

    def shutdown_specialist(self):
        self.deskforge_preload_cancel.set()
        self.stop_event.set()
        with self.deskforge_lock:
            try:
                self._stop_deskforge_owned()
                self._deskforge_result('STOPPED')
            except Exception:
                LOG.exception('DeskForge shutdown unconfirmed')

    def stop(self):
        self.shutdown_specialist()
        with self.lock:
            self._stop_owned()
            self.state='STOPPED'


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Pré-voo do Ollama na porta oficial')
    parser.add_argument('--probe', action='store_true', help='Testar geração curta com modelo já instalado')
    args = parser.parse_args()
    result = InferenceSupervisor().preflight(probe=args.probe)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    raise SystemExit(0 if result['selected_installed'] and (not args.probe or result['inference'] == 'PASS_REAL') else 1)
