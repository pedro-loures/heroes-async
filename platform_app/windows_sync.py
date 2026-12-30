"""Native hosted turns. Only completed, unacknowledged returns persist in Sync."""
import base64, hashlib, http.client, json, os, re, uuid
from contextlib import contextmanager
from urllib import request, error
import ssl
from engine import HOME, DATA, sha, validate
import engine
from update_state import activity_lock, exclusive

HOSTED_URL = 'https://heroes-async-stage-a.ploures2.workers.dev'
HOST = HOSTED_URL
USER_AGENT = 'HeroesAsync/1.0 '+('macOS' if engine.MAC else 'Linux' if getattr(engine,'LINUX',False) else 'Windows')
LIMIT = 46*1024*1024

class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

class Offline(Exception):
    pass

def connection_error(exc):
    reason = getattr(exc,'reason',exc)
    if getattr(reason,'winerror',None)==10013 or getattr(reason,'errno',None)==10013:
        return 'Windows denied network access (10013). Check outbound HTTPS permissions for this app or session.'
    if isinstance(reason,ssl.SSLCertVerificationError):
        return 'The lobby certificate could not be verified. Check the system clock and network.'
    return 'Could not reach the lobby. Check the internet connection and try again.'

def probe():
    req=request.Request(HOST+'/',headers={'User-Agent':USER_AGENT})
    try:
        with request.build_opener(NoRedirect).open(req,timeout=12) as r:
            if r.status!=200 or b'Heroes Async' not in r.read(65536):
                raise ValueError('Unexpected lobby response. Check the network before signing in.')
    except error.HTTPError as e:
        raise ValueError(f'Lobby returned HTTP {e.code}.') from None
    except (OSError,http.client.HTTPException) as exc:
        raise Offline(connection_error(exc)) from None
    return 'Connected to the Heroes Async lobby. Sign in with your login code.'

def sharing_file():
    # Windows Setup and the packaged player share LocalAppData/HeroesAsync.
    folder = HOME.parent if not engine.LINUX and HOME.name == 'WindowsPlayer' else HOME
    return folder/'share-diagnostics.txt'

def sharing():
    try:
        return not engine.MAC and sharing_file().read_bytes()==b'yes'
    except OSError:
        return False

def log_options(win, first=False):
    from tkinter import messagebox
    enabled=sharing()
    answer=messagebox.askyesnocancel('Share diagnostics? (optional)',
        'Help improve Heroes Async by sharing diagnostic summaries automatically?\n\n'
        'When you end a turn or send a message, Cloudflare sends the result, timing, size range '
        'and connection issues to the developer’s private PC. Full logs, chat text, saves and '
        'account details are excluded.\n\n'
        'Choose Yes to share or No to play without sharing. Change this in Options → Logs.',
        parent=win, default='yes' if enabled and not first else 'no')
    if answer is None:return
    try:
        path=sharing_file()
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(b'yes' if answer else b'no')
    except OSError:
        messagebox.showerror('Logs','Could not save your choice. Check your disk space and try again.',parent=win)

def diagnostic_action(path,body):
    if body is None or not re.fullmatch(r'/matches/[a-z0-9-]{1,48}/(turn|chat)',path):
        return False
    if path.endswith('/turn'):
        return True
    try:
        packet=json.loads(body)
        return isinstance(packet,dict) and 'body' in packet and 'nonce' in packet
    except (ValueError,TypeError,RecursionError):
        return False

class Client:
    connection_failed=False
    def __init__(self, key):
        self.preferences = None
        self.last_settings = {}
        self.play_changes = {}
        if not re.fullmatch('[a-f0-9]{64}', key):
            raise ValueError('Enter your 64-character login code.')
        self.key = key
        self.http = request.build_opener(NoRedirect)

    def fetch(self, path, body=None, *, engine_id=None):
        headers = {'Authorization':'Bearer '+self.key, 'Origin':HOST,
                   'User-Agent':USER_AGENT, 'Content-Type':'application/json'}
        if engine_id:headers['X-HA-Engine-Id']=engine_id
        report=HOST==HOSTED_URL and diagnostic_action(path,body) and sharing()
        if report:
            headers['X-HA-Diagnostics']='win1-recovery' if self.connection_failed else 'win1'
        try:
            with self.http.open(request.Request(HOST+path, body, headers), timeout=30) as r:
                data = r.read(LIMIT+1)
                if len(data)>LIMIT:
                    raise ValueError('Response exceeds the turn size limit.')
                if report:self.connection_failed=False
                return data, r.headers
        except error.HTTPError as e:
            if report and (e.code>=500 or e.code in (408,429)):self.connection_failed=True
            engine.record('Lobby request failed',e)
            if e.code>=500 or e.code in (408,429):
                raise Offline('Lobby busy. Please try again.') from None
            if e.code==409:
                try:reason=json.loads(e.read(2048)).get('error','')
                except (ValueError,AttributeError):reason=''
                if str(reason).startswith(('We cannot confirm','This game needs')):
                    raise ValueError('Game version unavailable. Keep your saved turns. Update the app and contact the host if this continues.') from None
            if path in ('/invite','/join') and e.code in (400,409):
                raise ValueError('Invalid invitation, seat taken or game already started.') from None
            raise ValueError({401:'Please sign in again.',403:'Check your login code or turn ownership.',
                              409:'Turn conflict. Return retained for review.'}.get(e.code,
                              'Lobby rejected request (HTTP %d).'%e.code)) from None
        except (OSError,http.client.HTTPException) as exc:
            if report:self.connection_failed=True
            engine.record('Lobby connection failed',exc)
            raise Offline(connection_error(exc)) from None

    def room(self, path, **body):
        if path not in ('/games','/join','/invite'):raise ValueError('Unknown action')
        if path!='/games':
            if not re.fullmatch('[0-9a-f-]{36}',body['code']):
                raise ValueError('Enter the 36-character game invitation here. Keep your login code private.')
        if path=='/invite':body['engineIds']=list(engine.ENGINE_PINS)
        else:body.setdefault('engineId',engine.CURRENT_ENGINE)
        if path!='/invite':body.setdefault('choice',[-1,-1,-1])
        try:
            response=json.loads(self.fetch(path,json.dumps(body).encode())[0])
            version=engine.engine_id(response)
            if path!='/invite' and version!=body['engineId']:
                raise ValueError('Game version changed. Refresh your games before playing.')
            return response
        except Offline as exc:
            if path=='/invite':raise
            raise Offline(str(exc)+' Check My games before trying again. This action will not repeat automatically.') from None

    def games(self):
        state = json.loads(self.fetch('/games')[0])
        player = state['player']
        self.folder = HOME/'Sync'/hashlib.sha256(player.encode()).hexdigest()
        # Preserve existing queue identities even when a nested profile plus
        # game ID and atomic save filename exceed Windows MAX_PATH.
        if os.name=='nt' and self.folder.drive.endswith(':'):
            self.folder=type(self.folder)('\\\\?\\'+str(self.folder.resolve()))
        self.folder.mkdir(parents=True, exist_ok=True)
        return state

    def pending(self, g):
        if not re.fullmatch('[a-z0-9-]{1,48}', g['game']):
            raise ValueError('Invalid game ID.')
        return self.folder/(g['game']+'.json')

    def send(self, g, path=None):
        if path is None:path=self.pending(g)
        raw = path.read_bytes()
        result = json.loads(raw)
        version=engine.engine_id(g)
        historical='engineId' not in result['meta']
        if historical:
            # Only a later authenticated revision can imply a lost confirmation.
            eligible=type(result.get('base')) is int and 0<=result['base']<g.get('rev',0)
        else:
            eligible=result['meta']['engineId']==version
        if not eligible:
            raise ValueError('Your saved turn needs its original game version. It is safe on this computer. Contact the host before retrying.')
        if (result['game']!=g['game'] or result['meta']['seat']!=g['seat']
                or result['meta']['digest']!=sha(base64.b64decode(result['save'],validate=True))):
            raise ValueError('Local return failed validation. Kept for review.')
        reply = json.loads(self.fetch('/matches/'+g['game']+'/turn', raw)[0])
        if historical and (reply.get('receipt')!=sha(raw) or reply.get('engineId')!=version):
            raise ValueError('We could not confirm this exact saved turn. Your copy is safe. Contact the host.')
        if reply.get('rev')!=result['base']+1:
            raise ValueError('Revision unconfirmed. Local return retained.')
        path.unlink(missing_ok=True)
        return reply['rev']

    def solo_folder(self,g):
        return self.pending(g).with_suffix('.solo')

    def drain_solo(self,g):
        sent=False
        for path in sorted(self.solo_folder(g).glob('*.json')):
            self.send(g,path)
            sent=True
        return sent

    @contextmanager
    def solo_uploader(self,g,revision):
        """Persist each day before upload. Only one sender owns the ordered queue."""
        from threading import Event,Thread
        folder=self.solo_folder(g)
        folder.mkdir(exist_ok=True)
        wake,stop=Event(),Event()
        errors=[]
        def run():
            while True:
                wake.wait(30)
                wake.clear()
                finishing=stop.is_set()
                try:
                    self.drain_solo(g)
                    errors.clear()
                except Offline as exc:
                    errors[:]=[exc]
                except Exception as exc:
                    errors[:]=[exc]
                    return
                if finishing:return
        def enqueue(result):
            nonlocal revision
            result["meta"]["engineId"]=engine.engine_id(g)
            if result['base']!=revision or result['game']!=g['game'] or result['meta']['seat']!=g['seat']:
                raise ValueError('Wrong game or day. Your previous solo saves have been kept.')
            dest=folder/f'{revision:020d}.json'
            tmp=folder/(uuid.uuid4().hex+'.partial')
            with tmp.open('x') as f:
                json.dump(result,f,separators=(',',':'))
                f.flush()
                os.fsync(f.fileno())
            if dest.exists():raise ValueError('An earlier save still needs to sync.')
            tmp.rename(dest)
            revision+=1
            wake.set()
            return revision
        sender=Thread(target=run)
        sender.start()
        try:
            yield enqueue
        finally:
            stop.set()
            wake.set()
            sender.join()
        if errors:
            if isinstance(errors[0],Offline):
                raise Offline('Saved on this computer. Keep the lobby open to retry when connected.') from errors[0]
            raise errors[0]

    def refresh(self):
        state = self.games()
        sent = False
        problems = {}
        for g in state['games']:
            if self.pending(g).exists() or any(self.solo_folder(g).glob('*.json')):
                try:
                    with self.lock(self.pending(g)):
                        if self.drain_solo(g):sent=True
                        if self.pending(g).exists():
                            self.send(g)
                            sent = True
                except (ValueError,KeyError,OSError,Offline) as exc:
                    engine.record('Pending turn failed',exc)
                    problems[g['game']]=str(exc)
        if sent:state=self.games()
        import game_chat
        import turn_alerts
        game_chat.retry(self)
        turn_alerts.refresh_unread(self, Offline)
        state['problems']=problems
        return state

    @contextmanager
    def lock(self, path):
        with activity_lock(HOME), exclusive(path.with_suffix('.lock')):
            yield

    def play(self, g, process):
        path = self.pending(g)
        with self.lock(path):
            if path.exists():
                return self.send(g)
            if self.drain_solo(g):return
            if g['active']!=g['seat']:
                raise ValueError('Wait for your turn.')
            expected=engine.engine_id(g)
            data,h = self.fetch('/matches/'+g['game']+'/turn',engine_id=expected)
            if (int(h['X-Seat'])!=g['seat'] or int(h['X-Revision'])!=g['rev']
                    or sha(data)!=h['X-Digest'] or bool(data)!=bool(g['rev'])):
                raise ValueError('Turn changed or download damaged. Refresh and retry.')
            with engine.hosted_runtime(h,expected):
                if data:
                    validate(data)
                turn = dict(game=g['game'],seat=g['seat'],rev=g['rev'],rules=h['X-Rules'],
                            digest=h['X-Digest'],save=base64.b64encode(data).decode())
                if '|v2:' in turn['rules']:
                    import roster
                    if len(roster.parse(turn['rules'])['humans'])==1:
                        with self.solo_uploader(g,g['rev']) as enqueue:
                            return process(turn,publish=enqueue)
                def publish(result):
                    result["meta"]["engineId"]=expected
                    tmp = path.parent/(uuid.uuid4().hex+'.partial')
                    with tmp.open('x') as f:
                        json.dump(result,f,separators=(',',':'))
                        f.flush()
                        os.fsync(f.fileno())
                    tmp.rename(path)
                    return self.send(g)
                return process(turn,publish=publish)

def needs_setup(game):
    return bool(game and game['seat'] in (game.get('room') or {}).get('pending',[]))

def web_turn(rows,launch_id):
    """Resolve a non-secret link only against this account's current turns or reservations."""
    for index,g in enumerate(rows):
        if not needs_setup(g) and (g['active']!=g['seat'] or None in (g.get('room') or {}).get('choices',[])):
            continue
        target=f"{g['game']}:{g['seat']}:{g['rev']}".encode('ascii')
        if needs_setup(g):target=b'setup:'+target
        if hashlib.sha256(target).hexdigest()==launch_id:
            return index
    return None

def open_mods(parent):
    import windows_mods
    return windows_mods.open_launcher(parent,launch_manager)

def launch_manager(parent,*,hota=False,mod_id=None):
    from tkinter import messagebox
    import subprocess
    helper=engine.RUNTIME_ROOT/'runtime/HeroesAsyncVCMI.exe'
    try:
        manifest=json.loads((engine.RUNTIME_ROOT/'runtime.json').read_text())
        if sha(helper.read_bytes())!=manifest['runtime/HeroesAsyncVCMI.exe']:
            raise ValueError('Unverified Mods helper')
        import windows_mods
        if mod_id is not None and (hota or mod_id not in windows_mods.verified()):
            raise ValueError('Unverified mod')
        args=['--install-'+mod_id] if mod_id else ['--hota'] if hota else []
        subprocess.Popen([str(helper),*args],cwd=helper.parent)
    except (KeyError,TypeError,ValueError,OSError):
        messagebox.showerror('Mods','Install the latest Windows version of Heroes Async, then choose Options → Mods.',parent=parent)

def load_preferences(client):
    import player_preferences
    try:player_preferences.restore(client)
    except (Offline,ValueError) as exc:
        engine.record('Account settings unavailable',exc)

FEEDBACK_VERSION = 'Alphamigos Alpha 2'

def feedback_payload(kind, message, previous=None):
    message = message.strip()
    if not 1 <= len(message) <= 2000:
        raise ValueError('Write a message between 1 and 2,000 characters.')
    if previous and (kind, message) == (previous['kind'], previous['message']):
        return previous
    return dict(id=uuid.uuid4().hex, kind=kind, message=message,
                version=FEEDBACK_VERSION, system='Linux' if getattr(engine,'LINUX',False) else 'Windows')

def send_feedback(client, payload):
    try:
        data, _ = client.fetch('/account/feedback', json.dumps(payload, ensure_ascii=False).encode())
        if json.loads(data) == {'received': payload['id']}:
            return ''
    except ValueError as exc:
        if str(exc) == 'Please sign in again.':
            return 'Your session expired. Copy your message before signing in again.'
    except (Offline, OSError):
        pass
    return 'Delivery unconfirmed. Check your connection and try again in a few minutes.'

def show_feedback(parent, client):
    import tkinter as tk
    from tkinter import ttk, messagebox
    from threading import Thread
    from queue import Queue, Empty

    dialog = tk.Toplevel(parent)
    dialog.title('Send a bug report or suggestion')
    dialog.transient(parent)
    panel = ttk.Frame(dialog, padding=16)
    panel.pack(fill='both', expand=True)
    kind = tk.StringVar(dialog, value='bug')
    choices = ttk.Frame(panel)
    choices.pack(anchor='w')
    radios = []
    for value, label in [('bug','Bug report'), ('suggestion','Suggestion')]:
        radio = ttk.Radiobutton(choices, text=label, variable=kind, value=value)
        radio.pack(side='left', padx=(0,16))
        radios.append(radio)
    ttk.Label(panel, text='What happened or what would you change? (2,000 characters max)').pack(anchor='w', pady=(12,4))
    message = tk.Text(panel, width=58, height=8, wrap='word', undo=True)
    message.pack(fill='both', expand=True)
    system = 'Linux' if getattr(engine,'LINUX',False) else 'Windows'
    ttk.Label(panel, wraplength=440, text=f'Sent privately to the team with {FEEDBACK_VERSION} and {system}. '
              'No logs or saves attached. Leave out passwords and personal details.').pack(anchor='w', pady=8)
    status = ttk.Label(panel, wraplength=440)
    status.pack(anchor='w')
    results = Queue()
    pending = None
    sending = False

    def close():
        if not sending:
            dialog.destroy()

    def finish():
        nonlocal sending
        try:
            problem = results.get_nowait()
        except Empty:
            dialog.after(100, finish)
            return
        sending = False
        if not problem:
            messagebox.showinfo('Feedback received', 'Thank you! We received your feedback.', parent=dialog)
            close()
            return
        for control in controls:
            control.configure(state='normal')
        status.configure(text=problem)
        send.configure(text='Try again')

    def submit():
        nonlocal pending, sending
        if sending:
            return
        try:
            pending = feedback_payload(kind.get(), message.get('1.0','end-1c'), pending)
        except ValueError as exc:
            status.configure(text=str(exc))
            return
        sending = True
        for control in controls:
            control.configure(state='disabled')
        status.configure(text='Sending…')
        Thread(target=lambda: results.put(send_feedback(client, pending)), daemon=True).start()
        dialog.after(100, finish)

    send = ttk.Button(panel, text='Send', command=submit)
    cancel = ttk.Button(panel, text='Cancel', command=close)
    controls = [send, cancel, message, *radios]
    send.pack(side='right', pady=(10,0))
    cancel.pack(side='right', padx=8, pady=(10,0))
    dialog.protocol('WM_DELETE_WINDOW', close)
    dialog.bind('<Escape>', lambda event: close())
    dialog.grab_set()
    message.focus_set()

def show_chat(parent,client,game,names):
    """Keep chat requests off the UI thread and independent of the turn queue."""
    import tkinter as tk
    from tkinter import ttk
    from tkinter.scrolledtext import ScrolledText
    from queue import Queue,Empty
    from threading import Thread
    from datetime import datetime

    path='/matches/'+game['game']+'/chat'
    box=tk.Toplevel(parent)
    box.title('Game chat · '+game['game'][:8])
    box.transient(parent)
    box.grab_set()
    import lobby_theme as theme
    colors=('#ff9285','#86bcff','#edc797','#88df9a','#ffaf64','#de9aff','#5de2d9','#ffacd1')
    box.configure(bg=theme.BLUE,highlightthickness=2,highlightbackground=theme.BRASS,highlightcolor=theme.GOLD)
    head=tk.Frame(box,bg=theme.NAVY,padx=18,pady=12)
    head.pack(fill='x')
    flag=tk.Canvas(head,width=28,height=44,bg=theme.NAVY,highlightthickness=0)
    flag.pack(side='left',padx=(0,12))
    flag.create_polygon(3,5,24,5,24,39,14,31,3,39,outline=theme.GILT)
    flag.itemconfigure(1,fill=('#b12b24','#265aff','#c3996a','#279749','#fd8524','#b64bda','#16b9b3','#f09fc0')[game['seat']])
    flag.create_line(0,4,28,4,fill=theme.GOLD,width=3)
    older=ttk.Button(head,text='Earlier messages',command=lambda:request_page(first))
    older.pack(side='right')
    tk.Label(head,text='Game chat',fg=theme.GOLD,bg=theme.NAVY,font=('Georgia',19,'bold')).pack(anchor='w')
    identity=tk.StringVar(box,value='Game '+game['game'][:8])
    tk.Label(head,textvariable=identity,wraplength=300,justify='left',
             fg=theme.INK,bg=theme.NAVY,font=('Georgia',10)).pack(anchor='w')
    tk.Frame(box,bg=theme.BRASS,height=1).pack(fill='x')
    ttk.Label(box,text='Only players in this game can read the chat, including friends who join later.',
              wraplength=480,font=('Georgia',10)).pack(anchor='w',padx=18,pady=10)
    log=ScrolledText(box,width=56,height=15,wrap='word',state='disabled',
                     bg=theme.DARK,fg=theme.INK,font=('Georgia',11),padx=14,pady=10,
                     relief='flat',highlightthickness=1,highlightbackground=theme.BRASS,
                     highlightcolor=theme.GOLD,selectbackground=theme.BLUE)
    log.pack(fill='both',expand=True,padx=16)
    log.vbar.pack_forget()
    ttk.Style(box).configure('Chat.Vertical.TScrollbar',background=theme.LEATHER,
                             troughcolor=theme.NAVY,arrowcolor=theme.GOLD)
    scroll=ttk.Scrollbar(log.frame,command=log.yview,style='Chat.Vertical.TScrollbar')
    scroll.pack(side='right',fill='y',before=log._w)
    log.config(yscrollcommand=scroll.set)
    for seat,color in enumerate(colors):
        log.tag_configure(str(seat),foreground=color,font=('Georgia',11,'bold'),spacing1=5,spacing3=3)
    log.tag_configure('time',foreground='#acbddb',font=('Georgia',9))
    log.tag_configure('body',spacing2=3,spacing3=10)
    status=ttk.Label(box,text='Loading messages…',font=('Georgia',9))
    status.pack(anchor='w',padx=16)
    bar=ttk.Frame(box)
    bar.pack(fill='x',padx=16,pady=(0,15))
    draft=ttk.Entry(bar,font=('Georgia',11))
    draft.pack(side='left',fill='both',expand=True)
    draft.focus_set()
    send=ttk.Button(bar,text='Send',style='Gold.TButton',command=lambda:request_page(send_now=True))
    send.pack(side='left',padx=8)
    ttk.Button(bar,text='Close',command=box.destroy).pack(side='left')
    draft.bind('<Return>',lambda event:send.invoke())
    queue=Queue()
    first=last=seen=0
    pending=timer=None
    more=False

    def request_page(before=0,send_now=False):
        nonlocal pending,timer
        if send_now:
            body=draft.get().strip()
            if not body or len(body.encode('utf-16-le'))>2000:
                status.config(text='Enter a message of up to 1,000 characters.')
                return
            if not pending or pending['body']!=body:
                pending=dict(body=body,nonce=str(uuid.uuid4()))
            draft.config(state='disabled')
            status.config(text='Sending…')
        if timer:box.after_cancel(timer)
        send.config(state='disabled')
        older.config(state='disabled')
        def work():
            try:
                if send_now:client.fetch(path,json.dumps(pending).encode())
                if last>seen:client.fetch(path,json.dumps(dict(seen=last)).encode())
                page=json.loads(client.fetch(path+('?before='+str(before) if before else '?after='+str(last) if last else ''))[0])
                queue.put(page)
            except (Offline,ValueError,OSError):queue.put(None)
        Thread(target=work,daemon=True).start()
        box.after(60,finish,before,send_now)

    def finish(before,send_now):
        nonlocal first,last,seen,pending,more,timer
        try:page=queue.get_nowait()
        except Empty:
            box.after(60,finish,before,send_now)
            return
        if send_now:draft.config(state='normal')
        send.config(state='normal')
        if page is None:
            status.config(text='Delivery unconfirmed. Press Send to retry.' if pending else 'Chat unavailable. Retrying…')
        else:
            seen=last
            identity.set("Game "+game["game"][:8]+"   ·   "+page.get("username","You"))
            if send_now:
                pending=None
                draft.delete(0,'end')
                draft.focus_set()
            rows=[m for m in page['messages'] if before or m['id']>last]
            if before or not last:
                more=page['older']
                if rows:first=rows[0]['id']
            if rows:
                log.config(state='normal')
                log.mark_set('message','1.0' if before else 'end-1c')
                for m in rows:
                    author=m.get('username') or 'Player '+str(m['seat']+1)
                    if m['seat']==game['seat']:author+=' (you)'
                    when=datetime.fromtimestamp(m['sent'])
                    stamp=when.strftime('%H:%M' if when.date()==datetime.now().date() else '%d %b %Y  %H:%M')
                    log.insert('message',author,str(m['seat']),' · '+stamp+'\n','time',m['body']+'\n','body')
                log.see('1.0' if before else 'end')
                log.config(state='disabled')
                if not before:last=rows[-1]['id']
            if not pending:status.config(text='' if last else 'No messages yet. Say hello!')
        older.config(state='normal' if more else 'disabled')
        timer=box.after(100 if last>seen and page else 5000,request_page)

    request_page()
    parent.wait_window(box)

def lobby_work_area(win):
    """Return the current monitor's usable client size in Tk's coordinates."""
    if os.name == 'nt':
        import ctypes as ct
        from ctypes import wintypes as w

        class MonitorInfo(ct.Structure):
            _fields_ = [('size',w.DWORD),('display',w.RECT),('work',w.RECT),('flags',w.DWORD)]

        user = ct.WinDLL('user32')
        monitor = user.MonitorFromWindow
        monitor.argtypes,monitor.restype = (w.HWND,w.DWORD),w.HANDLE
        get_info = user.GetMonitorInfoW
        get_info.argtypes,get_info.restype = (w.HANDLE,ct.POINTER(MonitorInfo)),w.BOOL
        rect = user.GetWindowRect
        rect.argtypes,rect.restype = (w.HWND,ct.POINTER(w.RECT)),w.BOOL
        hwnd = int(win.wm_frame(),0)
        info = MonitorInfo(size=ct.sizeof(MonitorInfo))
        outer = w.RECT()
        if get_info(monitor(hwnd,2),ct.byref(info)) and rect(hwnd,ct.byref(outer)):
            chrome_x = max(0,outer.right-outer.left-win.winfo_width())
            chrome_y = max(0,outer.bottom-outer.top-win.winfo_height())
            return (max(1,info.work.right-info.work.left-chrome_x),
                    max(1,info.work.bottom-info.work.top-chrome_y))
    return win.winfo_vrootwidth(),win.winfo_vrootheight()


def lobby(root,process,setup,names,*,standalone=False,account=None,on_signout=None,launch_id=None):
    import tkinter as tk
    from tkinter import ttk,simpledialog
    import windows_rooms,player_preferences as prefs
    import desktop_picker,map_inventory
    from queue import Queue, Empty
    from threading import Thread
    win = root if standalone else tk.Toplevel(root)
    win.title('Heroes Async  |  Account test' if account and HOST!=HOSTED_URL else 'Heroes Async')
    if not standalone:
        win.transient(root)
        win.grab_set()
    import lobby_theme as theme
    import roster
    panel = theme.panel(win,DATA,wide=True)
    if standalone:
        ttk.Label(panel,text='HEROES ASYNC     /     PRIVATE LOBBY',style='Caption.TLabel').pack(anchor='w',pady=(0,5))
    title = ttk.Label(panel,text='Sign in with your login code',style='Heading.TLabel')
    title.pack(anchor='w')
    entry = ttk.Entry(panel,show='*',width=68)
    entry.pack(pady=10)
    entry.focus_set()
    if standalone:
        import windows_signin
        remember=tk.BooleanVar(win,value=False)
        remember_box=ttk.Checkbutton(panel,text='Keep me signed in on this computer',variable=remember)
        if not getattr(engine,'LINUX',False):remember_box.pack(anchor='w',pady=(0,6))
    footer = ttk.Frame(panel)
    footer.pack(side='bottom',fill='x')
    info = ttk.Label(footer,text='Paste the login code from your pilot organizer. If you have a game invitation, use it after you sign in. You can set up Heroes III later.',
                     wraplength=510)
    info.pack(anchor='w',pady=3)
    footer.bind('<Configure>',lambda event:info.configure(wraplength=max(1,event.width-4)))
    from functools import lru_cache
    from tkinter import font as tkfont
    table_font = tkfont.Font(root=win,family='Georgia',size=11)
    style = ttk.Style(win)
    style.configure('Lobby.Table.Treeview',background=theme.NAVY,fieldbackground=theme.NAVY,
                    foreground=theme.INK,font=table_font,rowheight=table_font.metrics('linespace')+10)
    style.map('Lobby.Table.Treeview',background=[('selected','#294d89')],
              foreground=[('selected',theme.GOLD)])
    style.configure('Lobby.Table.Treeview.Heading',foreground=theme.INK,background=theme.LEATHER)
    table = ttk.Frame(panel)
    games = ttk.Treeview(table,columns=('map','day','seat','status'),show='headings',
                         selectmode='browse',height=2,style='Lobby.Table.Treeview')
    bar = ttk.Scrollbar(table,orient='vertical',command=games.yview)
    games.configure(yscrollcommand=bar.set)
    bar.pack(side='right',fill='y')
    games.pack(side='left',fill='both',expand=True)
    for key,label in (('map','Game'),('day','Day'),('seat','Your colour'),('status','Status')):
        games.heading(key,text=label,anchor='w')
        games.column(key,width=60,minwidth=0,stretch=False)
    games.tag_configure('active',foreground=theme.GOLD)
    table_labels = {}
    column_layout_width = None
    games.bind('<Configure>',lambda event:layout_columns(event.width))
    seats = tk.Frame(footer,bg=theme.NAVY)
    controls = ttk.Frame(footer)
    controls.pack(fill='x',pady=4)
    import turn_alerts
    alerts = turn_alerts.Alerts(root, data=DATA)
    results = Queue()
    client = None
    rows = []
    problems = {}
    busy = False
    due = None
    stale_link = False

    def start(fn, message):
        nonlocal busy,due
        if busy:return
        busy = True
        due = None
        info.config(text=message)
        for b in buttons:b.config(state='disabled')
        update_selected_actions()
        def work():
            try:results.put(fn())
            except Exception as exc:
                engine.record('Lobby action failed',exc)
                results.put(exc)
        Thread(target=work).start()
        win.after(100,finish)

    def finish():
        nonlocal busy,rows,due,problems,launch_id,stale_link
        try:result = results.get_nowait()
        except Empty:
            win.after(100,finish)
            return
        busy = False
        for b in buttons:b.config(state='normal')
        play.config(state='disabled')
        if isinstance(result,str):
            info.config(text=result)
            update_selected_actions()
            return
        if isinstance(result,Exception):
            info.config(text=str(result) if isinstance(result,(Offline,ValueError,RuntimeError))
                        else 'Sync failed. Check your connection and disk space. Retry to resume.')
            if not entry.winfo_manager():
                due = win.after(30000,reload_games)
            update_selected_actions()
            return
        if 'settings_saved' in result:
            choose()
            info.config(text='Saved to your account. Your next turn will use these settings.')
            due=win.after(30000,reload_games)
            return
        if 'invitation' in result:
            try:
                invited=result['invitation']
                if invited.get('modSet'):
                    if engine.MAC or getattr(engine,'LINUX',False):
                        raise ValueError('Open this modded game in Heroes Async on Windows.')
                    from tkinter import messagebox
                    import mod_selection
                    name=mod_selection.describe(invited['modSet'])
                    if not messagebox.askyesno('Join game','This game uses '+name+'. Use these mods for this game?',parent=win):
                        reload_games()
                        return
                mine=next((g for g in rows if g['game']==result['code'] and needs_setup(g)),None)
                if mine:
                    if mine['seat'] not in invited.get('pending',[]):
                        raise ValueError('Setup changed. Refresh My games and try again.')
                    invited=dict(invited,finishSeat=mine['seat'])
                version=engine.engine_id(invited)
                with engine.hosted_runtime({'X-HA-Engine-Id':version},version):
                    choice=choose_scenario(invited)
                if choice:choice=dict(choice,engineId=version)
            except ValueError as exc:
                key=result['invitation'].get('map','')
                version=' Required version '+key[4:12]+'.' if re.fullmatch('map-[a-f0-9]{64}',key) else ''
                # Restore the selected seat before displaying the recovery instructions.
                choose()
                info.config(text=str(exc)+version)
                due=win.after(30000,reload_games)
                return
            if choice:
                start(lambda:join(result['code'],choice),'Joining game…')
            else:reload_games()
            return
        remember_error=False
        if standalone and account is None and entry.winfo_manager():
            try:
                if remember.get():windows_signin.remember(client.key)
                else:windows_signin.forget()
            except OSError:remember_error=True
            remember_box.pack_forget()
        login.pack_forget()
        check.pack_forget()
        entry.delete(0,'end')
        entry.pack_forget()
        title.config(text='My games' if account else result['player']+'   /   My games')
        close.config(text='Sign out')
        table.pack(pady=(4,0),fill='both',expand=True)
        play.pack(side='left',padx=(0,8))
        create.pack(side='left')
        invite.pack(side='left',padx=8)
        options_row.pack(fill='x',before=controls)
        selected = games.selection()
        prev = selected[0] if selected else None
        games.delete(*games.get_children())
        table_labels.clear()
        rows = result['games']
        problems = result.get('problems',{})
        if account:
            alerts.observe(client, rows, problems)
        pick = None
        import hota
        titles=map_inventory.report(DATA)['titles']
        titles.update({key:'HotA · '+m['title'] for key,m in hota.CATALOG['maps'].items()})
        for i,g in enumerate(rows):
            room = g.get('room') or {}
            waiting = None in room.get('choices',[])
            active = g['active']
            status = ('Finish setup' if needs_setup(g) else 'Waiting for players' if waiting else 'Finished' if active is None
                      else 'Your turn' if active==g['seat'] else 'Waiting for '+names[active])
            if g.get('soloDefeat'):status='Defeat'
            if g['game'] in problems:status='Return pending'
            key=room.get('map','Arrogance')
            label=titles.get(key,'Local map')+' · '+key[4:12] if key.startswith('map-') else key
            if len(room.get('humans',[]))==1:label='Solo · '+label
            if account and g['game'] in getattr(client,'unread',set()):label='New chat · '+label
            suffix=f"  ·  {g['game'][:8]}"
            table_labels[g['game']] = (label,suffix,status)
            games.insert('','end',iid=g['game'],
                         values=(fit_cell(label,'map',suffix),g['day'],names[g['seat']],fit_cell(status,'status')),
                         tags=('active',) if status=='Your turn' else ())
            if pick is None and status=='Your turn':pick=i
        pick = next((i for i,g in enumerate(rows) if g['game']==prev),pick)
        if 'focus' in result:
            pick=next((i for i,g in enumerate(rows) if g['game']==result['focus']),pick)
        requested=launch_id
        launch_id=None
        if requested:
            pick=web_turn(rows,requested)
            stale_link=pick is None
        if rows and not stale_link:
            key=rows[pick or 0]['game']
            games.selection_set(key)
            games.focus(key)
            games.see(key)
        info.config(text='Synced. End Turn submits automatically. Checking every 30 seconds.'
                    if rows else 'No games yet. Choose New game or Join game.')
        choose()
        if not stale_link and account and getattr(client,'play_changes',None):
            info.config(text='Your game settings will sync automatically when connected. Keep the lobby open.')
        elif not stale_link and account and client.preferences is None:
            info.config(text='Could not load settings. Choose Options → Sync now to try again.')
        if remember_error and not stale_link:info.config(text='Signed in for now. Your saved sign-in could not be updated.')
        due = win.after(30000,reload_games)
        if requested and pick is not None:
            if rows[pick]['game'] not in problems and not client.pending(rows[pick]).exists():
                launch()

    def selected_game():
        selection = games.selection()
        return next((row for row in rows if selection and row['game']==selection[0]),None)

    def can_copy(game):
        room = (game or {}).get('room') or {}
        return any(choice is None and seat not in room.get('pending',[])
                   for seat,choice in zip(room.get('humans',[]),room.get('choices',[])))

    def update_selected_actions():
        game = selected_game()
        code = game['game'] if not busy and can_copy(game) else ''
        if code != code_value.get():
            code_field.selection_clear()
            code_value.set(code)
            code_field.xview_moveto(0)
        if code:
            code_row.pack(before=controls,fill='x',pady=(3,0))
        else:
            code_row.pack_forget()
        copy.config(state='normal' if code else 'disabled')
        key = game['game'] if game and account and alerts.path and not busy else None
        mute.config(state='normal' if key else 'disabled',
                    text='Unmute game' if key and key in alerts.settings['mute'] else 'Mute game',
                    command=lambda:toggle_mute(key))
        if table.winfo_manager():
            schedule_fit()

    def toggle_mute(key):
        game = selected_game()
        if busy or not key or not game or game['game'] != key or not alerts.path:
            return 'break'
        muted = set(alerts.settings['mute'])
        (muted.discard if key in muted else muted.add)(key)
        updated = {**alerts.settings,'mute':sorted(muted)}
        try:
            tmp = alerts.path.with_suffix('.tmp')
            tmp.write_text(json.dumps(updated))
            os.replace(tmp,alerts.path)
        except OSError:
            info.config(text='Could not save notifications. Please try again.')
            return 'break'
        alerts.previous.pop(key,None)
        alerts.settings = updated
        update_selected_actions()
        return 'break'

    def choose(event=None):
        nonlocal stale_link
        g = selected_game()
        if g:
            stale_link = False
        if account:
            multiplayer=g and len((g.get('room') or {}).get('humans',[]))!=1
            if multiplayer:
                chat_button.pack(side='right',padx=(0,6))
            else:
                chat_button.pack_forget()
            chat_button.config(state='normal' if multiplayer and not busy else 'disabled')
        problem=problems.get(g['game']) if g else None
        play.config(text='Finish setup' if needs_setup(g) else 'Play turn',
                    state='normal' if not busy and g and not problem and (needs_setup(g) or g['active']==g['seat']) else 'disabled')
        waiting=g and None in (g.get('room') or {}).get('choices',[])
        theme.show_seats(seats,info,g,names,roster.MAPS)
        open_seats=can_copy(g)
        update_selected_actions()
        if not busy and stale_link:
            info.config(text='This link is no longer available. Check your account and refresh the web lobby.')
        elif event is not None and not busy:
            info.config(text='End Turn submits automatically. Checking every 30 seconds.' if g else 'Select a game to see its actions.')
        if not busy and problem:info.config(text='Return retained. '+problem)
        elif not busy and needs_setup(g):info.config(text='Your colour is reserved. Choose Finish setup to select your faction, hero and bonus.')
        elif not busy and waiting and not open_seats:
            info.config(text='Waiting for other players to finish setup in the app.')
        elif not busy and waiting:info.config(text='Share this code privately. Each player signs in separately.')
        elif not busy and g and len((g.get('room') or {}).get('humans',[]))==1 and g['active'] is not None:
            info.config(text='Solo game. End Turn lets the computer play and saves your next day automatically. Wait for sync before switching devices.')

    def ensure_data():
        def installed():
            return (DATA/'Data').is_dir() and any((DATA/'Maps').glob('*.h3m'))
        if installed():return True
        win.grab_release()
        try:
            setup()
        except (ValueError,OSError) as exc:
            info.config(text=str(exc))
            return False
        finally:
            if not standalone:win.grab_set()
        if not installed():
            info.config(text='Setup cancelled. Select your Heroes III installation to create, join or play.')
            return False
        return True

    def manage_maps():
        nonlocal due
        if busy:return
        if due:win.after_cancel(due)
        due=None
        try:
            if (DATA/'Data').is_dir() or ensure_data():map_inventory.manage_maps(win,DATA,HOME)
        finally:
            if not standalone:win.grab_set()
            reload_games()

    def open_chat():
        game=selected_game()
        if busy or not game:return
        show_chat(win,client,game,names)
        if not standalone:win.grab_set()
        reload_games()

    def copy_code():
        game = selected_game()
        if busy or not can_copy(game) or code_value.get() != game['game']:
            return
        win.clipboard_clear()
        win.clipboard_append(game['game'])
        info.config(text='Invitation code copied. Share only with invited players.')

    def join(code,choice):
        client.room('/join',code=code,**choice)
        return dict(client.refresh(),focus=code)

    def choose_scenario(room=None, mod_set=desktop_picker.DEFAULT):
        # An app-only update can arrive before an older Windows runtime is replaced.
        if not engine.MAC and not desktop_picker.CLIENT.is_file():
            if (room and ('scenario' in room or room.get('modSet'))) or mod_set not in (desktop_picker.DEFAULT,None):
                raise ValueError('Install the latest Heroes Async app to use this game content.')
            return windows_rooms.pick(win,names,room)
        return desktop_picker.pick(win,room,mod_set)

    def edit_settings():
        nonlocal due
        if busy:return
        if due:win.after_cancel(due)
        due=None
        if client.preferences is None:
            reload_games()
            return
        value=prefs.Settings(win,prefs.current(client),client.last_settings).result
        if value is None:
            due=win.after(30000,reload_games)
            return
        def save():
            prefs.manual_save(client,value)
            return dict(settings_saved=True)
        start(save,'Saving settings to your account…')

    def manage(new,code=None):
        nonlocal due
        if busy:return
        if due:win.after_cancel(due)
        due=None
        try:
            if not ensure_data():return
            if new:
                import mod_selection
                mod_set=None if engine.MAC or getattr(engine,'LINUX',False) else mod_selection.pick(win)
                if mod_set is mod_selection.CANCEL:return
                choice=choose_scenario(mod_set=mod_set)
                if choice:
                    saved=None
                    if account and client.preferences is not None:
                        review=prefs.NewGame(win,choice,client.preferences.get('start')).result
                        if not review:return
                        choice,saved=review
                    def create_room():
                        if saved:prefs.sync(client,'start',saved)
                        code=client.room('/games',**choice)['game']
                        state=client.refresh()
                        created=next((g for g in state['games'] if g['game']==code),None)
                        if not created or (created.get('room') or {}).get('modSet')!=choice.get('modSet'):
                            raise ValueError('This lobby cannot confirm the selected mods. Check My games before retrying.')
                        if (created.get('room') or {}).get('difficulty')!=choice.get('difficulty'):
                            raise ValueError('Could not confirm the difficulty. Check My games before retrying.')
                        return dict(state,focus=code)
                    start(create_room,'Creating game…')
            else:
                code=code or simpledialog.askstring('Join game','Private invitation code',parent=win)
                if code:
                    code=code.strip().lower()
                    start(lambda:dict(invitation=client.room('/invite',code=code),code=code),'Checking invitation…')
        except ValueError as exc:info.config(text=str(exc))
        finally:
            if not standalone:win.grab_set()
            if not busy:due=win.after(30000,reload_games)

    def reload_games():
        nonlocal due
        if due:win.after_cancel(due)
        if account and getattr(getattr(root,'updates',None),'installing',False):
            due=win.after(1000,reload_games)
            return
        def refresh():
            state=client.refresh()
            if account:load_preferences(client)
            return state
        start(refresh,'Syncing games and retrying pending turns…')

    def signin():
        nonlocal client
        try:client = Client(entry.get().strip())
        except ValueError as exc:
            info.config(text=str(exc))
            return
        reload_games()

    def launch():
        g = selected_game()
        if busy or not g or getattr(getattr(root,'updates',None),'installing',False):return
        if (engine.MAC or getattr(engine,'LINUX',False)) and (g.get('room') or {}).get('modSet'):
            info.config(text='Open this modded game in Heroes Async on Windows.')
            return
        if needs_setup(g):
            manage(False,g['game'])
            return
        if g['game'] in problems or g['active']!=g['seat']:return
        if due:win.after_cancel(due)
        if not ensure_data():
            reload_games()
            return
        def run():
            from functools import partial
            play=prefs.automatic(client,process) if account else process
            if account and len((g.get('room') or {}).get('humans',[]))!=1:
                import game_chat
                with game_chat.session(client,g['game']) as folder:
                    client.play(g,partial(play,chat_folder=folder))
            else:
                client.play(g,play)
            return client.refresh()
        start(run,'Opening your turn. End Turn saves locally and submits automatically.')

    def leave(signout=False):
        nonlocal client
        if busy:return
        if due:win.after_cancel(due)
        if account and signout:
            try:windows_signin.forget()
            except OSError:
                info.config(text='Could not remove your saved sign-in. Check your account permissions.')
                return
            alerts.close()
            panel.shell.destroy()
            on_signout(client)
            return
        if standalone and signout and not entry.winfo_manager():
            try:windows_signin.forget()
            except OSError:
                info.config(text='Could not remove the saved sign-in. Check your account permissions.')
                return
            client=None
            alerts.close()
            panel.shell.destroy()
            lobby(root,process,setup,names,standalone=True)
        else:
            client=None
            alerts.close()
            win.destroy()

    login = ttk.Button(controls,text='Sign in',command=signin)
    login.pack(side='left')
    check = ttk.Button(controls,text='Check connection',command=lambda:start(probe,'Checking the lobby without credentials…'))
    check.pack(side='left',padx=8)
    create = ttk.Button(controls,text='New game',command=lambda:manage(True))
    invite = ttk.Button(controls,text='Join game',command=lambda:manage(False))
    code_row = ttk.Frame(footer)
    code_value = tk.StringVar(win)
    ttk.Label(code_row,text='Invitation code').pack(side='left',padx=(0,8))
    code_field = ttk.Entry(code_row,textvariable=code_value,width=28,state='readonly',exportselection=False)
    code_field.pack(side='left',fill='x',expand=True,padx=(0,8))
    copy = ttk.Button(code_row,text='Copy code',command=copy_code,state='disabled')
    copy.pack(side='right')
    play = ttk.Button(controls,text='Play turn',command=launch,style='Gold.TButton')
    close = ttk.Button(controls,text='Close',command=lambda:leave(True))
    close.pack(side='right')
    options_row=ttk.Frame(footer)
    options=ttk.Menubutton(options_row,text='Options',takefocus=True)
    menu=tk.Menu(options,tearoff=False)
    options.configure(menu=menu)
    options.pack(side='right')
    menu.add_command(label='Maps',command=manage_maps)
    if not (engine.MAC or getattr(engine,'LINUX',False)):
        menu.add_command(label='Mods',command=lambda:open_mods(win))
    if account:
        menu.add_command(label='Settings',command=edit_settings)
        def notifications():
            game = selected_game()
            alerts.options(win,game['game'] if game else None)
            update_selected_actions()
        menu.add_command(label='Notifications',command=notifications)
    if not (engine.MAC or getattr(engine,'LINUX',False)):
        menu.add_command(label='Logs',command=lambda:log_options(win))
    if account and not (engine.MAC or getattr(engine,'LINUX',False)):
        menu.add_command(label='Send a bug report or suggestion',command=lambda:show_feedback(win,client))
    menu.add_command(label='Sync now',command=reload_games)
    buttons=(login,check,play,create,invite,copy,close,options)
    if account:
        chat_button=ttk.Button(options_row,text='Chat',command=open_chat,state='disabled')
        buttons+=(chat_button,)
    mute=ttk.Button(options_row,text='Mute game',state='disabled',takefocus=True)
    if account:
        mute.pack(side='left')
        def mute_selected(event):
            game = selected_game()
            return toggle_mute(game['game'] if game else None)
        games.bind('<Alt-m>',mute_selected)

    def fit_lobby(event=None):
        if event is not None and event.widget is not win:
            return
        if not games.winfo_exists() or not table.winfo_manager() or not win.winfo_ismapped():
            return
        width,height = lobby_work_area(win)
        # The Listbox's request is only two rows. Reserve the footer before it.
        minimum = (min(width,max(480,footer.winfo_reqwidth()+max(90,panel.horizontal_inset))),
                   min(height,max(win.minsize()[1],win.winfo_reqheight())))
        if win.minsize()!=minimum:
            win.minsize(*minimum)
        if win.winfo_width()>width or win.winfo_height()>height:
            win.geometry(f'{min(width,win.winfo_width())}x{min(height,win.winfo_height())}')

    fit_pending = None

    def schedule_fit(event=None):
        nonlocal fit_pending
        if event is not None and event.widget is not win:
            return
        if fit_pending is None:
            fit_pending = win.after_idle(finish_fit)

    def finish_fit():
        nonlocal fit_pending
        fit_pending = None
        fit_lobby()

    handler = win.bind('<Configure>',schedule_fit,add='+')
    def remove_fit(event):
        if event.widget is panel.shell:
            win.unbind('<Configure>',handler)
            if fit_pending is not None:
                win.after_cancel(fit_pending)
            win.minsize(*initial_minimum)
    initial_minimum = win.minsize()
    panel.shell.bind('<Destroy>',remove_fit,add='+')
    @lru_cache(maxsize=512)
    def fit_label(text,available,suffix):
        if table_font.measure(text+suffix)<=available:
            return text+suffix
        ellipsis=chr(8230)
        if table_font.measure(ellipsis+suffix)>available:
            suffix=''
        low,high=0,len(text)
        while low<high:
            mid=(low+high+1)//2
            if table_font.measure(text[:mid]+ellipsis+suffix)<=available:
                low=mid
            else:
                high=mid-1
        return text[:low].rstrip()+ellipsis+suffix

    def fit_cell(text,column,suffix=''):
        return fit_label(text,max(0,games.column(column,'width')-8),suffix)

    def layout_columns(width):
        nonlocal column_layout_width
        if width == column_layout_width:
            return
        column_layout_width = width
        border = 4
        available = max(4,width-border)
        day = min(table_font.measure(' Day ')+12,available//8)
        seat = min(table_font.measure(' Your colour ')+12,available//5)
        status = min(table_font.measure(' Waiting for players ')+12,available//3)
        for column,size in (('map',available-day-seat-status),('day',day),('seat',seat),('status',status)):
            if games.column(column,'width')!=size:
                games.column(column,width=size)
        for key,(label,suffix,caption) in table_labels.items():
            games.set(key,'map',fit_cell(label,'map',suffix))
            games.set(key,'status',fit_cell(caption,'status'))

    def play_selected(event):
        if event.type.name=='KeyPress' or games.identify_row(event.y) in games.selection():
            play.invoke()

    games.bind('<<TreeviewSelect>>',choose)
    games.bind('<Double-1>',play_selected)
    games.bind('<Return>',play_selected)
    entry.bind('<Return>',lambda e:login.invoke())
    win.protocol('WM_DELETE_WINDOW',leave)
    if account and hasattr(root,'updates'):
        root.updates.attach(options,menu,controls,lambda:busy or win.grab_current() is not None)
    if account:
        client,state=account
        remember_box.pack_forget()
        results.put(state)
        finish()
    elif standalone:
        try:
            key=windows_signin.load()
            if key:
                entry.insert(0,key)
                remember.set(True)
                win.after_idle(signin)
        except (OSError,ValueError):
            info.config(text='Your saved sign-in is unavailable. Paste your login code again.')
