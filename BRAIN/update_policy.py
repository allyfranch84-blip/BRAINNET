"""Local persistent branch trust, separate from mailbox instructions."""
import os
import re
from pathlib import Path

POLICY='allyfranch84-blip/BRAINNET:review/moac-integracao-cotidiana:v1'

def automatic_updates_enabled():
    if (os.getenv('BRAINNET_CONTROL_ALLOW_RESTART')!='1'
            or os.getenv('BRAINNET_CONTROL_RELOAD_PROTOCOL')!='1'):
        return False
    local=os.getenv('LOCALAPPDATA')
    if not local:return False
    try:
        with (Path(local)/'BRAINNET'/'Supervisao'/'automatic-update.txt').open(encoding='ascii') as source:
            return source.read(128).strip()==POLICY
    except (OSError,UnicodeError):
        return False

def update_authorized(sha,approved_sha):
    return (isinstance(sha,str) and re.fullmatch('[a-f0-9]{40}',sha) is not None
            and (sha==approved_sha or automatic_updates_enabled()))
