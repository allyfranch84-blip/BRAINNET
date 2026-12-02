"""Environment-independent control concepts, grounded in native properties.

These are affordance contracts, not a dictionary of user phrases or websites.
Unknown capabilities are not treated as supported. No values are read.
"""
TARGET_ROLES=frozenset(('text_entry','button','link','selection','other'))
EDITABLE_TYPES=frozenset(('EditControl','DocumentControl','CustomControl','PaneControl'))
SELECTION_TYPES=frozenset(('TabItemControl','ComboBoxControl','CheckBoxControl','ListItemControl','TreeItemControl','RadioButtonControl'))

def text_entry_supported(row):
    if (row.get('keyboard_focusable') is not True or row.get('is_password') is not False
            or row.get('value_readonly') is True):return False
    typ=row.get('control_type',row.get('type'))
    # A standard edit exposes the input role even when a ValuePattern is
    # absent; nonstandard controls require affirmative writable evidence.
    return typ=='EditControl' or (typ in EDITABLE_TYPES and row.get('value_readonly') is False)

def roles_for(row):
    typ=row.get('control_type',row.get('type'))
    roles=['other']
    if text_entry_supported(row):roles.append('text_entry')
    if typ in ('ButtonControl','MenuItemControl'):roles.append('button')
    if typ=='HyperlinkControl':roles.append('link')
    if typ in SELECTION_TYPES:roles.append('selection')
    return roles

def matches_role(control,role):
    return role in TARGET_ROLES and role in roles_for(control)
