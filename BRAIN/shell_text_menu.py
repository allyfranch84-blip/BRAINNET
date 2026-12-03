"""Native text menus restricted to the trusted local shell WebView2.

No clipboard bridge, no model inference, no remote browser menu changes.
Spelling suggestions come from the installed Chromium/Windows dictionaries.
"""
from urllib.parse import urlsplit

def same_shell(source,expected):
    try:
        a,b=urlsplit(str(source)),urlsplit(expected)
        return (a.scheme,a.hostname,a.port)==(b.scheme,b.hostname,b.port) and not a.username and not a.password
    except (ValueError,TypeError):return False

def configure_text_menu(core,shell_url):
    if not same_shell(core.Source,shell_url):return None
    def context_menu(_,event):
        # Leave native editing and spelling commands available. No context
        # menus in an unrelated page if the shell navigates away.
        try:
            target=event.ContextMenuTarget
            if not same_shell(core.Source,shell_url) or not (target.IsEditable or target.HasSelection):
                event.Handled=True
        except Exception:event.Handled=True
    core.ContextMenuRequested+=context_menu
    try:
        core.Settings.AreDevToolsEnabled=False
        core.Settings.AreDefaultContextMenusEnabled=True
    except Exception:
        core.ContextMenuRequested-=context_menu
        raise
    return context_menu

def attach_shell_text_menu(window,shell_url,logger):
    installed={}
    def configure(*_):
        try:
            form=getattr(window,'native',None)
            if form is None or form.IsDisposed:return
            from System import Action
            def work():
                try:
                    if form.IsDisposed:return
                    core=form.webview.CoreWebView2
                    if core is None or not same_shell(core.Source,shell_url):return
                    if installed.get('core')==core:
                        core.Settings.AreDevToolsEnabled=False
                        core.Settings.AreDefaultContextMenusEnabled=True
                        return
                    handler=configure_text_menu(core,shell_url)
                    if handler is not None:
                        installed.update(core=core,handler=handler)
                        logger.info('[SHELL_TEXT_MENU] native editing enabled')
                except Exception as exc:
                    logger.warning('[SHELL_TEXT_MENU] unavailable: %s',type(exc).__name__)
            if form.InvokeRequired:form.BeginInvoke(Action(work))
            else:work()
        except Exception as exc:
            logger.warning('[SHELL_TEXT_MENU] host unavailable: %s',type(exc).__name__)
    # pywebview configures its WebView2 itself during initialization; apply
    # after initialization, and again on subsequent shell loads if necessary.
    window.events.shown+=configure
    window.events.loaded+=configure
