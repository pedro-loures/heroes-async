"""Local Tk development check. No live accounts or network."""
import json
import tkinter as tk
from tkinter import ttk
from tkinter.scrolledtext import ScrolledText
import windows_sync as sync


class LocalChat:
    def __init__(self):
        self.rows=[dict(id=1,seat=1,username='sofia',sent=1000,body='Hello Red')]
        self.seen=0
        self.nonces=[]

    def fetch(self,path,body=None):
        assert path.split('?')[0]=='/matches/demo/chat'
        if not body:
            if '?before=' in path:
                assert path.endswith('?before=2')
                rows=self.rows[:1]
            elif '?after=' in path:
                rows=[m for m in self.rows if m['id']>int(path.split('=')[1])]
            else:rows=self.rows[1:]
            return json.dumps(dict(username='miguel',messages=rows,older='?' not in path)).encode(),{}
        data=json.loads(body)
        if 'seen' in data:
            self.seen=data['seen']
        else:
            self.nonces.append(data['nonce'])
            if len(self.nonces)==1:raise sync.Offline('Test connection failure')
            self.rows.append(dict(id=10,seat=0,username='miguel',sent=2000,body=data['body']))
        return b'{"ok":true,"id":10}',{}


def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


if __name__=='__main__':
    sync.engine.MAC=True
    root=tk.Tk()
    root.withdraw()
    client=LocalChat()
    palette=['#ff9285','#86bcff','#edc797','#88df9a','#ffaf64','#de9aff','#5de2d9','#ffacd1']
    client.rows=[dict(id=i+1,seat=i,username='author'+str(i),sent=900+i,body='test') for i in range(8)]
    client.rows.append(dict(id=9,seat=1,username='sofia',sent=1000,body='Hello Red'))
    passed=[]
    def drive():
        dialog=root.winfo_children()[0]
        controls=list(widgets(dialog))
        send=next(w for w in controls if isinstance(w,ttk.Button) and w['text']=='Send')
        draft=next(w for w in controls if isinstance(w,ttk.Entry))
        history=next(w for w in controls if isinstance(w,ScrolledText))
        log=history.get('1.0','end')
        if send.instate(['!disabled']) and client.seen:
            if 'author0' not in log:
                earlier=next(w for w in controls if isinstance(w,ttk.Button) and w['text']=='Earlier messages')
                earlier.invoke()
            elif not client.nonces:
                assert 'sofia · ' in log and '\nHello Red\n' in log
                draft.insert(0,'Hello Blue')
                send.invoke()
            elif len(client.nonces)==1:
                assert draft.get()=='Hello Blue'
                send.invoke()
            elif client.seen==10:
                assert log.count('author0')==1 and log.index('author0')<log.index('author1')
                assert client.nonces[0]==client.nonces[1]
                assert 'miguel (you) · ' in log and '\nHello Blue\n' in log and not draft.get()
                for author,seat,color in [('sofia','1','#86bcff'),('miguel','0','#ff9285')]:
                    assert seat in history.tag_names(history.search(author,'1.0'))
                    assert history.tag_cget(seat,'foreground')==color
                for i,color in enumerate(palette):
                    assert str(i) in history.tag_names(history.search('author'+str(i),'1.0'))
                    assert history.tag_cget(str(i),'foreground')==color
                passed.append(True)
                dialog.destroy()
                return
        root.after(30,drive)
    root.after(30,drive)
    root.after(6000,lambda:root.winfo_children()[0].destroy())
    sync.show_chat(root,client,dict(game='demo',seat=0),['Red','Blue'])
    root.destroy()
    assert passed
    print('Passed: native display, read markers, retained draft, retry and send')
