"""User-invoked local editing helpers, no inference or persistent collection."""
import os

def read_clipboard():
    if os.name!='nt':return {'ok':False,'status':'UNAVAILABLE'}
    try:
        import win32clipboard as cb
        cb.OpenClipboard()
        try:
            if not cb.IsClipboardFormatAvailable(cb.CF_UNICODETEXT):
                return {'ok':False,'status':'NO_TEXT'}
            text=cb.GetClipboardData(cb.CF_UNICODETEXT)
            if not isinstance(text,str) or len(text)>100000:
                return {'ok':False,'status':'INVALID_TEXT'}
            return {'ok':True,'text':text}
        finally:cb.CloseClipboard()
    except Exception:return {'ok':False,'status':'UNAVAILABLE'}

def valid_word(word):
    return isinstance(word,str) and 1<=len(word)<=64 and all(c.isalpha() or c in "-'" for c in word) and any(c.isalpha() for c in word)

def spelling_suggestions(word):
    if not valid_word(word):return {'ok':False,'status':'INVALID_WORD','suggestions':[]}
    if os.name!='nt':return {'ok':False,'status':'UNAVAILABLE','suggestions':[]}
    try:return _windows_suggestions(word)
    except Exception:return {'ok':False,'status':'UNAVAILABLE','suggestions':[]}

def _windows_suggestions(word):
    # Windows Spell Checking API (spellcheck.h). Explicit minimal interface
    # declarations preserve the COM vtable order. Only one word is passed.
    from ctypes import POINTER,c_void_p,c_wchar_p,c_ulong,c_long,byref,wstring_at,windll
    import comtypes
    from comtypes import GUID,IUnknown,COMMETHOD,HRESULT
    from comtypes.client import CreateObject

    class IEnumString(IUnknown):
        _iid_=GUID('{00000101-0000-0000-C000-000000000046}')
        _methods_=[
            COMMETHOD([],HRESULT,'Next',(['in'],c_ulong,'count'),
                (['in'],POINTER(c_void_p),'strings'),(['in'],POINTER(c_ulong),'fetched'))]
    class ISpellChecker(IUnknown):
        _iid_=GUID('{B6FD0B71-E2BC-4653-8D05-F197E412770B}')
        _methods_=[
            COMMETHOD([],HRESULT,'get_LanguageTag',(['out'],POINTER(c_void_p),'value')),
            COMMETHOD([],HRESULT,'Check',(['in'],c_wchar_p,'text'),(['out'],POINTER(c_void_p),'value')),
            COMMETHOD([],HRESULT,'Suggest',(['in'],c_wchar_p,'word'),(['out'],POINTER(POINTER(IEnumString)),'value'))]
    class ISpellCheckerFactory(IUnknown):
        _iid_=GUID('{8E018A9D-2415-4677-BF08-794EA61F94BB}')
        _methods_=[
            COMMETHOD([],HRESULT,'get_SupportedLanguages',(['out'],POINTER(POINTER(IEnumString)),'value')),
            COMMETHOD([],HRESULT,'IsSupported',(['in'],c_wchar_p,'language'),(['out'],POINTER(c_long),'value')),
            COMMETHOD([],HRESULT,'CreateSpellChecker',(['in'],c_wchar_p,'language'),(['out'],POINTER(POINTER(ISpellChecker)),'value'))]
    # pywebview bridge invocations may be on different worker threads.
    comtypes.CoInitialize()
    factory=checker=enum=None
    try:
        factory=CreateObject(GUID('{7AB36653-1796-484B-BDFA-E74F1DB7C1DC}'),interface=ISpellCheckerFactory)
        if not factory.IsSupported('pt-BR'):
            return {'ok':False,'status':'DICTIONARY_UNAVAILABLE','suggestions':[]}
        checker=factory.CreateSpellChecker('pt-BR')
        enum=checker.Suggest(word)
        values=[]
        free=windll.ole32.CoTaskMemFree;free.argtypes=[c_void_p];free.restype=None
        for _ in range(8):
            raw=c_void_p();count=c_ulong()
            try:
                enum.Next(1,byref(raw),byref(count))
                if not count.value or not raw.value:break
                text=wstring_at(raw.value)
                if valid_word(text) and text!=word and text not in values:values.append(text)
            finally:
                if raw.value:free(raw)
        return {'ok':True,'status':'OBSERVED','suggestions':values[:5]}
    finally:
        enum=checker=factory=None
        comtypes.CoUninitialize()
