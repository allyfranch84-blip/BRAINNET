"""Canonical UI object kinds, affordances, states and relation types.

These are concepts, not pixels. Observation never authorizes action.
"""
from enum import Enum


class UIKind(str, Enum):
    WINDOW = 'Window'
    PANEL = 'Panel'
    TOOLBAR = 'Toolbar'
    TEXTBOX = 'Textbox'
    BUTTON = 'Button'
    MENU = 'Menu'
    CHAT = 'Chat'
    DOCUMENT = 'Document'
    LIST = 'List'
    TREE = 'Tree'
    TAB = 'Tab'
    VIDEOPLAYER = 'VideoPlayer'
    TIMELINE = 'Timeline'
    NOTIFICATION = 'Notification'
    DIALOG = 'Dialog'
    LINK = 'Link'
    IMAGE = 'Image'
    UNKNOWN = 'Unknown'


class Affordance(str, Enum):
    WRITE = 'write'
    PASTE = 'paste'
    CLEAR = 'clear'
    CLICK = 'click'
    PRESS = 'press'
    PLAY = 'play'
    PAUSE = 'pause'
    SEEK = 'seek'
    FULLSCREEN = 'fullscreen'
    READ = 'read'
    SELECT = 'select'
    SCROLL = 'scroll'
    EXPAND = 'expand'
    OPEN = 'open'


class ObjectState(str, Enum):
    ENABLED = 'enabled'
    DISABLED = 'disabled'
    FOCUSED = 'focused'
    EMPTY = 'empty'
    READONLY = 'readonly'
    LOADING = 'loading'
    PRESSED = 'pressed'
    OFFSCREEN = 'offscreen'


class RelationType(str, Enum):
    CONTAINED_IN = 'contained_in'
    CONNECTED_TO = 'connected_to'
    BELONGS_TO = 'belongs_to'
    HAS = 'has'


# Scene-graph roles (after ui_scene_graph._role) -> ontology kinds.
ROLE_TO_KIND = {
    'window': UIKind.WINDOW,
    'pane': UIKind.PANEL,
    'group': UIKind.PANEL,
    'custom': UIKind.PANEL,
    'toolbar': UIKind.TOOLBAR,
    'titlebar': UIKind.TOOLBAR,
    'statusbar': UIKind.TOOLBAR,
    'textbox': UIKind.TEXTBOX,
    'edit': UIKind.TEXTBOX,
    'button': UIKind.BUTTON,
    'splitbutton': UIKind.BUTTON,
    'menu': UIKind.MENU,
    'menubar': UIKind.MENU,
    'menuitem': UIKind.MENU,
    'document': UIKind.DOCUMENT,
    'list': UIKind.LIST,
    'listitem': UIKind.LIST,
    'tree': UIKind.TREE,
    'treeitem': UIKind.TREE,
    'tab': UIKind.TAB,
    'tabitem': UIKind.TAB,
    'slider': UIKind.TIMELINE,
    'progressbar': UIKind.TIMELINE,
    'thumb': UIKind.TIMELINE,
    'hyperlink': UIKind.LINK,
    'image': UIKind.IMAGE,
    'dialog': UIKind.DIALOG,
    'tooltip': UIKind.NOTIFICATION,
}

AFFORDANCES_BY_KIND = {
    UIKind.TEXTBOX: (Affordance.WRITE, Affordance.PASTE, Affordance.CLEAR),
    UIKind.BUTTON: (Affordance.CLICK, Affordance.PRESS),
    UIKind.VIDEOPLAYER: (Affordance.PLAY, Affordance.PAUSE, Affordance.SEEK, Affordance.FULLSCREEN),
    UIKind.TIMELINE: (Affordance.SEEK,),
    UIKind.DOCUMENT: (Affordance.READ, Affordance.SELECT),
    UIKind.LIST: (Affordance.SELECT, Affordance.SCROLL),
    UIKind.TREE: (Affordance.SELECT, Affordance.EXPAND),
    UIKind.LINK: (Affordance.CLICK, Affordance.OPEN),
    UIKind.TAB: (Affordance.SELECT,),
    UIKind.MENU: (Affordance.CLICK, Affordance.EXPAND),
    UIKind.IMAGE: (Affordance.CLICK,),
    UIKind.CHAT: (Affordance.READ, Affordance.SCROLL),
}


def kind_from_role(role: str) -> UIKind:
    key = str(role or 'unknown').casefold().replace('control', '').strip()
    return ROLE_TO_KIND.get(key, UIKind.UNKNOWN)


def catalog_affordances(kind: UIKind) -> tuple:
    return AFFORDANCES_BY_KIND.get(kind, ())


# Labels stay local. A visual convention cannot establish an actionable role.
ICON_HINTS = {
    'barras': 'três barras — possível menu de navegação',
    'pontos_v': 'três pontos verticais — possível menu de opções',
    'pontos_h': 'três pontos horizontais — possíveis opções ou reticências',
    'lupa': 'lupa — possível pesquisa ou ampliação',
    'zoom': 'lupa com marca interna — possível zoom',
    'lixeira': 'lixeira — possível exclusão',
    'enviar': 'avião de papel — possível envio',
    'envelope': 'envelope — possível mensagem ou envio',
    'aviao': 'avião de papel — possível envio',
    'seta': 'seta para cima — possível envio ou navegação',
    'corrente': 'elos — possível referência a link',
    'elos': 'elos — possível referência a link',
}


def control_meaning(row):
    """Expose only closed vocabulary, never arbitrary window content."""
    import re,unicodedata
    kind=kind_from_role(row.get('control_type'))
    if row.get('is_password') is not False or row.get('is_offscreen') is not False:return None
    if kind==UIKind.LINK:return 'link — leva a uma página, arquivo ou seção'
    if kind not in (UIKind.BUTTON,UIKind.MENU,UIKind.TEXTBOX):return None
    label=unicodedata.normalize('NFKD',str(row.get('name') or '')[:160].casefold())
    label=' '.join(''.join(c for c in label if not unicodedata.combining(c)).split())
    if re.search(r'\b(nao|not|never|cancelar|cancel|undo|desfazer|evitar|disable|desativar)\b',label):return None
    rules=(
        ('zoom',r'(?:zoom|ampliar|reduzir zoom|aumentar zoom|diminuir zoom|magnify)'),
        ('pesquisar',r'(?:pesquisar?|pesquisa|buscar?|busca|search|find|localizar)'),
        ('excluir',r'(?:excluir|apagar|deletar|remover|delete|remove|move to trash|mover para a lixeira)'),
        ('enviar',r'(?:enviar|send|submit)'),
        ('mais opções',r'(?:mais opcoes|mais acoes|more options|more actions|more|opcoes|overflow menu)'),
        ('menu',r'(?:(?:abrir |mostrar |open |show )?(?:menu|main menu|navigation menu|sidebar|barra lateral))'),
        ('copiar link',r'(?:copiar link|copy link)'),
        ('inserir link',r'(?:inserir link|insert link|adicionar link|add link)'),
    )
    for meaning,pattern in rules:
        if re.match('^'+pattern+r'(?:$|[\s(:…])',label):
            if kind==UIKind.TEXTBOX:return 'campo de pesquisa' if meaning=='pesquisar' else None
            return ('item de menu' if kind==UIKind.MENU else 'botão')+' — '+meaning
    if kind==UIKind.BUTTON:return 'botão de função não identificada'
    if kind==UIKind.MENU:return 'menu ou item de menu'
