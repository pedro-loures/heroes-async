"""Player choice of classic play or an installed VCMI mod preset."""
import tkinter as tk
from tkinter import ttk

import hota
import mod_snapshot

CANCEL = object()


def choices():
    rows = [('Classic game', None)]
    if hota.CATALOG.get('modSet') and hota.installed():
        rows.append(('Horn of the Abyss', hota.CATALOG['modSet']))
    seen = {value for _, value in rows}
    for profile in mod_snapshot.available_profiles():
        try:
            snapshot = mod_snapshot.identify(profile)
            mods = snapshot['identity']['mods']
            if not mods or snapshot['sha256'] in seen:
                continue
            seen.add(snapshot['sha256'])
            label = ', '.join(m['id']+' '+m['version'] for m in mods)
            rows.append(('VCMI mods: '+label, snapshot['sha256']))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return rows


def describe(mod_set):
    if mod_set == hota.CATALOG.get('modSet') and mod_set is not None:
        if not hota.profile():
            raise ValueError('This game needs Horn of the Abyss. Open Options → Mods and install the matching version.')
        return 'Horn of the Abyss'
    for label, digest in choices():
        if digest == mod_set:
            return label
    raise ValueError('This game needs the same enabled mods as the host. Open Options → Mods and install the matching versions.')


def pick(parent):
    """Return a selected fingerprint, None for classic, or CANCEL."""
    rows = choices()
    if len(rows) == 1:
        return None
    win = tk.Toplevel(parent)
    win.title('Choose game content')
    win.transient(parent)
    ttk.Label(win,text='Choose what to play',padding=(16,14,16,4)).pack(anchor='w')
    ttk.Label(win,text='Friends need the same mods and versions. Some mod-added maps and factions are not available yet.',
              padding=(16,0,16,8),wraplength=440).pack(anchor='w')
    listing=tk.Listbox(win,width=60,height=min(8,len(rows)),exportselection=False)
    listing.pack(fill='both',expand=True,padx=16)
    for label,_ in rows:listing.insert('end',label)
    listing.selection_set(0)
    result=[CANCEL]
    def accept():
        selected=listing.curselection()
        if selected:
            result[0]=rows[selected[0]][1]
            win.destroy()
    controls=ttk.Frame(win,padding=12)
    controls.pack(fill='x')
    ttk.Button(controls,text='Continue',command=accept).pack(side='left')
    ttk.Button(controls,text='Cancel',command=win.destroy).pack(side='right')
    win.protocol('WM_DELETE_WINDOW',win.destroy)
    win.bind('<Escape>',lambda _:win.destroy())
    win.bind('<Return>',lambda _:accept())
    previous=parent.grab_current()
    win.grab_set()
    try:parent.wait_window(win)
    finally:
        if win.winfo_exists():win.destroy()
        if previous and previous.winfo_exists():previous.grab_set()
    return result[0]
