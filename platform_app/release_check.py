"""Offline release checks. Trust roots come from the bootstrap, never the feed."""
from dataclasses import dataclass
import hashlib
import json
import re
from pathlib import Path
import tempfile

from update_state import Build


@dataclass(frozen=True)
class Package:
    build: Build
    size: int
    launcher: int


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Repeated release field.')
        result[key] = value
    return result


def read_catalog(raw, signature, *, trusted_keys, now, minimum_revision):
    """Verify exact bytes before parsing. Each pinned verifier returns True on success."""
    if not raw or len(raw) > 1024*1024 or len(signature) != 64:
        raise ValueError('Invalid release metadata.')
    if not any(verify(signature, raw) is True for verify in trusted_keys):
        raise ValueError('Could not verify the publisher.')
    doc = json.loads(raw.decode('utf-8'), object_pairs_hook=_unique)
    if (not isinstance(doc, dict) or set(doc) != {'revision','expires','packages'}
            or type(doc['revision']) is not int or doc['revision'] < minimum_revision
            or type(doc['expires']) is not int or doc['expires'] <= now
            or not isinstance(doc['packages'], list)):
        raise ValueError('Invalid or expired release list.')
    packages = {}
    sequences = set()
    for row in doc['packages']:
        if not isinstance(row, dict) or set(row) != {
                'digest','component','system','cpu','minimum','sequence','engine_id','size','launcher'}:
            raise ValueError('Incomplete release record.')
        minimum = row['minimum']
        if (not all(isinstance(row[k], str) for k in ('digest','component','system','cpu','engine_id'))
                or not re.fullmatch('[a-f0-9]{64}', row['digest'])
                or row['component'] not in ('app','engine')
                or row['system'] not in ('Windows','macOS')
                or row['cpu'] not in ('x86_64','arm64')
                or not isinstance(minimum, list) or len(minimum) not in (2,3)
                or not all(type(v) is int and 0 <= v <= 65535 for v in minimum)
                or not all(type(row[k]) is int and row[k] > 0 for k in ('size','sequence','launcher'))
                or row['size'] >= 2**31
                or (row['component'] == 'app' and row['engine_id'])
                or (row['component'] == 'engine' and not re.fullmatch(r'[A-Za-z0-9_.-]{1,128}', row['engine_id']))):
            raise ValueError('Invalid release record.')
        build = Build(row['digest'],row['component'],row['system'],row['cpu'],
                      tuple(minimum),row['sequence'],row['engine_id'])
        # One app archive can have separate OS requirements for each target.
        identity = (build.system,build.cpu,build.digest)
        version = (build.system,build.cpu,build.component,build.engine_id,build.sequence)
        if identity in packages or version in sequences:
            raise ValueError('Ambiguous release records.')
        sequences.add(version)
        packages[identity] = Package(build,row['size'],row['launcher'])
    return doc['revision'], packages


def available(packages, target, installed, launcher):
    """Only consider app changes. Discovery never requests an artifact."""
    return max((p for p in packages.values() if p.build.component == 'app'
                and p.build.supports(target) and p.launcher <= launcher
                and p.build.sequence > installed.sequence),
               key=lambda p: p.build.sequence, default=None)


def stage(package, source, home, target, launcher, *, requested):
    """Copy bytes supplied by the delivery layer into a digest-addressed cache."""
    if not requested:
        raise ValueError('Choose Update before transferring a package.')
    if not re.fullmatch('[0-9a-f]{64}',package.build.digest) or not 0 < package.size < 2**31:
        raise ValueError('Invalid update identity.')
    if not package.build.supports(target) or package.launcher > launcher:
        raise ValueError('This version does not support this computer.')
    cache = Path(home)/'Updates'/'packages'
    cache.mkdir(exist_ok=True, parents=True)
    final = cache/package.build.digest
    digest = hashlib.sha256()
    remaining = package.size
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        pending = Path(tmp)/'pending'
        with pending.open('xb') as out:
            while remaining:
                block = source.read(min(remaining, 1024*1024))
                if not block or len(block) > remaining:
                    raise ValueError('Incomplete update. Please try again.')
                out.write(block)
                digest.update(block)
                remaining -= len(block)
            if source.read(1) or digest.hexdigest() != package.build.digest:
                raise ValueError('The update did not match the signed release.')
        pending.replace(final)
    return final
