"""Stable launcher only. Publisher settings are embedded when building a release."""
from pathlib import Path
import re
import tempfile
import time
from urllib.request import urlopen

from release_check import read_catalog, available, stage
from release_verifier import pinned_verifier
from update_state import exclusive

REPOSITORY = ''
PUBLIC_KEY = b''
LAUNCHER = 1


def fetch(name):
    if not re.fullmatch(r'[\w-]+/[\w.-]+', REPOSITORY):
        raise ValueError('No release channel configured.')
    return urlopen(f'https://github.com/{REPOSITORY}/releases/latest/download/{name}',timeout=15)


def replace(path, data):
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pending = Path(tmp)/'new'
        pending.write_bytes(data)
        pending.replace(path)


class Channel:
    def __init__(self, home, target):
        self.home, self.target = home, target
        self.folder = home/'Updates'
        self.folder.mkdir(parents=True,exist_ok=True)
        self.watermark = self.folder/'revision'
        self.offer = None

    def verify(self, receipt, installed=False):
        floor = 1
        if not installed and self.watermark.exists():
            floor = max(floor,int(self.watermark.read_bytes()))
        # Expiry gates new downloads. Existing installs must still work offline.
        return read_catalog(receipt[64:],receipt[:64],trusted_keys=[pinned_verifier(PUBLIC_KEY)],
                            now=0 if installed else int(time.time()),minimum_revision=floor)

    def restore(self, digest):
        if not re.fullmatch('[a-f0-9]{64}',digest):
            raise ValueError('Invalid installed version.')
        receipt = self.folder/(digest+'.receipt')
        if receipt.stat().st_size > 1048640:
            raise ValueError('Invalid receipt.')
        _, packages = self.verify(receipt.read_bytes(),installed=True)
        pkg = packages.get((self.target.system,self.target.cpu,digest))
        if not pkg or pkg.launcher>LAUNCHER or pkg.build.component!='app' or not pkg.build.supports(self.target):
            raise ValueError('Incompatible version.')
        return pkg.build

    def check(self, active):
        self.offer = None
        with fetch('catalog.json') as stream:
            raw = stream.read(1048577)
        with fetch('catalog.sig') as stream:
            receipt = stream.read(65)
        if len(receipt)!=64:
            raise ValueError('Invalid signature.')
        receipt += raw
        with exclusive(self.folder/'catalog.lock'):
            revision, packages = self.verify(receipt)
            replace(self.watermark,str(revision).encode())
        pkg = available(packages,self.target,active,LAUNCHER)
        if pkg:
            self.offer = pkg,receipt
            return pkg.build.digest

    def download(self, digest):
        if not self.offer or self.offer[0].build.digest!=digest:
            raise ValueError('Check for updates again.')
        pkg,receipt = self.offer
        self.verify(receipt)
        with fetch('app-'+digest+'.zip') as stream:
            stage(pkg,stream,self.home,self.target,LAUNCHER,requested=True)
        self.verify(receipt)
        replace(self.folder/(digest+'.receipt'),receipt)
        return pkg.build
