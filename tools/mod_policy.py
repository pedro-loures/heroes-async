"""Eligibility rules for Heroes Async verified downloads. See MOD_POLICY.md."""
import re

MAX_ARCHIVE_BYTES = 500_000
MAX_FILES = 64
MAX_FILE_BYTES = 5_000
MANIFEST = 'mod.json'
JSON_PATH = re.compile(r'(?:[\w-]+/)*[\w-]+\.json', re.ASCII)


def require(ok, message):
    if not ok:
        raise ValueError('verified_mods.json: ' + message)


def check_inventory(mod):
    size = mod['bytes']
    require(type(size) is int and 0 < size <= MAX_ARCHIVE_BYTES, 'archive size')
    files = mod['files']
    require(isinstance(files, dict) and MANIFEST in files and len(files) <= MAX_FILES,
            'file inventory')
    require(len({path.lower() for path in files}) == len(files), 'duplicate path')
    for path in files:
        require(JSON_PATH.fullmatch(path), 'invalid JSON path')


def check_tree(mod, blobs):
    prefix = '' if MANIFEST in blobs else mod['id'] + '/'
    require(set(blobs) == {prefix + path for path in mod['files']} and all(
        item['type'] == 'blob' and item['mode'] == '100644'
        and 0 < item['size'] <= MAX_FILE_BYTES for item in blobs.values()),
        mod['id'] + ' requires only reviewed JSON files')
    return prefix


def check_member(path, size):
    require(path and size <= MAX_FILE_BYTES, 'unexpected archive member')


def check_manifest(mod, info):
    require(info['version'] == mod['version'] and not info.get('depends')
            and sorted(info.get('conflicts', [])) == sorted(mod['conflicts']),
            mod['id'] + ' metadata mismatch')
