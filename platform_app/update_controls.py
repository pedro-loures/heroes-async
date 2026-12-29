"""Tk lobby controls for the stable launcher's private update pipe."""
import json
import os
import queue
import sys
import threading
from tkinter import ttk


class Controls:
    def __init__(self,root,token):
        self.token = token
        self.results = queue.Queue()
        self.pending = False
        self.button = None
        self.installing = False
        threading.Thread(target=self.listen,daemon=True).start()
        self.root = root
        root.after(100,self.poll)

    def listen(self):
        with os.fdopen(os.dup(sys.stdin.fileno()),'rb') as stream:
            for line in stream:
                self.results.put(json.loads(line))
        self.results.put(dict(status='failed'))

    def attach(self,options,menu,controls,busy):
        row = options.master
        self.options = options
        self.menu = menu
        menu.add_separator()
        menu.add_command(label='Check for updates',command=lambda:self.send('check'),state='disabled')
        self.check_index = menu.index('end')
        self.busy = busy
        self.controls = controls
        self.label = ttk.Label(row,text='')
        self.label.pack(side='left')
        self.button = ttk.Button(row,text='Update and restart')
        self.later = ttk.Button(row,text='Later',command=self.dismiss)
        if not self.pending:
            self.send('check')

    def dismiss(self):
        self.later.pack_forget()
        self.label.config(text='')
        self.button.pack_forget()
        self.menu.entryconfigure(self.check_index,state='normal')

    def send(self,action,digest=None):
        if self.pending:
            return
        if action=='install' and self.busy():
            self.label.config(text='Finish your current action first.')
            return
        self.pending = True
        if action=='install':
            self.installing = True
            self.enabled = [self.options] + [b for b in self.controls.winfo_children() if b.instate(['!disabled'])]
            for button in self.enabled:
                button.state(['disabled'])
        self.later.pack_forget()
        self.button.pack_forget()
        self.menu.entryconfigure(self.check_index,state='disabled')
        self.label.config(text='Checking for updates...' if action=='check' else 'Heroes Async will restart when ready.')
        try:
            print(json.dumps(dict(request=self.token,action=action,digest=digest)),flush=True)
        except OSError:
            self.results.put(dict(status='failed'))

    def poll(self):
        self.root.after(100,self.poll)
        try:
            reply = self.results.get_nowait()
        except queue.Empty:
            return
        self.pending = False
        if self.installing:
            self.installing = False
            for button in self.enabled:
                if button.winfo_exists():
                    button.state(['!disabled'])
        if not self.button or not self.button.winfo_exists():
            return
        if self.check_index is None:
            return
        status = reply['status']
        if status=='restart' and reply.get('token')==self.token:
            if not self.busy() and self.root.grab_current() is None:
                self.root.destroy()
                return
            status = 'failed'
        self.dismiss()
        if status=='disabled':
            # A preview launcher can expose the pipe without a configured feed.
            self.menu.delete(self.check_index-1,self.check_index)
            self.check_index = None
            return
        if status=='available':
            self.label.config(text='Update available')
            self.button.pack(side='right',padx=(0,8))
            self.button.config(command=lambda:self.send('install',reply['digest']))
            self.later.pack(side='right',padx=8)
        else:
            self.label.config(text={
                'current':'Heroes Async is up to date.',
                'updated':'Update installed.',
                'restored':'Update failed. Your previous version is back.',
                'failed':'Update unavailable. Try again later.'
            }[status])
