"""Native, non-privileged Chromium controls inside the existing WinForms host.

Only the trusted local shell calls this API. No remote page receives js_api,
host objects, web messaging handlers or arbitrary script evaluation.
"""
import math
import re
import os
from pathlib import Path
import time
from browser_visual_capture import (validate_dimensions, prepare_capture, capture_summary,
    same_capture_context, MAX_BYTES, TTL_SECONDS, TIMEOUT_SECONDS)
from internal_browser import public_initial_url
from browser_dom_adapter import READ_SCRIPT, parse_observation, observation_summary, observation_page, document_evidence, VERSION
from uuid import uuid4
from native_browser_authority import (capture_native_authority, native_authority_live,
    needs_native_authority)

MAX_TABS=3
AUTO_PERCEPTION_INTERVAL=30


def browser_profile_path():
    explicit = os.getenv('BRAINNET_BROWSER_PROFILE')
    local = os.getenv('LOCALAPPDATA')
    if not explicit and not local:
        raise RuntimeError('Perfil local do navegador indisponível.')
    return Path(explicit or str(Path(local)/'BRAINNET'/'Navegador'/'WebView2')).resolve()

def tab_id(value):
    if not isinstance(value,str) or not re.fullmatch(r'web-[a-f0-9-]{16,64}',value):
        raise ValueError('Identificador de aba inválido.')
    return value

def viewport_bounds(rect, width, height):
    """Convert CSS viewport fractions to native control pixels, including DPI."""
    if not isinstance(rect,list) or len(rect)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in rect):
        raise ValueError('Geometria inválida.')
    x,y,r,b=rect
    if not (0<=x<r<=1 and 0<=y<b<=1) or width<1 or height<1:
        raise ValueError('Geometria fora do viewport.')
    l,t=math.ceil(x*width),math.ceil(y*height)
    rr,bb=math.floor(r*width),math.floor(b*height)
    if rr-l<24 or bb-t<24:
        raise ValueError('Área de navegação pequena demais.')
    return l,t,rr-l,bb-t

def allowed_navigation(uri):
    try:
        public_initial_url(str(uri))
        return True
    except (ValueError,TypeError):
        return False

def popup_matches(pending,uri,source,generation,*,active,user_initiated,clock=time.monotonic):
    """One-shot continuation of an already grounded pointer click."""
    if not isinstance(pending,dict) or not active or not user_initiated:return False
    if pending.get('generation')!=generation or pending.get('source')!=source:return False
    if clock()>=pending.get('deadline',0) or pending['cancel'].is_set():return False
    try:
        target=public_initial_url(uri);expected=public_initial_url(pending['href'])
        # Exact full URI match, including any query and fragment.
        return target==expected
    except (KeyError,ValueError,TypeError):return False

class EmbeddedBrowser:
    def __init__(self, window):
        self.window=window
        self.tabs={}
        self.closed=set()
        self.active=None
        self.revision=-1
        self.resize_hook=False
        self._capture_job=None
        self._fusion_job=None
        self.ocr_provider=None
        self._chat_overlay=None
        self._chat_overlay_revision=-1
        self._chat_overlay_status='HIDDEN'

    def call(self, action, key=None, payload=None):
        # Capture only the existing internal command authority, before crossing threads.
        if isinstance(payload,dict):payload=dict(payload)
        try:
            command_authority=capture_native_authority(action,key,payload) if needs_native_authority(action,payload) else None
        except PermissionError:
            return {'ok':False,'status':'AUTHORIZATION_REQUIRED'}
        # All WinForms/WebView2 operations run on the owning GUI thread.
        try:
            form=getattr(self.window,'native',None)
            if form is None or form.IsDisposed:
                raise RuntimeError('Host WinForms não disponível.')
            from System import Action
            from Microsoft.Web.WebView2.WinForms import WebView2
            if not isinstance(form.webview,WebView2):
                raise RuntimeError('Backend principal não é EdgeChromium.')
            result={}
            def work():
                try:
                    result.update(self._on_ui(form,action,key,payload,command_authority=command_authority))
                except Exception as exc:
                    if action in ('show','hide'):self._hide()
                    result.update(ok=False,error=f'{type(exc).__name__}: {str(exc)[:180]}')
            if form.InvokeRequired:
                form.Invoke(Action(work))
            else:
                work()
            return result
        except Exception as exc:
            return {'ok':False,'error':f'{type(exc).__name__}: {str(exc)[:180]}'}

    def _hide_chat_overlay(self):
        if self._chat_overlay is not None:self._chat_overlay.hide()
        self._chat_overlay_status='HIDDEN'

    def _update_chat_overlay(self,form,key,row,payload):
        if 'native_overlay' not in payload or self.active!=key:return
        rev=payload.get('overlay_revision')
        if type(rev) is not int or rev<self._chat_overlay_revision:return
        self._chat_overlay_revision=rev
        messages=payload['native_overlay']
        if not isinstance(messages,list) or not messages or not row['control'].Visible:
            self._hide_chat_overlay();return
        try:
            if self._chat_overlay is None:
                from browser_chat_overlay import NativeChatOverlay
                self._chat_overlay=NativeChatOverlay()
            self._chat_overlay_status=self._chat_overlay.update(form,row['control'],messages)
        except Exception:
            self._hide_chat_overlay()
            self._chat_overlay_status='UNAVAILABLE'

    def _hide(self):
        from video_observation import clear_video
        self._hide_chat_overlay()
        self.active=None
        for row in self.tabs.values():
            clear_video(row)
            self._discard_capture(row)
            row['control'].Visible=False

    def _close(self,key):
        self.closed.add(key)
        row=self.tabs.pop(key,None)
        if row is not None:
            self._discard_capture(row)
            pending=row.pop('environment_timer',None)
            if pending is not None:pending.Stop();pending.Dispose()
            if self.active==key:
                self._hide_chat_overlay()
                self.active=None
            timer=row.get('observation_timer')
            if timer is not None:timer.Stop();timer.Dispose()
            control=row['control']
            control.Visible=False
            if control.Parent is not None:
                control.Parent.Controls.Remove(control)
            control.Dispose()
        # The persistent profile belongs to the browser, not an individual tab.
        # Keep it intact when disposing a control.

    def _discard_capture(self,row):
        # CapturePreviewAsync cannot be cancelled via this API. Do not dispose
        # its stream until the underlying task finishes. Late results are ignored.
        row['visual_capture']=None
        row['fusion']=None
        row['fusion_cache']=None
        fusion=self._fusion_job
        if fusion is not None and fusion['row'] is row:fusion['cancel'].set()
        job=self._capture_job
        if job is not None and job['row'] is row:
            job['discard']=True

    def _expire_capture(self,row):
        snapshot=row.get('visual_capture')
        if snapshot and snapshot.get('status')=='OBSERVED' and time.monotonic()-snapshot['captured_at']>=TTL_SECONDS:
            row['visual_capture']={'status':'EXPIRED'}

    def _capture_viewport(self,key,row,payload):
        if payload.get('authorized') is not True:
            raise PermissionError('Autorize explicitamente a captura da página pública visível.')
        if self._capture_job is not None:
            raise ValueError('Já existe uma captura nativa em andamento.')
        control=row['control']
        core=control.CoreWebView2
        url=str(core.Source)
        if not allowed_navigation(url) or row['status']!='LOADED' or not control.Visible:
            raise ValueError('A página precisa estar carregada e visível.')
        size=validate_dimensions(int(control.ClientSize.Width),int(control.ClientSize.Height))
        generation=row['generation']
        from System.IO import MemoryStream
        from System.Windows.Forms import Timer
        from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat
        stream=MemoryStream()
        timer=Timer();timer.Interval=150
        started=time.monotonic();ident=uuid4().hex
        job={'row':row,'discard':False}
        self._capture_job=job
        row['visual_capture']={'status':'PENDING','capture_id':ident}
        try:
            task=core.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,stream)
        except Exception:
            timer.Dispose();stream.Dispose();self._capture_job=None
            row['visual_capture']={'status':'UNAVAILABLE','error':'CapturePreviewAsync não iniciou.'}
            return
        def collect(*_):
            # Called only on the WinForms UI thread. Keep the stream alive until
            # completion even after revocation, timeout or tab closure.
            if not task.IsCompleted:
                if not job['discard'] and time.monotonic()-started>=TIMEOUT_SECONDS:
                    job['discard']=True
                    if self.tabs.get(key) is row:
                        row['visual_capture']={'status':'TIMEOUT','error':'Captura excedeu o prazo; aguardando liberação nativa.'}
                return
            timer.Stop()
            try:
                if job['discard'] or self.tabs.get(key) is not row:
                    return
                if not same_capture_context(row=row,url=url,generation=generation,size=size,active=self.active,key=key):
                    row['visual_capture']={'status':'TARGET_CHANGED'}
                    return
                if task.IsFaulted or task.IsCanceled or not 0<int(stream.Length)<=MAX_BYTES:
                    raise ValueError('Captura nativa falhou ou excedeu o limite.')
                snapshot=prepare_capture(bytes(stream.ToArray()),url=url,generation=generation,
                    requested_size=size,started=started,capture_id=ident)
                if same_capture_context(row=row,url=url,generation=generation,size=size,active=self.active,key=key):
                    row['visual_capture']=snapshot
                else:
                    row['visual_capture']={'status':'TARGET_CHANGED'}
            except Exception as exc:
                if self.tabs.get(key) is row and not job['discard']:
                    row['visual_capture']={'status':'INCONCLUSIVE','error':type(exc).__name__}
            finally:
                timer.Dispose();stream.Dispose()
                if self._capture_job is job:self._capture_job=None
        timer.Tick += collect
        timer.Start()

    def _visual_snapshot(self,key,row,capture_id):
        """Trusted host only; original bytes stay out of the JS bridge."""
        self._expire_capture(row)
        snap=row.get('visual_capture') or {}
        if (snap.get('status')!='OBSERVED' or snap.get('capture_id')!=capture_id or self.active!=key
                or not row.get('ready') or row.get('status')!='LOADED'
                or not row['control'].Visible or str(row['control'].CoreWebView2.Source)!=snap.get('url')
                or row.get('generation')!=snap.get('generation')):
            return None
        return snap

    def _start_fusion(self,key,row,payload):
        from browser_perceptual_fusion import LAYOUT_SCRIPT,parse_layout,fuse_snapshot,layout_fingerprint,reusable_fusion,fusion_task_stop
        import threading
        if payload.get('authorized') is not True:raise PermissionError('Autorize a análise da página pública visível.')
        if fusion_task_stop(payload) is not None:raise ValueError('Tarefa de percepção indisponível.')
        from System.Windows.Forms import Timer
        if self._fusion_job is not None or self._capture_job is not None:raise ValueError('Percepção já em andamento.')
        if self.ocr_provider is None:raise ValueError('OCR local indisponível.')
        control=row['control'];core=control.CoreWebView2
        url=str(core.Source);generation=row['generation']
        size=validate_dimensions(int(control.ClientSize.Width),int(control.ClientSize.Height))
        if not allowed_navigation(url) or not same_capture_context(row=row,url=url,generation=generation,size=size,active=self.active,key=key):
            raise ValueError('A página precisa estar carregada e visível.')
        previous=row.get('fusion_cache')
        self._discard_capture(row)
        row['observe_url']=url
        self._observe(key,row)
        job={'row':row,'cancel':threading.Event(),'result':None,'done':threading.Event()}
        self._fusion_job=job;row['fusion']={'status':'PENDING','stage':'DOM_BEFORE'}
        started=time.monotonic();phase='before';layout=None;capture_id=None
        timer=Timer();timer.Interval=150
        try:task=core.ExecuteScriptAsync(LAYOUT_SCRIPT)
        except Exception:
            timer.Dispose();self._fusion_job=None;row['fusion']={'status':'UNAVAILABLE'};return
        def finish(status=None):
            timer.Stop();timer.Dispose()
            if self._fusion_job is job:self._fusion_job=None
            if status and not job['cancel'].is_set() and self.tabs.get(key) is row:
                row['fusion']={'status':status}
        def collect(*_):
            nonlocal phase,task,layout,capture_id
            try:
                stop=fusion_task_stop(payload)
                if stop is not None and not job['cancel'].is_set():
                    # Keep the native stream alive until its pending operation
                    # returns, but discard this task's image and fusion result.
                    if self._fusion_job is job and self.tabs.get(key) is row:
                        self._discard_capture(row)
                        row['fusion']={'status':stop}
                    job['cancel'].set()
                if job['cancel'].is_set() or not same_capture_context(row=row,url=url,generation=generation,size=size,active=self.active,key=key):
                    if phase=='ocr' and not job['done'].is_set():
                        job['cancel'].set();return
                    finish('TARGET_CHANGED');return
                if time.monotonic()-started>35:
                    if phase=='ocr' and not job['done'].is_set():
                        row['fusion']={'status':'TIMEOUT'};job['cancel'].set();return
                    finish('TIMEOUT');return
                if phase=='before':
                    if not task.IsCompleted:return
                    if task.IsFaulted or task.IsCanceled:finish('UNAVAILABLE');return
                    layout=parse_layout(str(task.Result),url)
                    self._capture_viewport(key,row,{'authorized':True})
                    phase='capture';row['fusion']={'status':'PENDING','stage':'CAPTURE'}
                elif phase=='capture':
                    snap=row.get('visual_capture') or {}
                    if snap.get('status')=='PENDING':return
                    if snap.get('status')!='OBSERVED':finish('INCONCLUSIVE');return
                    capture_id=snap['capture_id']
                    task=core.ExecuteScriptAsync(LAYOUT_SCRIPT)
                    phase='after';row['fusion']={'status':'PENDING','stage':'DOM_AFTER'}
                elif phase=='after':
                    if not task.IsCompleted:return
                    if task.IsFaulted or task.IsCanceled or parse_layout(str(task.Result),url)!=layout:
                        finish('LAYOUT_CHANGED');return
                    snap=self._visual_snapshot(key,row,capture_id)
                    if snap is None:finish('TARGET_CHANGED');return
                    def worker():
                        try:
                            def cancelled():
                                return job['cancel'].is_set() or fusion_task_stop(payload) is not None
                            if cancelled():
                                job['result']={'status':'CANCELLED'}
                            else:
                                job['result']=reusable_fusion(previous,snap,layout) or fuse_snapshot(snap,layout,self.ocr_provider,cancelled=cancelled)
                        except Exception:job['result']={'status':'UNAVAILABLE'}
                        finally:job['done'].set()
                    phase='ocr';row['fusion']={'status':'PENDING','stage':'OCR'}
                    threading.Thread(target=worker,daemon=True,name='BRAINNET-browser-ocr').start()
                elif phase=='ocr' and job['done'].is_set():
                    # Recheck layout after OCR; no claim of pixel-level stability.
                    task=core.ExecuteScriptAsync(LAYOUT_SCRIPT)
                    phase='verify';row['fusion']={'status':'PENDING','stage':'VERIFY'}
                elif phase=='verify':
                    if not task.IsCompleted:return
                    if task.IsFaulted or task.IsCanceled or parse_layout(str(task.Result),url)!=layout or self._visual_snapshot(key,row,capture_id) is None:
                        finish('LAYOUT_CHANGED');return
                    result=job['result']
                    row['fusion']=result
                    current=self._visual_snapshot(key,row,capture_id)
                    if current and result.get('status') in ('OBSERVED_SAMPLE','EMPTY_SAMPLE'):
                        row['fusion_cache']={'snapshot_sha':current.get('sha256'),'layout_fingerprint':layout_fingerprint(layout),'result':result}
                    finish()
            except Exception:
                finish('INCONCLUSIVE')
        timer.Tick += collect
        timer.Start()

    def _auto_perception_tick(self,key,row,now=None):
        """Opt-in for this exact URL; pause in hidden tabs, bounded cadence."""
        now=time.monotonic() if now is None else now
        if (self.active!=key or not row.get('ready') or row.get('status')!='LOADED'
                or not row.get('auto_perception_url') or not row['control'].Visible
                or str(row['control'].CoreWebView2.Source)!=row['auto_perception_url']
                or self._fusion_job is not None or self._capture_job is not None
                or row.get('observation_pending') or now<row.get('auto_perception_due',0)):
            return False
        row['auto_perception_due']=now+AUTO_PERCEPTION_INTERVAL
        try:
            self._start_fusion(key,row,{'authorized':True})
        except Exception as exc:
            row['fusion']={'status':'UNAVAILABLE','error':type(exc).__name__}
        return True

    def _observe(self, key, row):
        # Never wait synchronously for ExecuteScriptAsync on the GUI thread.
        core=row['control'].CoreWebView2
        url=str(core.Source)
        if not allowed_navigation(url) or row['status']!='LOADED':
            raise ValueError('A página ainda não está pronta para leitura.')
        generation=row['generation']
        if row.get('observation_pending'):
            return
        observation_id=uuid4().hex
        row['observation_pending']=True
        row['observation']={'status':'PENDING','url':url,'adapter_version':VERSION,'observation_id':observation_id}
        try:
            task=core.ExecuteScriptAsync(READ_SCRIPT)
            from System.Windows.Forms import Timer
            timer=Timer();timer.Interval=150
            ticks=[0]
            def collect(*_):
                ticks[0]+=1
                if not task.IsCompleted and ticks[0]<40 and self.tabs.get(key) is row and row['generation']==generation:return
                timer.Stop();timer.Dispose()
                if row.get('observation_timer') is timer:
                    row['observation_timer']=None
                    row['observation_pending']=False
                if self.tabs.get(key) is not row or row['generation']!=generation:return
                try:
                    if not task.IsCompleted or task.IsFaulted or task.IsCanceled or str(core.Source)!=url:
                        raise ValueError('Leitura interrompida ou documento alterado.')
                    row['observation']=parse_observation(str(task.Result),url)
                    row['observation']['observation_id']=observation_id
                except Exception:
                    row['observation']={'status':'INCONCLUSIVE','url':url,'adapter_version':VERSION}
            timer.Tick += collect
            row['observation_timer']=timer
            timer.Start()
        except Exception:
            row['observation_pending']=False
            row['observation']={'status':'UNAVAILABLE','url':url,'adapter_version':VERSION}

    def _create(self,form,key,url):
        from Microsoft.Web.WebView2.WinForms import WebView2,CoreWebView2CreationProperties
        from Microsoft.Web.WebView2.Core import CoreWebView2PermissionState,CoreWebView2WebResourceContext
        from System.Windows.Forms import DockStyle
        if len(self.tabs)>=MAX_TABS:
            raise ValueError('Limite de três abas de navegador.')
        if not self.resize_hook:
            form.Resize += lambda *_: self._hide()
            form.Deactivate += lambda *_: self._hide_chat_overlay()
            form.Move += lambda *_: self._hide_chat_overlay()
            def dispose_overlay(*_):
                if self._chat_overlay is not None:self._chat_overlay.close()
            form.FormClosed += dispose_overlay
            self.resize_hook=True
        control=WebView2()
        props=CoreWebView2CreationProperties()
        profile=browser_profile_path()
        profile.mkdir(parents=True,exist_ok=True)
        props.UserDataFolder=str(profile)
        props.set_IsInPrivateModeEnabled(False)
        props.AreBrowserExtensionsEnabled=True
        control.CreationProperties=props
        control.Dock=getattr(DockStyle,'None')
        control.Visible=False
        row={'control':control,'status':'INITIALIZING','url':url,'ready':False,'error':'','generation':0,'observation':None,'observation_pending':False,'observation_timer':None,'observe_url':None,'visual_capture':None}
        self.tabs[key]=row
        def initialized(sender,args):
            if self.tabs.get(key) is not row:return
            if not args.IsSuccess:
                row.update(status='UNAVAILABLE',error='Falha de inicialização do WebView2.')
                control.Visible=False
                return
            try:
                core=control.CoreWebView2
                settings=core.Settings
                settings.AreHostObjectsAllowed=False
                settings.IsWebMessageEnabled=False
                settings.AreDevToolsEnabled=False
                settings.AreDefaultContextMenusEnabled=False
                settings.IsPasswordAutosaveEnabled=False
                settings.IsGeneralAutofillEnabled=False
                def starting(_,e):
                    from video_observation import clear_video
                    clear_video(row)
                    self._discard_capture(row)
                    row.pop('expected_popup',None)
                    if not allowed_navigation(e.Uri):
                        e.Cancel=True
                        row.update(status='BLOCKED',error='Navegação fora da política HTTPS.')
                    else:
                        row['generation']+=1
                        row.pop('local_motor_job',None)
                        pointer=row.pop('pointer_job',None)
                        # A navigation can begin synchronously with the queued
                        # mouse events, before the caller's next poll. Preserve
                        # that job's bounded receipt instead of inventing a failure.
                        if pointer:
                            from browser_pointer_gesture import navigation_dispatch_receipt
                            receipt=navigation_dispatch_receipt(pointer)
                            if receipt is not None:row['pointer_navigation_receipt']=receipt
                            else:row.pop('pointer_navigation_receipt',None)
                            pointer['job'].finish('TARGET_CHANGED')
                        row['virtual_cursor']=None
                        row['observation']=None
                        timer=row.get('observation_timer')
                        if timer is not None:timer.Stop();timer.Dispose();row['observation_timer']=None
                        row['observation_pending']=False
                        if str(e.Uri)!=row.get('observe_url'):row['observe_url']=None
                        if str(e.Uri)!=row.get('auto_perception_url'):row['auto_perception_url']=None
                        else:row['auto_perception_due']=0
                        row.update(status='LOADING',url=str(e.Uri),error='')
                def completed(_,e):
                    row.update(status='LOADED' if e.IsSuccess else 'NAVIGATION_FAILED',
                               url=str(core.Source),error='' if e.IsSuccess else str(e.WebErrorStatus))
                    if e.IsSuccess and row.get('observe_url')==str(core.Source):
                        self._observe(key,row)
                def resource(_,e):
                    # Block syntactically non-public targets, including local shell.
                    # This is not a DNS/IP firewall; network isolation is still pending.
                    uri=str(e.Request.Uri)
                    if not allowed_navigation(uri) and not uri.startswith(('data:','blob:')):
                        e.Response=core.Environment.CreateWebResourceResponse(None,403,'Blocked','Content-Type: text/plain')
                def popup(_,e):
                    # All unexpected popups remain blocked. For a verified own-cursor
                    # click, route only the exact requested public destination here.
                    e.Handled=True
                    pending=row.pop('expected_popup',None)
                    if not isinstance(pending,dict) or not native_authority_live(pending.get('command_authority')):
                        return
                    if not popup_matches(pending,str(e.Uri),str(core.Source),row['generation'],
                            active=self.active==key and row['control'].Visible,
                            user_initiated=bool(e.IsUserInitiated)):
                        return
                    if not native_authority_live(pending.get('command_authority')):return
                    core.Navigate(str(e.Uri))
                def permission(_,e):
                    e.State=CoreWebView2PermissionState.Deny
                def download(_,e):
                    e.Cancel=True
                def external(_,e):
                    e.Cancel=True
                def source_changed(_,e):
                    from video_observation import clear_video
                    clear_video(row)
                    self._discard_capture(row)
                    # History API changes may not produce NavigationCompleted.
                    # Publish the current address without transferring consent.
                    source = str(core.Source)
                    if row['status']=='LOADED' and allowed_navigation(source):
                        row['url'] = source
                    if row.get('auto_perception_url') and str(core.Source)!=row['auto_perception_url']:row['auto_perception_url']=None
                    if row.get('observe_url') and str(core.Source)!=row['observe_url']:
                        row['observe_url']=None
                        row['observation']=None
                        row['generation']+=1
                        timer=row.get('observation_timer')
                        if timer is not None:timer.Stop();timer.Dispose();row['observation_timer']=None
                        row['observation_pending']=False
                core.SourceChanged += source_changed
                core.NavigationStarting += starting
                core.FrameNavigationStarting += lambda _,e: setattr(e,'Cancel',True) if not allowed_navigation(e.Uri) else None
                core.NavigationCompleted += completed
                core.AddWebResourceRequestedFilter('*',CoreWebView2WebResourceContext.All)
                core.WebResourceRequested += resource
                core.NewWindowRequested += popup
                core.PermissionRequested += permission
                core.DownloadStarting += download
                core.LaunchingExternalUriScheme += external
                row['ready']=True
                core.Navigate(row['url'])
            except Exception as exc:
                row.update(status='UNAVAILABLE',error='Falha ao configurar isolamento: '+type(exc).__name__)
                control.Visible=False
                row['ready']=False
        control.CoreWebView2InitializationCompleted += initialized
        try:
            form.Controls.Add(control)
            from Microsoft.Web.WebView2.Core import CoreWebView2Environment, CoreWebView2EnvironmentOptions
            from System.Windows.Forms import Timer
            options=CoreWebView2EnvironmentOptions()
            options.AreBrowserExtensionsEnabled=True
            environment=CoreWebView2Environment.CreateAsync(None,str(profile),options)
            timer=Timer()
            timer.Interval=50
            row['environment_timer']=timer
            started=time.monotonic()
            def finish_environment(*_):
                if not environment.IsCompleted and time.monotonic()-started<20 and self.tabs.get(key) is row:
                    return
                timer.Stop();timer.Dispose()
                row.pop('environment_timer',None)
                if self.tabs.get(key) is not row:return
                try:
                    if not environment.IsCompleted or environment.IsFaulted or environment.IsCanceled:
                        raise RuntimeError('Ambiente WebView2 indisponível.')
                    controller=environment.Result.CreateCoreWebView2ControllerOptions()
                    controller.IsInPrivateModeEnabled=False
                    control.EnsureCoreWebView2Async(environment.Result,controller)
                except Exception as exc:
                    row.update(status='UNAVAILABLE',error='Falha no perfil WebView2: '+type(exc).__name__)
                    control.Visible=False
            timer.Tick += finish_environment
            timer.Start()
        except Exception:
            self._close(key)
            raise
        return row

    def _on_ui(self,form,action,key,payload,*,command_authority=None):
        if needs_native_authority(action,payload) and not native_authority_live(command_authority):
            return {'ok':False,'status':'AUTHORIZATION_REQUIRED'}
        from System.Drawing import Rectangle
        if action=='video_sample':
            from video_observation import sample
            return sample(self,key,payload)
        if action=='status_all':
            return {'ok':True,'tabs':[{'id':k,'status':v['status'],'url':v['url']} for k,v in self.tabs.items()]}
        if action=='active_context':
            row=self.tabs.get(self.active)
            if row is None or not row.get('ready') or not row['control'].Visible:
                return {'ok':True,'scope':'NONE'}
            result={'ok':True,'scope':'INTERNAL_BROWSER','tab_id':self.active,
                    'url':str(row['control'].CoreWebView2.Source),'generation':row['generation'],
                    'status':row['status']}
            try:
                from System.Drawing import Point
                control=row['control'];p=control.PointToScreen(Point(0,0))
                result['screen_rect']=[int(p.X),int(p.Y),int(p.X)+int(control.ClientSize.Width),int(p.Y)+int(control.ClientSize.Height)]
            except Exception:pass
            return result
        if action in ('pointer_job_start','pointer_job_poll'):
            from browser_pointer_gesture import PointerJob
            row=self.tabs.get(self.active)
            args=payload if isinstance(payload,dict) else {}
            if action=='pointer_job_poll':
                from browser_pointer_gesture import read_navigation_dispatch_receipt
                origin=self.tabs.get(key)
                if origin is not None:
                    receipt=read_navigation_dispatch_receipt(origin.get('pointer_navigation_receipt'),args)
                    if receipt is not None:return receipt
            if (row is None or key!=self.active or not row.get('ready') or
                    row.get('status')!='LOADED' or not row['control'].Visible):
                return {'ok':False,'status':'TARGET_CHANGED'}
            core=row['control'].CoreWebView2
            url=str(core.Source);generation=row['generation']
            if (not allowed_navigation(url) or args.get('expected_url')!=url or args.get('expected_generation')!=generation):
                return {'ok':False,'status':'TARGET_CHANGED'}
            old=row.get('pointer_job')
            if action=='pointer_job_start':
                if old and old['job'].result is None:return {'ok':False,'status':'BUSY'}
                if not native_authority_live(command_authority):return {'ok':False,'status':'AUTHORIZATION_REQUIRED'}
                job=PointerJob(self,key,row,core,url,generation,args,command_authority=command_authority)
                request_id=uuid4().hex
                row.pop('pointer_navigation_receipt',None)
                row['pointer_job']={'id':request_id,'job':job}
                return {'ok':True,'status':'PENDING','request_id':request_id}
            if not old or old['id']!=args.get('request_id'):return {'ok':False,'status':'TARGET_CHANGED'}
            return old['job'].result or {'ok':True,'status':'PENDING'}
        if action in ('local_motor_start','local_motor_poll'):
            from browser_local_motor import script_for, valid_point
            import json
            row=self.tabs.get(self.active)
            args=payload if isinstance(payload,dict) else {}
            if (row is None or key!=self.active or not row.get('ready')
                    or row.get('status')!='LOADED' or not row['control'].Visible):
                return {'ok':False,'status':'TARGET_CHANGED'}
            core=row['control'].CoreWebView2
            url=str(core.Source);generation=row['generation']
            if (not allowed_navigation(url) or args.get('expected_url')!=url
                    or args.get('expected_generation')!=generation):
                return {'ok':False,'status':'TARGET_CHANGED'}
            if action=='local_motor_start':
                if args.get('authorized') is not True:return {'ok':False,'status':'AUTHORIZATION_REQUIRED'}
                mode=args.get('mode')
                current=row.get('local_motor_job')
                if current and not current['task'].IsCompleted and time.monotonic()-current['started']<8:
                    return {'ok':False,'status':'BUSY'}
                if mode=='cursor_move':
                    if not valid_point(args):return {'ok':False,'status':'INVALID_POINT'}
                    if not native_authority_live(command_authority):return {'ok':False,'status':'AUTHORIZATION_REQUIRED'}
                    task=core.CallDevToolsProtocolMethodAsync('Input.dispatchMouseEvent',
                        json.dumps({'type':'mouseMoved','x':args['x'],'y':args['y'],'button':'none','buttons':0}))
                else:
                    script=script_for(mode,url,args)
                    if needs_native_authority(action,args) and not native_authority_live(command_authority):
                        return {'ok':False,'status':'AUTHORIZATION_REQUIRED'}
                    task=core.ExecuteScriptAsync(script)
                request_id=uuid4().hex
                row['local_motor_job']={'id':request_id,'url':url,'generation':generation,
                    'mode':mode,'started':time.monotonic(),'task':task,
                    'point':{k:args[k] for k in ('x','y','width','height')} if mode=='cursor_move' else None}
                return {'ok':True,'status':'PENDING','request_id':request_id}
            job=row.get('local_motor_job')
            if not job or job['id']!=args.get('request_id') or job['url']!=url or job['generation']!=generation:
                return {'ok':False,'status':'TARGET_CHANGED'}
            task=job['task']
            if time.monotonic()-job['started']>8:
                row.pop('local_motor_job',None)
                return {'ok':False,'status':'TIMEOUT'}
            if not task.IsCompleted:return {'ok':True,'status':'PENDING'}
            row.pop('local_motor_job',None)
            if task.IsFaulted or task.IsCanceled:return {'ok':False,'status':'UNAVAILABLE'}
            if job['mode']=='cursor_move':
                # CDP acknowledged dispatch, not an OS pointer movement.
                row['virtual_cursor']=job['point']
                return {'ok':True,'status':'CURSOR_DISPATCHED','point':job['point']}
            data=json.loads(str(task.Result))
            if not isinstance(data,dict):return {'ok':False,'status':'UNAVAILABLE'}
            # The actual current marker rectangle is the source of truth.
            # Do not replace it with the last requested CDP position.
            return {'ok':True,**data}
        if action in ('visible_read_start','visible_read_poll'):
            # A fresh, read-only viewport sample. No synchronous wait on GUI thread.
            row=self.tabs.get(self.active)
            args=payload if isinstance(payload,dict) else {}
            if (row is None or key!=self.active or not row.get('ready')
                    or row.get('status')!='LOADED' or not row['control'].Visible):
                return {'ok':False,'status':'TARGET_CHANGED','error':'A aba visível mudou ou não está pronta.'}
            core=row['control'].CoreWebView2
            url=str(core.Source)
            generation=row['generation']
            if (not allowed_navigation(url) or args.get('expected_url')!=url
                    or args.get('expected_generation')!=generation):
                return {'ok':False,'status':'TARGET_CHANGED','error':'A identidade da página mudou.'}
            if action=='visible_read_start':
                if args.get('authorized') is not True:
                    return {'ok':False,'status':'AUTHORIZATION_REQUIRED'}
                from browser_perceptual_fusion import LAYOUT_SCRIPT
                request_id=uuid4().hex
                row['visible_read_job']={'id':request_id,'url':url,'generation':generation,
                    'started':time.monotonic(),'structure_only':args.get('structure_only') is True,'task':core.ExecuteScriptAsync(LAYOUT_SCRIPT)}
                return {'ok':True,'status':'PENDING','request_id':request_id}
            job=row.get('visible_read_job')
            if (not job or job['id']!=args.get('request_id') or job['url']!=url
                    or job['generation']!=generation):
                return {'ok':False,'status':'TARGET_CHANGED'}
            task=job['task']
            if time.monotonic()-job['started']>8:
                row.pop('visible_read_job',None)
                return {'ok':False,'status':'TIMEOUT'}
            if not task.IsCompleted:
                return {'ok':True,'status':'PENDING'}
            row.pop('visible_read_job',None)
            if task.IsFaulted or task.IsCanceled:
                return {'ok':False,'status':'UNAVAILABLE'}
            from browser_perceptual_fusion import parse_layout
            from browser_context_read import viewport_evidence
            layout=parse_layout(str(task.Result),url)
            if job.get('structure_only'):
                from moac_visual_codec import observed_layout_graph
                return {'ok':True,'status':'OBSERVED','graph':observed_layout_graph(layout)}
            return {'ok':True,**viewport_evidence(layout,url)}
        if action=='document_list':
            return self._document_list()
        if action=='document_query':
            return self._document_query(key,payload)
        key=tab_id(key)
        payload=payload if isinstance(payload,dict) else {}
        if action in ('show','hide'):
            rev=payload.get('revision')
            if type(rev) is not int or not 0<=rev<=2**53-1:
                raise ValueError('Revisão inválida.')
            if rev<=self.revision:return {'ok':True,'stale':True}
            self.revision=rev
            if action=='hide':
                if self.active==key:self._hide()
                return {'ok':True}
            if self.active!=key:self._hide()
            if key in self.closed:return {'ok':False,'error':'Aba já fechada.'}
            main=form.webview
            l,t,w,h=viewport_bounds(payload.get('rect'),main.ClientSize.Width,main.ClientSize.Height)
            row=self.tabs.get(key)
            if row is None:row=self._create(form,key,public_initial_url(payload.get('url')))
            self.active=key
            control=row['control']
            if (int(control.Width),int(control.Height))!=(w,h):
                was_pending=(row.get('fusion') or {}).get('status')=='PENDING'
                self._discard_capture(row)
                if was_pending:row['fusion']={'status':'LAYOUT_CHANGED','error':'Viewport redimensionado durante a análise.'}
            control.Bounds=Rectangle(main.Left+l,main.Top+t,w,h)
            if row['status']!='UNAVAILABLE':
                control.Visible=True
                control.BringToFront()
            self._update_chat_overlay(form,key,row,payload)
            return self._state(row)
        if action=='close':
            self._close(key)
            return {'ok':True}
        row=self.tabs.get(key)
        if row is None:return {'ok':False,'error':'Aba não inicializada.'}
        if action=='status':
            self._auto_perception_tick(key,row)
            self._update_chat_overlay(form,key,row,payload)
            return self._state(row)
        if action=='capture_clear':
            self._discard_capture(row)
            return self._state(row)
        if action not in ('navigate','back','forward','reload','stop','observe','observe_off','read_page','capture_viewport','capture_preview','fuse_viewport','perception_auto_on','perception_auto_off','hit_test_sample','extension_install'):
            raise ValueError('Operação não permitida.')
        if self.active!=key or not row['ready']:
            return {'ok':False,'error':'Aba precisa estar ativa e inicializada.'}
        core=row['control'].CoreWebView2
        if action=='extension_install':
            from System.Windows.Forms import FolderBrowserDialog, DialogResult, MessageBox, MessageBoxButtons
            job=row.get('extension_job')
            if job is not None and not job.IsCompleted:
                return self._state(row)
            dialog=FolderBrowserDialog()
            try:
                dialog.Description='Escolha a pasta da extensão confiável, contendo manifest.json.'
                if dialog.ShowDialog(form)!=DialogResult.OK:
                    return self._state(row)
                folder=Path(str(dialog.SelectedPath))
            finally:
                dialog.Dispose()
            if not (folder/'manifest.json').is_file():
                return {'ok':False,'error':'A pasta precisa conter manifest.json.'}
            if MessageBox.Show(form,'A extensão poderá ler e alterar páginas deste perfil. Instalar somente se você confia na origem.','BRAINNET · Extensão',MessageBoxButtons.OKCancel)!=DialogResult.OK:
                return self._state(row)
            if self.tabs.get(key) is not row or not row['ready']:
                return {'ok':False,'error':'A aba foi encerrada.'}
            row['extension_job']=core.Profile.AddBrowserExtensionAsync(str(folder))
            return self._state(row)
        if action=='hit_test_sample':
            from browser_perceptual_fusion import hit_test_sample
            capture_id=payload.get('capture_id')
            fusion=row.get('fusion') or {}
            if fusion.get('capture_id')!=capture_id or self._visual_snapshot(key,row,capture_id) is None:
                return {'ok':False,'error':'Observação indisponível ou expirada.'}
            return {'ok':True,**hit_test_sample(fusion,payload.get('x'),payload.get('y'))}
        if action=='perception_auto_on':
            if payload.get('authorized') is not True or row['status']!='LOADED' or not allowed_navigation(str(core.Source)):
                raise PermissionError('Autorize a percepção desta página pública carregada.')
            row['auto_perception_url']=str(core.Source)
            row['auto_perception_due']=0
            self._auto_perception_tick(key,row)
            return self._state(row)
        if action=='perception_auto_off':
            row['auto_perception_url']=None
            action='observe_off'
        if action=='fuse_viewport':
            if 'expected_url' in payload or 'expected_generation' in payload:
                if str(core.Source)!=payload.get('expected_url') or row['generation']!=payload.get('expected_generation'):
                    return {'ok':False,'status':'TARGET_CHANGED'}
            self._start_fusion(key,row,payload)
            return self._state(row)
        if action=='capture_viewport':
            if self._fusion_job is not None:raise ValueError('Fusão em andamento.')
            self._capture_viewport(key,row,payload)
            return self._state(row)
        if action=='capture_preview':
            snapshot=self._visual_snapshot(key,row,payload.get('capture_id'))
            if snapshot is None:return {'ok':False,'error':'Captura expirada, revogada ou indisponível.'}
            return {'ok':True,'capture_id':snapshot['capture_id'],'preview':snapshot['preview']}
        if action=='read_page':
            obs=row.get('observation') or {}
            if obs.get('observation_id')!=payload.get('observation_id') or not row.get('observe_url') or str(core.Source)!=obs.get('url') or row['status']!='LOADED':
                return {'ok':False,'error':'Observação desatualizada; leia a página novamente.'}
            return {'ok':True,**observation_page(obs,payload.get('query',''),payload.get('section',''),payload.get('page',0))}
        if action=='observe_off':
            row['auto_perception_url']=None
            self._discard_capture(row)
            row['observe_url']=None
            row['generation']+=1
            timer=row.get('observation_timer')
            if timer is not None:timer.Stop();timer.Dispose();row['observation_timer']=None
            row['observation_pending']=False
            row['observation']=None
        elif action=='observe':
            self._observe(key,row)
            row['observe_url']=str(core.Source)
        elif action=='navigate':
            if 'expected_url' in payload or 'expected_generation' in payload:
                if (self.active!=key or row['status']!='LOADED' or not row['control'].Visible or str(core.Source)!=payload.get('expected_url')
                        or row['generation']!=payload.get('expected_generation')):
                    return {'ok':False,'error':'O contexto da aba mudou antes da navegação.'}
            url=public_initial_url(payload.get('url'))
            core.Navigate(url)
            row.update(status='LOADING',url=url,error='')
        elif action=='back' and core.CanGoBack:core.GoBack()
        elif action=='forward' and core.CanGoForward:core.GoForward()
        elif action=='reload':core.Reload()
        elif action=='stop':core.Stop()
        return self._state(row)

    @staticmethod
    def _authorized_document(row):
        obs=row.get('observation') or {}
        if not row.get('ready') or row.get('status')!='LOADED' or obs.get('status')!='OBSERVED' or not obs.get('observation_id'):
            return None
        source=str(row['control'].CoreWebView2.Source)
        if row.get('observe_url')!=source or obs.get('url')!=source:
            return None
        return obs

    def _document_list(self):
        result=[]
        for key,row in self.tabs.items():
            obs=self._authorized_document(row)
            if obs is not None:
                result.append({'id':key,**observation_summary(obs)})
        return {'ok':True,'documents':result}

    def _document_query(self,key,payload):
        if key is None:
            candidates=[(k,o) for k,r in self.tabs.items() if (o:=self._authorized_document(r)) is not None]
            if len(candidates)!=1:
                return {'ok':False,'status':'TARGET_REQUIRED','error':'Nenhuma ou várias páginas autorizadas. Use /pagina abas e informe o ID da página.'}
            key,obs=candidates[0]
        else:
            key=tab_id(key)
            row=self.tabs.get(key)
            obs=self._authorized_document(row) if row is not None else None
        if obs is None:
            return {'ok':False,'status':'UNAVAILABLE','error':'Leitura ausente, revogada ou desatualizada. Abra a página e clique em Ler página pública.'}
        payload=payload if isinstance(payload,dict) else {}
        result=document_evidence(obs,payload.get('query',''),payload.get('page',0))
        return {'ok':True,'tab_id':key,**result}

    def _state(self,row):
        self._expire_capture(row)
        if (row.get('visual_capture') or {}).get('status')=='EXPIRED':
            row['fusion']=None
            row['fusion_cache']=None
        core=row['control'].CoreWebView2 if row['ready'] else None
        extension=row.get('extension_job')
        extension_status=('IDLE' if extension is None else 'PENDING' if not extension.IsCompleted
                          else 'FAILED' if extension.IsFaulted or extension.IsCanceled else 'INSTALLED')
        return {'ok':True,'status':row['status'],'url':row['url'],'error':row['error'],
                'extension_status':extension_status,
                'can_back':bool(core and core.CanGoBack),'can_forward':bool(core and core.CanGoForward),
                'ready':row['ready'],'visible':bool(row['control'].Visible),'generation':row['generation'],
                'overlay_status':self._chat_overlay_status,
                'observation':observation_summary(row.get('observation')),'auto_observe':bool(row.get('observe_url')),'adapter_version':VERSION,
                'visual_capture':capture_summary(row.get('visual_capture')),'fusion':row.get('fusion'),'auto_perception':bool(row.get('auto_perception_url'))}
