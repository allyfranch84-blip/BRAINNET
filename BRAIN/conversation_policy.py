"""Conservative public-query and local-model routing; no motor authority."""
import re
import unicodedata

def public_question(text):
    if not isinstance(text,str) or not 6<=len(text)<=180:
        return False
    s=''.join(c for c in unicodedata.normalize('NFKD',text.casefold()) if not unicodedata.combining(c))
    if re.search(r'\b(?:meu|minha|meus|minhas|senha|cpf|email|endereco|arquivo|janela|monitor|tela|chat|brainnet|computador|notebook|usuario|conversa|token|chave)\b|[@/\\]|\d{5,}',s):
        return False
    return bool(re.fullmatch(r'(?:quem (?:foi|e|era)|o que (?:e|foi)|o que significa|qual a historia de) [\w .,-]{2,110}\??',s))


def choose_model(models, effort, configured):
    order={
        'FAST':('qwen2.5:1.5b','qwen3:4b-instruct','qwen2.5:7b'),
        'BALANCED':('qwen3:4b-instruct','qwen2.5:7b','qwen2.5:1.5b'),
        'DEEP':('qwen3:4b-instruct','qwen2.5:7b','qwen2.5:1.5b'),
    }.get(effort,('qwen3:4b-instruct','qwen2.5:1.5b'))
    available=set(models)
    return next((name for name in order if name in available),configured)


def conversation_seconds(effort):
    return {'FAST':45,'BALANCED':120,'DEEP':240}.get(effort,120)
