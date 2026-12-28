"""Remember a login using Windows DPAPI or the Mac login Keychain."""
import ctypes as ct
from ctypes import wintypes as wt
import os,uuid
from engine import HOME, MAC

def keychain():
    from mac_keychain import Keychain
    return Keychain(FILE.stem)

FILE=HOME/'pilot-login.dpapi'
class Blob(ct.Structure):
    _fields_=[('size',wt.DWORD),('data',ct.c_void_p)]

def protect(raw,decode=False):
    buf=ct.create_string_buffer(raw)
    data=Blob(len(raw),ct.cast(buf,ct.c_void_p))
    out=Blob()
    lib=ct.WinDLL('crypt32',use_last_error=True)
    fn=lib.CryptUnprotectData if decode else lib.CryptProtectData
    if not fn(ct.byref(data),None,None,None,None,1,ct.byref(out)):
        raise ct.WinError(ct.get_last_error())
    try:return ct.string_at(out.data,out.size)
    finally:
        ct.memset(out.data,0,out.size)
        ct.windll.kernel32.LocalFree(ct.c_void_p(out.data))

def remember(key):
    if MAC:return keychain().remember(key)
    FILE.parent.mkdir(parents=True,exist_ok=True)
    temp=FILE.with_suffix('.'+uuid.uuid4().hex)
    temp.write_bytes(protect(key.encode('ascii')))
    os.replace(temp,FILE)

def load():
    if MAC:return keychain().load()
    if FILE.exists():return protect(FILE.read_bytes(),True).decode('ascii')

def forget():
    if MAC:return keychain().forget()
    FILE.unlink(missing_ok=True)
