"""Email registration and sign-in for the hosted player and isolated tests."""
import json,re,threading,queue,tkinter as tk
from tkinter import ttk
from urllib import request,error
import windows_sync as sync
import windows_signin

def check_host():
    if sync.HOST!=sync.HOSTED_URL and not re.fullmatch(r'http://127\.0\.0\.1:\d+',sync.HOST):
        raise ValueError('Unexpected account service. Please reopen Heroes Async.')

def authenticate(email,password,register):
    check_host()
    email=email.strip().lower()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>254:
        raise ValueError('Enter a valid email address.')
    if not 8<=len(password)<=256:
        raise ValueError('Use a password of 8 to 256 characters.')
    path='/account/register' if register else '/account/login'
    data=dict(email=email,password=password)
    body=json.dumps(data,ensure_ascii=False).encode()
    req=request.Request(sync.HOST+path,body,{'Content-Type':'application/json','Origin':sync.HOST,
                        'User-Agent':sync.USER_AGENT})
    try:
        with request.build_opener(sync.NoRedirect).open(req,timeout=20) as res:
            return sync.Client(json.load(res)['token'])
    except error.HTTPError as exc:
        sync.engine.record('Registration' if register else 'Login',exc)
        raise ValueError({401:'Check your email and password.',409:'This email is already registered. Choose Sign in.',
                          403:'Registration is unavailable. Please try again later.',
                          429:'Too many attempts. Please wait ten minutes.',400:'Check your email and password length.'}
                         .get(exc.code,'Account service unavailable. Please try again.')) from None
    except OSError as exc:
        sync.engine.record('Account connection failed',exc)
        raise ValueError(sync.connection_error(exc)) from None

def show(root,process,setup,names,*,launch_id=None):
    hosted=sync.HOST==sync.HOSTED_URL
    if hosted:
        windows_signin.FILE=sync.HOME/'online-account.dpapi'
    root.title('Heroes Async' if hosted else 'Heroes Async  |  Account test')
    import lobby_theme as theme
    panel=theme.panel(root,sync.DATA)
    def label(text,size=11,color=theme.INK,**opts):
        w=tk.Label(panel,text=text,bg=theme.BLUE,fg=color,font=('Georgia',size,'bold' if size>=11 else 'normal'),anchor='w',justify='left',**opts)
        w.pack(fill='x')
        return w
    label('HEROES ASYNC     /     PRIVATE LOBBY' if hosted else 'HEROES ASYNC     /     LOCAL TEST',10,theme.GOLD)
    heading=label('Sign in',23,theme.GOLD,pady=7)
    if launch_id:
        label('Sign in with the same account as your browser to open your game.',10,wraplength=390)
    label('Sign in to play with friends. New here? Create an account below.' if hosted else
          'This test stays on this PC. Use a test email and a unique password.',10,wraplength=394)
    def field(title,secret=False):
        label(title,pady=6)
        entry=ttk.Entry(panel,width=36,font=('Georgia',12),show='*' if secret else '')
        entry.pack(fill='x',ipady=4)
        return entry
    email=field('Email')
    password=field('Password',True)
    reveal=tk.BooleanVar(root)
    keep=tk.BooleanVar(root)
    def tick(title,var,command=None):
        w=ttk.Checkbutton(panel,text=title,variable=var,command=command)
        w.pack(fill='x')
        return w
    tick('Show password',reveal,lambda:password.config(show='' if reveal.get() else '*'))
    remember=tick('Keep me signed in on this Mac' if sync.engine.MAC else
                  'Keep me signed in on this Windows account',keep)
    note=label('',10,'#f8d391',wraplength=390,pady=7)
    register=False
    busy=False
    output=queue.Queue()
    def toggle():
        nonlocal register
        register=not register
        heading.config(text='Create your account' if register else 'Sign in')
        submit.config(text='Create account' if register else 'Sign in')
        switch.config(text='Already registered? Sign in' if register else 'New here? Create an account')
        note.config(text='Use at least 8 characters. No verification email will be sent.' if register else '')
        password.delete(0,'end')
        reveal.set(False)
        password.config(show='*')
        email.focus_set()
    def start(saved=None):
        nonlocal busy
        if busy:return
        busy=True
        mail,pw,save=email.get(),password.get(),keep.get()
        for w in (email,password,submit,switch,remember):w.config(state='disabled')
        note.config(text='Creating account…' if register else 'Signing in…')
        def work():
            try:
                client=sync.Client(saved) if saved else authenticate(mail,pw,register)
                state=client.refresh()
                sync.load_preferences(client)
                if not saved:
                    if save:windows_signin.remember(client.key)
                    else:windows_signin.forget()
                output.put((client,state))
            except Exception as exc:
                sync.engine.record('Account action failed',exc)
                if saved and isinstance(exc,ValueError):
                    try:windows_signin.forget()
                    except OSError:pass
                    exc=ValueError('Your session ended. Please sign in again.')
                output.put(exc)
        threading.Thread(target=work,daemon=True).start()
        root.after(70,finish)
    def finish():
        nonlocal busy
        try:result=output.get_nowait()
        except queue.Empty:
            root.after(70,finish)
            return
        busy=False
        if isinstance(result,Exception):
            for w in (email,password,submit,switch,remember):w.config(state='normal')
            note.config(text=str(result) if isinstance(result,(ValueError,sync.Offline)) else 'Sign-in failed. Please try again.')
            return
        panel.shell.destroy()
        def signout(client):
            def revoke():
                try:client.fetch('/account/logout',b'{}')
                except (ValueError,sync.Offline):pass
            revoke()
            show(root,process,setup,names)
        sync.lobby(root,process,setup,names,standalone=True,account=result,on_signout=signout,launch_id=launch_id)
    submit=theme.action(panel,'Sign in',start,primary=True)
    submit.pack(fill='x')
    switch=theme.action(panel,'New here? Create an account',toggle)
    switch.pack(fill='x',pady=(8,0))
    if not sync.engine.MAC:
        theme.action(panel,'Mods',lambda:sync.open_mods(root)).pack(fill='x',pady=(8,0))
    password.bind('<Return>',lambda event:start())
    email.bind('<Return>',lambda event:password.focus_set())
    root.protocol('WM_DELETE_WINDOW',root.destroy)
    email.focus_set()
    try:saved=windows_signin.load()
    except (ValueError,OSError):saved=None
    if saved:
        keep.set(True)
        start(saved)
