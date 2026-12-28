"""The desktop scenario picker. Only the local player's starting choices are editable."""
import tkinter as tk
from tkinter import ttk
import zlib

from engine import DATA
import lobby_theme as theme
import roster
import scenario_art

TOWNS = ('Castle','Rampart','Tower','Inferno','Necropolis','Dungeon','Stronghold','Fortress','Conflux')
BONUSES = ('Artifact','Gold','Resources')
RESOURCE_FRAMES = (0,1,2,3,0,5,0,0,3)
COLUMNS = ('Starting town','Starting hero','Bonus')
SIZE_NAMES = ('Small','Medium','Large','Extra large')
MAP_ERRORS = (ValueError,OSError,EOFError,zlib.error)
MAP_ERROR = 'Map verification failed. Run Set up game data.'
WIDTH, HEIGHT = 914, 590


def allowed_towns(name, seat):
    game = roster.MAPS[name]
    mask = game['masks'][game['seats'].index(seat)]
    return [i for i in range(len(TOWNS)) if mask & (1 << i)]


def allowed_heroes(name, town, invitation):
    blocked = set(roster.MAPS[name]['excluded'])
    if invitation:
        blocked.update(c[1] for c in invitation['choices'] if c)
    return [i for i in range(16*town,16*town+16) if i not in blocked] if town >= 0 else []


class ScenarioPicker:
    def __init__(self, win, names, maps, invitation):
        self.win, self.names, self.invitation = win, names, invitation
        self.result = None
        panel = theme.panel(win, DATA, dialog=True, scenario=True)
        self.menu = win._root()._heroes_pics
        pictures, self.heroes = scenario_art.load(DATA)
        self.art = {key:tk.PhotoImage(master=win, data=ppm, format='PPM') for key,ppm in pictures.items()}
        self.images = {}
        self.details = {}
        for name in maps:
            try:
                self.details[name] = roster.resolve(name,details=True)[1]
            except MAP_ERRORS:
                self.details[name] = None

        # Keep the original portrait sizes. Scroll only on displays too small for the dialog.
        width = min(WIDTH, win.winfo_screenwidth()-62)
        height = min(HEIGHT, win.winfo_screenheight()-132)
        self.canvas = c = tk.Canvas(panel,width=width,height=height,bg=theme.BLUE,highlightthickness=0,
                                    scrollregion=(0,0,WIDTH,HEIGHT))
        if height < HEIGHT:
            bar = ttk.Scrollbar(panel,orient='vertical',command=c.yview)
            c.config(yscrollcommand=bar.set)
            bar.pack(side='right',fill='y')
            win.bind('<MouseWheel>',lambda e:c.yview_scroll(-1 if e.delta>0 else 1,'units'))
        if width < WIDTH:
            bar = ttk.Scrollbar(panel,orient='horizontal',command=c.xview)
            c.config(xscrollcommand=bar.set)
            bar.pack(side='bottom',fill='x')
        c.pack()
        win.resizable(False,False)
        win.bind('<Escape>',lambda e:self.back())
        self.select(maps[0])

    def select(self, name):
        self.name = name
        self.seats = roster.MAPS[name]['seats']
        self.roles, self.taken = {}, {}
        self.choice = [-1,-1,-1]
        if self.invitation:
            humans = self.invitation['humans']
            for slot,pick in zip(humans,self.invitation['choices']):
                if pick is not None:
                    self.taken[slot] = pick
                else:
                    self.roles[slot] = 'Open' if self.roles else 'Me'
        else:
            for i,slot in enumerate(self.seats):
                self.roles[slot] = 'Me' if i==0 else 'Invite' if i==1 else 'AI'
        self.draw()

    @property
    def me(self):
        return next((s for s,role in self.roles.items() if role=='Me'),None)

    def town(self, seat, value):
        # A fixed map slot has a known town even with the unmodified map-default request.
        towns = allowed_towns(self.name,seat)
        return towns[0] if len(towns)==1 else value

    def role_changed(self, seat, role):
        before = self.me
        if role == 'Me' and before is not None and seat != before:
            self.roles[before] = 'Open' if self.invitation else 'Invite'
        self.roles[seat] = role
        if self.me is not None and self.choice[0] not in allowed_towns(self.name,self.me):
            self.choice[:2] = [-1,-1]
            if self.choice[2] == 2:
                self.choice[2] = -1
        self.draw()

    def options(self, column):
        if column == 0:
            towns = allowed_towns(self.name,self.me)
            return [-1]+towns if len(towns)>1 else towns
        town = self.town(self.me,self.choice[0])
        if column == 1:
            return [-1]+allowed_heroes(self.name,town,self.invitation)
        return [-1,0,1,2] if town>=0 else [-1,0,1]

    def open_choices(self, column):
        # A hero needs a specific town. Guide the player through it in the same panel.
        if column == 1 and self.town(self.me,self.choice[0]) < 0:
            self.draw(0,follow=True)
        else:
            self.draw(column)

    def choose(self, column, value):
        if column == 0 and value != self.town(self.me,self.choice[0]):
            self.choice[1] = -1
            if value == -1 and self.choice[2] == 2:
                self.choice[2] = -1
        if (column == 1 and value >= 0) or (column == 2 and value == 2):
            self.choice[0] = self.town(self.me,self.choice[0])
        self.choice[column] = value
        self.draw(1 if self.follow and value >= 0 else None)

    def back(self):
        if self.gallery is None:
            self.win.destroy()
        else:
            self.draw()

    def accept(self):
        humans = [s for s,role in self.roles.items() if role!='AI']
        if self.me is None:
            self.canvas.itemconfigure(self.note,text='Choose a colour for yourself. Other colours can be AI.'
                                      if not self.invitation else 'Choose an open colour for yourself.')
            return
        try:
            roster.resolve(self.name)
        except MAP_ERRORS:
            self.canvas.itemconfigure(self.note,text=MAP_ERROR)
            return
        self.result = dict(seat=self.me,choice=self.choice.copy())
        if not self.invitation:
            self.result.update(map=self.name,humans=humans)
        self.win.destroy()

    def text(self, x, y, label, size=15, color=theme.GOLD, *, bold=True, anchor='center', **kwargs):
        font = ('Georgia' if bold else 'Arial',-size,'bold' if bold else 'normal')
        if bold and size >= 16:
            self.canvas.create_text(x+1,y+2,text=label,font=font,fill='#080810',anchor=anchor,**kwargs)
        return self.canvas.create_text(x,y,text=label,font=font,fill=color,anchor=anchor,**kwargs)

    def box(self, x, y, w, h, texture):
        c = self.canvas
        if texture in self.menu:
            key = (texture,w,h)
            if key not in self.images:
                tile = tk.PhotoImage(master=c,width=w,height=h)
                tile.tk.call(tile,'copy',self.menu[texture],'-to',0,0,w,h)
                self.images[key] = tile
            c.create_image(x,y,anchor='nw',image=self.images[key])
        else:
            c.create_rectangle(x,y,x+w,y+h,fill=theme.BLUE if texture=='blue' else theme.NAVY,outline='')
        if texture != 'blue':
            c.create_rectangle(x,y,x+w,y+h,outline='#030717',width=3)
            c.create_rectangle(x,y,x+w,y+h,outline=theme.BRASS)

    def button(self, x, y, w, h, label, command, image=None, *, selected=False, compact=False, side=False):
        bg = theme.GILT if selected else theme.DARK
        fg = '#241300' if selected else theme.INK
        b = tk.Button(self.canvas,text=label,command=command,compound='left' if side else 'top',
                      font=('Georgia',-12 if compact else -14,'bold'),padx=0,pady=0,
                      bg=bg,fg=fg,activebackground=theme.GOLD,activeforeground='#271407',
                      relief='raised',bd=2,highlightthickness=0,cursor='hand2',takefocus=True)
        if image:
            b.config(image=image)
        b.bind('<Enter>',lambda e:b.configure(bg=theme.GOLD,fg='#271407'))
        b.bind('<Leave>',lambda e:b.configure(bg=bg,fg=fg))
        b.bind('<Return>',lambda e:b.invoke())
        self.canvas.create_window(x,y,width=w,height=h,window=b)
        return b

    def icon(self, column, value, town, small=False):
        if column == 2:
            index = {-1:10,0:9,1:8}.get(value)
            key = ('bonus',RESOURCE_FRAMES[town] if index is None else index)
        else:
            key = ('town' if column==0 else 'hero',value)
        pic = self.art.get(key)
        if pic and small:
            if key not in self.images:
                self.images[key] = pic.subsample(2)
            return self.images[key]
        return pic

    def label(self, column, value):
        if value == -1:
            return 'Random'
        if column == 0:
            return TOWNS[value]
        if column == 1:
            return self.heroes[value] if value < len(self.heroes) else f'Hero {value+1}'
        return BONUSES[value]

    def draw(self, gallery=None, follow=False):
        self.gallery, self.follow = gallery, follow
        c = self.canvas
        for widget in c.winfo_children():
            widget.destroy()
        c.delete('all')
        self.box(0,0,WIDTH,HEIGHT,'blue')
        self.text(457,25,'Choose your seat' if self.invitation else 'Select a scenario',27)
        self.scenarios()
        self.box(353,52,548,471,'navy')
        if gallery is None:
            self.players()
        else:
            self.choices()
        hint = 'Choose your town, hero and bonus, or leave them random.'
        if self.me is None:
            hint = 'Choose an open colour.' if self.roles else 'All the seats are taken.'
        elif gallery == 2 and self.town(self.me,self.choice[0])<0:
            hint = 'Choose a town first to unlock the resource bonus.'
        elif gallery is not None:
            hint = 'Choose a town to see its heroes.' if follow else 'Select a picture or go back to keep your current choice.'
        self.note = self.text(457,538,hint,14,theme.INK,bold=False)
        actions = [('Back',self.back)] if gallery is not None else [
            ('Join' if self.invitation else 'Create',self.accept),('Cancel',self.win.destroy)]
        for i,(label,command) in enumerate(actions):
            b = theme.action(c,label,command,i==0,width=143,height=32)
            b.config(font=('Georgia',-15,'bold'),cursor='hand2')
            c.create_window(457+(2*i+1-len(actions))*79,568,window=b,width=146,height=36)

    def scenarios(self):
        self.box(13,52,327,350,'navy')
        self.text(176,74,'Scenario' if self.invitation else 'Available scenarios',20)
        y = 112
        for name,info in self.details.items():
            image = self.art.get(('size',info['size']//36-1)) if info else None
            b = self.button(176,y,305,36,name,lambda n=name:self.select(n) if n!=self.name else None,
                            image,selected=name==self.name,side=True)
            b.config(anchor='w',padx=8)
            y += 38
        info = self.details[self.name]
        if info:
            index = info['size']//36-1
            size = info['size']
            levels = 'Two levels' if info['levels']==2 else 'One level'
            self.text(26,y+1,f'{SIZE_NAMES[index]}  ·  {size} × {size}  ·  {levels}',15,anchor='w')
            if len(set(info['teams'])) < len(self.seats):
                teams = {}
                for seat,team in zip(self.seats,info['teams']):
                    teams.setdefault(team,[]).append(self.names[seat])
                mode = ' vs. '.join(' & '.join(t) for t in teams.values())
            else:
                mode = f'{len(self.seats)} players  ·  Free-for-all'
            self.text(26,y+23,mode,14,theme.INK,anchor='w')
            self.text(26,y+40,' '.join(info['description'].split()),14,theme.INK,
                      anchor='nw',width=299,bold=False)
            if self.invitation:
                self.text(26,293,'Your invitation',17,anchor='w')
                self.text(26,315,'Choose an open colour. You can change your own starting options before joining.',
                          15,theme.INK,anchor='nw',width=292,bold=False)
        else:
            self.text(26,y,MAP_ERROR,15,theme.INK,anchor='nw',width=290)
        self.box(13,415,327,108,'navy')
        if self.me is None:
            self.text(176,468,'Select Me for your colour.',15)
            return
        towns = allowed_towns(self.name,self.me)
        self.text(176,435,('Town for ' if len(towns)==1 else 'Towns for ')+self.names[self.me],17)
        for i,town in enumerate(towns):
            icon = self.icon(0,town,town,small=True)
            x = 176+(i-(len(towns)-1)/2)*34
            b = self.button(x,471,33,38,'' if icon else TOWNS[town][:2],lambda t=town:self.choose(0,t),icon,
                            selected=self.town(self.me,self.choice[0])==town,compact=True)
            b.bind('<Enter>',lambda e,t=town:self.canvas.itemconfigure(self.tip,text=TOWNS[t]),add='+')
            b.bind('<Leave>',lambda e:self.canvas.itemconfigure(self.tip,text=help_text),add='+')
        help_text = (TOWNS[towns[0]]+' is fixed by this map.' if len(towns)==1
                     else 'Select a town here or in your row.')
        self.tip = self.text(176,505,help_text,14,theme.INK,bold=False)

    def players(self):
        c = self.canvas
        self.text(627,74,'Advanced options',20)
        centers = (430,564,696,827)
        for x,label in zip(centers,('Player',)+COLUMNS):
            self.text(x,104,label,15)
        compact = len(self.seats)>4
        height = 49 if compact else 97
        for i,seat in enumerate(self.seats):
            y = 119+i*height
            c.create_line(365,y,889,y,fill='#887754')
            flag = self.art.get(('flag',seat))
            if flag:
                if compact:
                    key = ('flag',seat)
                    if key not in self.images:
                        self.images[key] = flag.subsample(2)
                    flag = self.images[key]
                c.create_image(381 if compact else 397,y+(25 if compact else 32),image=flag)
            self.text(445 if compact else 452,y+(11 if compact else 32),self.names[seat],14 if compact else 15)
            x,cy = (445,y+33) if compact else (430,y+73)
            if seat in self.roles:
                items = ('Me','Open') if self.invitation else ('Me','Invite','AI')
                b = ttk.Combobox(c,values=items,state='readonly',font=('Georgia',-13,'bold'))
                b.set(self.roles[seat])
                b.bind('<<ComboboxSelected>>',lambda e,s=seat:self.role_changed(s,e.widget.get()))
                c.create_window(x,cy,window=b,width=94 if compact else 109,height=24 if compact else 28)
            else:
                self.text(x,cy,'Taken' if seat in self.taken else 'AI',14,theme.INK)
            mine = self.me==seat
            row = list(self.choice if mine else self.taken.get(seat,[-1,-1,-1]))
            row[0] = self.town(seat,row[0])
            for col,value in enumerate(row):
                label = self.label(col,value)
                icon = self.icon(col,value,row[0],compact)
                cx = centers[col+1]
                if mine:
                    c.create_rectangle(cx-63,y+3,cx+63,y+height-3,outline=theme.GOLD)
                    self.button(cx,y+height/2,124,height-8,label,lambda j=col:self.open_choices(j),
                                icon,compact=compact,side=compact)
                else:
                    if icon:
                        c.create_image(cx-43 if compact else cx,y+(24 if compact else 38),image=icon)
                    self.text(cx+12 if compact else cx,y+(24 if compact else 82),label,
                              12 if compact else 14,'#d6d6db')
        if len(self.seats)==2:
            c.create_line(365,318,889,318,fill='#887754')
            self.text(627,352,'Turn order',18)
            self.text(627,385,'  →  '.join(self.names[s] for s in self.seats),16,theme.INK)
            message = ('Join to confirm your colour and starting options.' if self.invitation else
                       'Choose Me for your colour and Invite for the other. After creating the game, use Copy code to invite your opponent.')
            self.text(627,450,message,16,theme.INK,bold=False,width=408,justify='center')

    def choices(self):
        col = self.gallery
        town = self.town(self.me,self.choice[0])
        title = ('Choose a town','Choose a hero','Choose a bonus')[col]
        if col == 1:
            title += ' for '+TOWNS[town]
        self.text(627,79,title,21)
        values = self.options(col)
        if self.follow:
            values = [v for v in values if v>=0]
        cols = min(len(values),5 if len(values)>12 else 4 if len(values)>9 else 3)
        rows = (len(values)+cols-1)//cols
        for i,value in enumerate(values):
            row,cell = divmod(i,cols)
            count = min(cols,len(values)-row*cols)
            x = 627+(cell-(count-1)/2)*(104 if cols==5 else 127)
            y = 308+(row-(rows-1)/2)*101
            self.button(x,y,100 if cols==5 else 118,94,self.label(col,value),
                        lambda v=value:self.choose(col,v),self.icon(col,value,town),
                        selected=value==(town if col==0 else self.choice[col]),compact=cols==5)


def pick(parent,names,invitation=None):
    maps = [name for name in roster.MAPS if (DATA/'Maps'/(name+'.h3m')).is_file()]
    if invitation and invitation['map'] not in maps:
        raise ValueError('Install the matching '+invitation['map']+' map using Set up game data.')
    if not maps:
        raise ValueError('Use Set up game data before creating a game.')
    previous = parent.grab_current()
    win = tk.Toplevel(parent)
    win.withdraw()
    win.title('Choose your seat' if invitation else 'New game')
    win.transient(parent)
    try:
        picker = ScenarioPicker(win,names,[invitation['map']] if invitation else maps,invitation)
        win.update_idletasks()
        w,h = win.winfo_reqwidth(),win.winfo_reqheight()
        x = parent.winfo_rootx()+(parent.winfo_width()-w)//2
        y = parent.winfo_rooty()+(parent.winfo_height()-h)//2
        win.geometry(f'+{max(0,min(x,win.winfo_screenwidth()-w-14))}+{max(0,min(y,win.winfo_screenheight()-h-78))}')
        win.deiconify()
        win.grab_set()
        parent.wait_window(win)
        return picker.result
    finally:
        if win.winfo_exists():
            win.destroy()
        if previous and previous.winfo_exists():
            previous.grab_set()
