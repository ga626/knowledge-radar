"""Current connection proxy configuration. No registry writes or stored credentials."""
import ctypes as ct
from ctypes import c_void_p as Ptr, c_uint32 as Dword, c_wchar_p as Str


class Connection(ct.Structure):
    _fields_ = [('detect', Dword), ('pac', Ptr), ('server', Ptr), ('exceptions', Ptr)]


class Proxy(ct.Structure):
    _fields_ = [('kind', Dword), ('server', Ptr), ('exceptions', Ptr)]


class Options(ct.Structure):
    _fields_ = [('flags', Dword), ('detect', Dword), ('pac', Str), ('reserved', Ptr),
                ('reserved_flags', Dword), ('send_credentials', Dword)]


def _strings(*pointers):
    try:
        return tuple(ct.wstring_at(p) if p else '' for p in pointers)
    finally:
        free = ct.WinDLL('kernel32').GlobalFree
        free.argtypes, free.restype = [Ptr], Ptr
        for p in pointers:
            if p:
                free(p)


def current_connection():
    api = ct.WinDLL('winhttp', use_last_error=True)
    value = Connection()
    if not api.WinHttpGetIEProxyConfigForCurrentUser(ct.byref(value)):
        if ct.get_last_error() == 2:
            return '', '', '', False
        raise OSError('windows_proxy_settings_unavailable')
    return (*_strings(value.server, value.exceptions, value.pac), bool(value.detect))


def auto_proxy(url, pac, detect):
    api = ct.WinDLL('winhttp', use_last_error=True)
    api.WinHttpOpen.restype = Ptr
    session = api.WinHttpOpen('KnowledgeRadar', 1, None, None, 0)
    if not session:
        raise OSError('proxy_resolver_unavailable')
    try:
        options = Options(2 if pac else 1, 0 if pac else 3, pac or None, None, 0, 0)
        result = Proxy()
        api.WinHttpSetTimeouts(Ptr(session), 3000, 3000, 3000, 3000)
        if not api.WinHttpGetProxyForUrl(Ptr(session), Str(url), ct.byref(options), ct.byref(result)):
            code = ct.get_last_error()
            if detect and not pac and code == 12180:  # no WPAD server advertised
                return None
            raise OSError(f'proxy_auto_config_failed:{code}')
        server, exceptions = _strings(result.server, result.exceptions)
        if result.kind == 1:
            return '', ''
        if result.kind != 3 or not server:
            raise OSError('proxy_auto_config_invalid')
        return server, exceptions
    finally:
        api.WinHttpCloseHandle(Ptr(session))
