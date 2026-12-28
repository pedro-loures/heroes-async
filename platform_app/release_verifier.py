"""Verify release catalogs with the bootstrap's bundled OpenSSL 3 library."""
import ctypes as ct
from pathlib import Path
import sys


def library_path():
    # Only use the interpreter's own library, never a filename from an update.
    base = Path(sys.base_prefix)
    if sys.platform == 'darwin':
        return base/'lib/libcrypto.3.dylib'
    if sys.platform == 'win32':
        return base/'DLLs/libcrypto-3.dll'
    raise OSError('Unsupported desktop runtime.')


def pinned_verifier(public_key):
    if type(public_key) is not bytes or len(public_key) != 32:
        raise ValueError('Invalid release public key.')
    library = library_path()
    if not library.is_absolute() or not library.is_file():
        raise OSError('The installed verification library is unavailable.')
    api = ct.CDLL(str(library))
    ptr, size = ct.c_void_p, ct.c_size_t
    for name, result, args in (
        ('EVP_PKEY_new_raw_public_key_ex', ptr, [ptr,ct.c_char_p,ptr,ptr,size]),
        ('EVP_PKEY_free', None, [ptr]),
        ('EVP_MD_CTX_new', ptr, []),
        ('EVP_MD_CTX_free', None, [ptr]),
        ('EVP_DigestVerifyInit', ct.c_int, [ptr,ptr,ptr,ptr,ptr]),
        ('EVP_DigestVerify', ct.c_int, [ptr,ptr,size,ptr,size]),
    ):
        fn = getattr(api,name)
        fn.restype = result
        fn.argtypes = args

    def verify(signature, data):
        if type(signature) is not bytes or len(signature) != 64 or type(data) is not bytes:
            return False
        key = api.EVP_PKEY_new_raw_public_key_ex(None,b'ED25519',None,public_key,len(public_key))
        if not key:
            return False
        try:
            ctx = api.EVP_MD_CTX_new()
            if not ctx:
                return False
            try:
                if api.EVP_DigestVerifyInit(ctx,None,None,None,key) != 1:
                    return False
                return api.EVP_DigestVerify(ctx,signature,len(signature),data,len(data)) == 1
            finally:
                api.EVP_MD_CTX_free(ctx)
        finally:
            api.EVP_PKEY_free(key)
    return verify
