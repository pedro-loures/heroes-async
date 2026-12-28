"""Per-account chat relay. Only plain text crosses the engine boundary."""
from contextlib import contextmanager
from datetime import datetime
from threading import Event,Thread,Lock
import json,re,uuid

def engine_name(name):
    return ''.join(c if c.isprintable() and c not in '{}' else '_' for c in name)



class Bridge:
    def __init__(self,client,game):
        self.client=client
        if not re.fullmatch('[a-z0-9-]{1,48}',game):raise ValueError('Invalid game ID.')
        self.path='/matches/'+game+'/chat'
        self.folder=client.folder/'Chat'/game/uuid.uuid4().hex
        self.folder.mkdir(parents=True)
        self.inbox=self.folder/'incoming'
        self.cursor=self.delivered=0
        self.echo=set()

    def transfer(self):
        self.echo.update(flush(self.client,self.folder))
        if self.inbox.exists():return
        if self.delivered:
            self.client.fetch(self.path,json.dumps(dict(seen=self.delivered)).encode())
            self.delivered=0
        suffix='?after='+str(self.cursor) if self.cursor else ''
        page=json.loads(self.client.fetch(self.path+suffix)[0])
        username=self.folder/'username'
        if not username.exists() and page.get('username'):
            tmp=self.folder/'username.tmp'
            tmp.write_bytes(engine_name(page['username']).encode('utf8'))
            tmp.replace(username)
        rows=page['messages']
        if not rows:return
        lines=[]
        for row in rows if self.cursor else rows[-8:]:
            if row['id'] in self.echo:continue
            # No control characters, line delimiters or engine markup from chat.
            text=''.join(c if c.isprintable() and c not in '{}' else ' ' for c in row['body'])
            lines.extend([str(row['seat'])+'\t'+engine_name(row.get('username') or 'Player '+str(row['seat']+1)),datetime.fromtimestamp(row['sent']).strftime('%H:%M'),text])
        if lines:
            tmp=self.folder/'incoming.tmp'
            tmp.write_bytes(('\n'.join(lines)+'\n').encode('utf8'))
            tmp.replace(self.inbox)
            self.delivered=rows[-1]['id']
        self.cursor=rows[-1]['id']
        self.echo={i for i in self.echo if i>self.cursor}


def flush(client,folder):
    ids=[]
    for item in sorted(folder.glob('*.send'),key=lambda p:int(p.stem)):
        body=item.read_text(encoding='utf8').strip()
        if not body or body.startswith(('/','!','@')) or len(body.encode('utf-16-le'))>2000:
            item.unlink()
            continue
        nonce=str(uuid.uuid5(uuid.UUID(folder.name),item.stem))
        packet=json.dumps(dict(body=body,nonce=nonce)).encode()
        result=json.loads(client.fetch('/matches/'+folder.parent.name+'/chat',packet)[0])
        ids.append(result['id'])
        item.unlink()
    return ids


def cleanup(folder):
    for name in ('incoming','incoming.tmp','username','username.tmp'):
        (folder/name).unlink(missing_ok=True)
    try:folder.rmdir()
    except OSError:pass  # Offline sends remain queued for the next lobby sync.


def retry(client):
    if not hasattr(client,'folder'):return
    base=client.folder/'Chat'
    if not base.exists():return
    def work():
        try:
            for folder in base.glob('*/*'):
                if not re.fullmatch('[a-z0-9-]{1,48}',folder.parent.name) or not re.fullmatch('[a-f0-9]{32}',folder.name):continue
                with active_lock:
                    if folder in active:continue
                    active.add(folder)
                try:
                    flush(client,folder)
                    cleanup(folder)
                finally:
                    with active_lock:active.discard(folder)
        except Exception:
            pass  # Leave files in place for the next sync.
    Thread(target=work,daemon=True).start()


active=set()
active_lock=Lock()


@contextmanager
def session(client,game):
    stop=Event()
    try:
        with active_lock:
            bridge=Bridge(client,game)
            active.add(bridge.folder)
    except (OSError,ValueError):
        yield None
        return
    def work():
        try:
            while not stop.is_set():
                try:bridge.transfer()
                except Exception:pass  # A failed request keeps its cursor and stable submission ID.
                stop.wait(3)
            try:flush(client,bridge.folder)
            except Exception:pass
            cleanup(bridge.folder)
        finally:
            with active_lock:active.discard(bridge.folder)
    Thread(target=work,daemon=True).start()
    try:yield str(bridge.folder)
    finally:stop.set()
