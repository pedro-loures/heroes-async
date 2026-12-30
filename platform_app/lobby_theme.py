"""Heroes menu presentation for the shared Windows/macOS Tk player."""
import tkinter as tk
from tkinter import ttk
import lobby_art

BLUE='#102b60'
NAVY='#0b1d3c'
INK='#fff2ce'
GOLD='#ffdc80'
BRASS='#bd9953'
DARK='#060e20'
LEATHER='#432814'
GILT='#e4bc70'
SEAT_COLORS=('#d82922','#265aff','#c3996a','#279749','#fd8524','#b64bda','#16b9b3','#f09fc0')


def _photo(root,key,data):
    """Convert the known local menu bitmap layouts to Tk's built-in PPM format."""
    if key=='menu':
        w,h=800,600
        pixels=data[54:]
        rgb=bytearray(len(pixels))
        for channel in range(3):rgb[channel::3]=pixels[2-channel::3]
    else:
        _,w,h=lobby_art.BITMAPS[key]
        stride=((w+3)//4)*4
        indices=b''.join(data[1078+y*stride:1078+y*stride+w] for y in reversed(range(h)))
        rgb=bytearray(w*h*3)
        for channel in range(3):rgb[channel::3]=indices.translate(data[56-channel:1078:4])
    return tk.PhotoImage(master=root,data=f'P6 {w} {h} 255\n'.encode()+rgb,format='PPM')


def _style(win):
    s=ttk.Style(win)
    if s.theme_use()!='clam':s.theme_use('clam')
    s.configure('.',background=BLUE,foreground=INK,font=('Georgia',11),bordercolor=BRASS,
                lightcolor=BRASS,darkcolor='#271708',focuscolor=GOLD)
    s.configure('TLabel',background=BLUE,foreground=INK)
    s.configure('Heading.TLabel',foreground=GOLD,font=('Georgia',21,'bold'))
    s.configure('Caption.TLabel',foreground=GOLD,font=('TkDefaultFont',10,'bold'))
    s.configure('TFrame',background=BLUE)
    s.configure('TCheckbutton',background=BLUE,foreground=INK,indicatorbackground=DARK)
    s.map('TCheckbutton',background=[('active',NAVY)],indicatorbackground=[('selected',GILT)])
    for kind in ('TEntry','TCombobox'):
        s.configure(kind,fieldbackground=DARK,background=LEATHER,foreground=INK,
                    insertcolor=INK,arrowcolor=GOLD,padding=4)
        s.map(kind,fieldbackground=[('readonly',DARK),('disabled',NAVY)],
              foreground=[('readonly',INK),('disabled','#adb7c7')],background=[('active',LEATHER)])
    for style,bg,fg,hover in [('TButton',LEATHER,INK,'#654524'),('TMenubutton',LEATHER,INK,'#654524'),('Gold.TButton',GILT,'#251305',GOLD)]:
        s.configure(style,background=bg,foreground=fg,font=('Georgia',10,'bold'),padding=(9,7),width=0)
        s.map(style,background=[('disabled','#283555'),('active',hover)],
              foreground=[('disabled','#91a1ba'),('!disabled',fg)])
    win.option_add('*TCombobox*Listbox.background',DARK)
    win.option_add('*TCombobox*Listbox.foreground',INK)
    return s


def panel(win,data,*,wide=False,dialog=False,scenario=False):
    win.configure(bg='#060b14')
    s=_style(win)
    root=win._root()
    if getattr(root,'_heroes_path',None)!=data:
        root._heroes_path=data
        root._heroes_pics={}
        for key,bmp in lobby_art.desktop_bitmaps(data).items():
            try:root._heroes_pics[key]=_photo(win,key,bmp)
            except (ValueError,tk.TclError):continue
    pics=root._heroes_pics
    outer=tk.Frame(win,bg='#060b14')
    outer.pack(fill='both',expand=True)
    if 'menu' in pics and not dialog:
        side=tk.Frame(outer,bg='#060b14')
        picture=pics['menu'].zoom(3).subsample(4)
        side.picture=picture
        tk.Label(side,image=picture,anchor='nw',bg='#060b14',bd=0).place(x=0,y=0,relwidth=1,height=450)
        name=tk.Label(side,text='Heroes Async',bg='#080b10',fg=GOLD,font=('Georgia',18,'bold'),
                      highlightbackground=BRASS,highlightthickness=1,pady=6)
        name.place(relx=.04,rely=.97,relwidth=.92,anchor='sw')
        side.configure(width=392,height=508)
        side.pack(side='left',fill='y')
    else:side=None
    rim=tk.Frame(outer,bg=BRASS,bd=4,relief='ridge')
    rim.pack(fill='both',expand=True,padx=6,pady=6)
    inset=5
    if 'frame' in pics:
        rim.config(bd=0)
        if 'Heroes.border' not in s.element_names():
            s.element_create('Heroes.border','image',pics['frame'],border=14,sticky='nsew')
            s.layout('Heroes.TFrame',[('Heroes.border',{'sticky':'nsew'})])
        ttk.Frame(rim,style='Heroes.TFrame').place(relwidth=1,relheight=1)
        inset=14
    surface=tk.Frame(rim,bg=BLUE)
    surface.pack(fill='both',expand=True,padx=inset,pady=inset)
    if 'blue' in pics:
        texture=tk.PhotoImage(master=win,width=950,height=750)
        texture.tk.call(texture,'copy',pics['blue'],'-to',0,0,950,750)
        surface.texture=texture
        tk.Label(surface,image=texture,anchor='nw',bg=BLUE,bd=0).place(relwidth=1,relheight=1)
    pad=0 if scenario else 12 if dialog else 17
    inner=tk.Frame(surface,bg=BLUE,padx=0 if scenario else 9,pady=0 if scenario else 6)
    inner.pack(fill='both',expand=True,padx=pad,pady=pad)
    inner.shell=outer
    inner.horizontal_inset = 2 * (6 + int(rim.cget('bd')) + inset + pad + int(inner.cget('padx')))
    if side:
        # Base sidebar visibility on the client width and scale. A wrapped
        # label's requested width varies when the sidebar changes the viewport.
        def adjust(event=None):
            if event is not None and event.widget is not win:
                return
            if not outer.winfo_exists() or not win.winfo_ismapped():
                return
            scale = win.winfo_fpixels('1i') / 96
            content_width = 718 if wide else 548
            minimum = side.winfo_reqwidth() + round(content_width * scale)
            if win.winfo_width() < minimum:
                if side.winfo_manager():
                    side.pack_forget()
            elif not side.winfo_manager():
                side.pack(before=rim,side='left',fill='y')

        def cleanup(event):
            if event.widget is outer:
                win.unbind('<Configure>',handler)
                win.after_cancel(initial)
        handler=win.bind('<Configure>',adjust,add='+')
        initial=win.after_idle(adjust)
        outer.bind('<Destroy>',cleanup)
    return inner


def action(parent,text,command,primary=False,width=420,height=36):
    pics=getattr(parent._root(),'_heroes_pics',{})
    bg=GILT if primary else LEATHER
    fg='#251305' if primary else INK
    button=tk.Button(parent,text=text,command=command,font=('Georgia',12,'bold'),pady=6,
                     bg=bg,fg=fg,activebackground=GOLD if primary else '#633f1c',
                     activeforeground=fg,relief='raised',bd=2,highlightbackground=BRASS)
    key='gold' if primary else 'leather'
    if key in pics:
        tile=tk.PhotoImage(master=parent,width=width,height=height)
        tile.tk.call(tile,'copy',pics[key],'-to',0,0,width,height)
        button.tile=tile
        button.configure(image=tile,compound='center',pady=0,padx=0)
    return button


def show_seats(strip,before,game,names,maps):
    for child in strip.winfo_children():child.destroy()
    room=(game or {}).get('room')
    if not room:
        strip.pack_forget()
        return
    humans=room['humans']
    colors=('#d82922','#265aff','#c3996a','#279749','#fd8524','#b64bda','#16b9b3','#f09fc0')
    for i,seat in enumerate(maps.get(room['map'],room.get('scenario',{})).get('seats',humans)):
        role='AI'
        if seat in humans:
            role='You' if seat==game['seat'] else 'Setting up' if seat in room.get('pending',[]) else 'Joined' if room['choices'][humans.index(seat)] else 'Open'
        tile=tk.Frame(strip,bg=DARK,highlightbackground='#526180',highlightthickness=1,padx=6,pady=4)
        tile.grid(row=i//4,column=i%4,sticky='ew',padx=2,pady=2)
        strip.grid_columnconfigure(i%4,weight=1,uniform='seats')
        flag=tk.Canvas(tile,width=16,height=28,bg=DARK,highlightthickness=0)
        flag.create_polygon(1,2,15,2,15,25,8,19,1,25,fill=colors[seat])
        flag.create_line(0,1,16,1,fill=GOLD,width=2)
        flag.pack(side='left',padx=(0,5))
        tk.Label(tile,text=names[seat],fg=GOLD,bg=DARK,font=('Georgia',9)).pack(anchor='w')
        tk.Label(tile,text=role,fg=INK,bg=DARK,font=('Georgia',10,'bold')).pack(anchor='w')
    strip.pack(before=before,fill='x',pady=4)
