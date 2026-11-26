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
