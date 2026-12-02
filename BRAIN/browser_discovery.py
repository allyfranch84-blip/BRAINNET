"""Read-only browser discovery. Exact enumerated launch targets, no shell."""
import os
import re
from pathlib import PureWindowsPath

BROWSERS={'chrome.exe':'Chrome','msedge.exe':'Edge','thorium.exe':'Thorium',
          'brave.exe':'Brave','vivaldi.exe':'Vivaldi','firefox.exe':'Firefox','opera.exe':'Opera'}
def generic_browser_request(text):
    return isinstance(text,str) and bool(re.fullmatch(r'(?:abra|abrir|inicie|iniciar)\s+(?:(?:o|um)\s+)?navegador externo[.!]?',text.strip(),re.I))

def default_browser_label():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice') as key:
            prog=str(winreg.QueryValueEx(key,'ProgId')[0]).casefold()
    except (ImportError,OSError):return None
    for prefix,label in [('mse dge','Edge'),('msedge','Edge'),('chrome','Chrome'),('brave','Brave'),
                         ('vivaldi','Vivaldi'),('firefox','Firefox'),('thorium','Thorium'),('opera','Opera')]:
        if prog.startswith(prefix):return label
    return None

def discover_browsers(inventory=None,resolve=None,default=None):
    from intent_grounding import canonical_app
    if inventory is None:
        from causal_trajectory import DynamicAppInventory
        inventory=DynamicAppInventory().refresh_inventory()
    if resolve is None:
        from ui_motor_context import dynamic_launch_path
        resolve=dynamic_launch_path
    choices={}
    for name,entry in sorted(inventory.items()):
        if not isinstance(name,str) or not re.search(r'chrome|edge|thorium|brave|vivaldi|firefox|opera',name,re.I):continue
        target=canonical_app(name) or ' '.join(name.casefold().split())
        if target not in inventory:continue
        path,code=resolve(inventory[target])
        if code or not path:continue
        label=BROWSERS.get(PureWindowsPath(path).name.casefold())
        if not label:continue
        choices.setdefault(label,{'id':target,'label':label,'method':'VERIFIED_INVENTORY_ENTRY'})
    preferred=default if default is not None else default_browser_label()
    return {'candidates':list(choices.values()),'default':preferred,'scope':'ENUMERATED_LAUNCH_ENTRIES'}
