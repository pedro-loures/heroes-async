"""Local alerts for the signed-in desktop lobby."""
import io
import json
import os
import struct
import sys
import threading
import wave
import tkinter as tk
from tkinter import ttk

import lobby_theme as theme

EVENTS = {'joined':'Player joined', 'chat':'New chat'}
SOUND_EFFECTS = {'joined': b'BUTTON', 'chat': b'CHAT'}


def refresh_unread(client, offline):
    if getattr(client, '_chat_folder', None) != client.folder:
        client._chat_folder = client.folder
        client.unread = set()
        client.chat_known = False
    client.chat_fresh = False
    try:
        ids = json.loads(client.fetch('/chat')[0])
    except (offline, ValueError, TypeError):
        return
    if isinstance(ids, list) and all(isinstance(i, str) and i for i in ids):
        client.unread = set(ids)
        client.chat_known = True
        client.chat_fresh = True


# Standard IMA ADPCM quantizer steps. WAV stores the low nibble first.
IMA_STEPS = (
    7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31,
    34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143,
    157, 173, 190, 209, 230, 253, 279, 307, 337, 371, 408, 449, 494, 544,
    598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707,
    1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871,
    5358, 5894, 6484, 7132, 7845, 8630, 9493, 10442, 11487, 12635,
    13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767,
)
IMA_INDEX = (-1, -1, -1, -1, 2, 4, 6, 8)


def riff_chunks(sound):
    if sound[:4] != b'RIFF' or sound[8:12] != b'WAVE':
        raise ValueError('Expected RIFF WAVE')
    size, = struct.unpack_from('<I', sound, 4)
    if size + 8 != len(sound):
        raise ValueError('Invalid RIFF size')
    chunks = {}
    offset = 12
    while offset < len(sound):
        tag, size = struct.unpack_from('<4sI', sound, offset)
        start = offset + 8
        end = start + size
        offset = end + size % 2
        if offset > len(sound):
            raise ValueError('Truncated WAVE chunk')
        if tag in (b'fmt ', b'fact', b'data'):
            if tag in chunks:
                raise ValueError('Duplicate WAVE chunk')
            chunks[tag] = sound[start:end]
    return chunks


def ima_button_wave(chunks):
    header = chunks.get(b'fmt ', b'')
    codec, channels, rate, _, alignment, bits, extra, block_frames = struct.unpack_from(
        '<HHIIHHHH', header)
    if (codec != 17 or channels != 1 or bits != 4 or not 8000 <= rate <= 48000
            or not 4 <= alignment <= 4096 or not 2 <= extra <= len(header) - 18
            or block_frames != 1 + (alignment - 4) * 2):
        raise ValueError('Unsupported IMA WAVE layout')
    frame_count, = struct.unpack_from('<I', chunks.get(b'fact', b''))
    payload = chunks.get(b'data', b'')
    if not 0 < frame_count <= rate or not payload:
        raise ValueError('Menu effect duration out of bounds')
    full, tail = divmod(len(payload), alignment)
    if 0 < tail < 4:
        raise ValueError('Truncated IMA block header')
    available = full * block_frames + (1 + (tail - 4) * 2 if tail else 0)
    last_block = 1 + (tail - 4) * 2 if tail else block_frames
    if not available - last_block < frame_count <= available:
        raise ValueError('Invalid IMA frame count')

    pcm = bytearray()
    for start in range(0, len(payload), alignment):
        predictor, index, reserved = struct.unpack_from('<hBB', payload, start)
        if index >= len(IMA_STEPS) or reserved:
            raise ValueError('Invalid IMA block state')
        pcm.extend(struct.pack('<h', predictor))
        for value in payload[start + 4:start + alignment]:
            for nibble in (value & 15, value >> 4):
                step = IMA_STEPS[index]
                magnitude = nibble & 7
                delta = step >> 3
                if magnitude & 4:
                    delta += step
                if magnitude & 2:
                    delta += step >> 1
                if magnitude & 1:
                    delta += step >> 2
                predictor = max(-32768, min(32767, predictor - delta if nibble & 8 else predictor + delta))
                index = max(0, min(88, index + IMA_INDEX[magnitude]))
                pcm.extend(struct.pack('<h', predictor))

    output = io.BytesIO()
    with wave.open(output, 'wb') as writer:
        writer.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
        writer.writeframes(pcm[:frame_count * 2])
    return output.getvalue()


def playable_button_wave(sound):
    chunks = riff_chunks(sound)
    codec, = struct.unpack_from('<H', chunks.get(b'fmt ', b''))
    if codec == 17:
        return ima_button_wave(chunks)
    with wave.open(io.BytesIO(sound), 'rb') as pcm:
        if not 0 < pcm.getnframes() <= pcm.getframerate():
            raise ValueError('Menu effect duration out of bounds')
    return sound


def local_effect(data, event='joined'):
    """Read the short effect for this event from the local game archive."""
    cue = SOUND_EFFECTS.get(event)
    if data is None or cue is None:
        return None
    try:
        with (data/'Data'/'Heroes3.snd').open('rb') as stream:
            count, = struct.unpack('<I', stream.read(4))
            if count > 20_000:
                return None
            for _ in range(count):
                key, offset, size = struct.unpack('<40sII', stream.read(48))
                if key.split(b'\0')[0].upper() not in (cue, cue + b'.WAV'):
                    continue
                if offset < 4 + 48 * count or not 44 <= size <= 192_044:
                    return None
                stream.seek(offset)
                sound = stream.read(size)
                if len(sound) != size:
                    return None
                return playable_button_wave(sound)
    except (OSError, EOFError, ValueError, struct.error, wave.Error):
        pass
    return None


def play_windows_sound(data, cancelled, event='joined'):
    import winsound

    sound = local_effect(data, event)
    if cancelled.is_set():
        return
    if sound is not None:
        try:
            winsound.PlaySound(sound, winsound.SND_MEMORY | winsound.SND_NODEFAULT)
            return
        except (OSError, RuntimeError):
            pass
    if not cancelled.is_set():
        try:
            winsound.PlaySound('SystemNotification', winsound.SND_ALIAS | winsound.SND_NODEFAULT)
        except (OSError, RuntimeError):
            pass


def display_title(game):
    """Return only a bounded player-facing title. Internal IDs are never a fallback."""
    name = game.get('gameName')
    if not isinstance(name, str):
        return ''
    title = ' '.join(name.split())
    key = game['game']
    if title.casefold() in (key.casefold(), key[:8].casefold()):
        return ''
    return title if len(title) <= 36 else title[:35].rstrip() + '…'


class Alerts:
    def __init__(self, root, data=None):
        self.root = root
        self.data = data
        self.sound_busy = threading.Lock()
        self.sound_cancelled = threading.Event()
        self.path = self.popup = None
        self.previous = {}
        self.titles = {}
        self.settings = {}

    def close(self):
        self.sound_cancelled.set()
        self.sound_cancelled = threading.Event()
        if self.popup and self.popup.winfo_exists():
            self.popup.destroy()
        self.path = self.popup = None
        self.previous.clear()
        self.titles.clear()
        self.settings.clear()

    def observe(self, client, games, problems):
        if not getattr(client,'folder',None):
            return
        path = client.folder/'notifications.json'
        if self.path != path:
            self.close()
            self.path = path
            self.settings = {k:[True, True] for k in EVENTS}
            self.settings['mute'] = []
            try:
                saved = json.loads(path.read_text())
                if isinstance(saved, dict):
                    self.settings.update({k:v for k,v in saved.items() if k not in EVENTS and k != 'mute'})
                    muted = saved.get('mute')
                    if isinstance(muted,list):
                        self.settings['mute'] = [v for v in muted if isinstance(v,str)]
                    for key in EVENTS:
                        pair = saved.get(key)
                        if isinstance(pair,list) and len(pair)==2 and all(type(b) is bool for b in pair):
                            self.settings[key] = pair
            except (OSError, ValueError):
                pass
        self.titles = {g['game']: display_title(g) for g in games}
        for g in games:
            key = g['game']
            # A refresh can skip this room while muted. Start a new baseline on unmute.
            if key in self.settings['mute'] or g.get('alerts', True) is False:
                self.previous.pop(key, None)
                continue
            if key in problems or g.get('workerPending'):
                continue
            before = self.previous.get(key)
            room = g.get('room') or {}
            choices = room.get('choices')
            humans = room.get('humans') or []
            vacant = None
            if isinstance(choices, list) and len(choices) == len(humans):
                vacant = sum(choice is None for seat, choice in zip(humans, choices)
                             if seat != g['seat'])
            unread = before[2] if before else None
            if getattr(client, 'chat_fresh', False):
                unread = key in client.unread
            rev = g['rev']
            events = []
            if before:
                old_rev, seats, was_unread = before
                if rev < old_rev:
                    continue
                # Rooms fill even at revision zero. A stale poll cannot reopen a seat.
                if seats is not None:
                    if vacant is None or vacant > seats:
                        vacant = seats
                    elif vacant < seats:
                        events.append('joined')
                if unread and was_unread is False:
                    events.append('chat')
            self.previous[key] = rev, vacant, unread
            title = self.titles[key]
            for event in events:
                label = EVENTS[event]
                if title:
                    label += ' - ' + title
                self.show(label, *self.settings[event], event=event)

    def play_sound(self, event='joined'):
        if sys.platform != 'win32':
            self.root.bell()
            return
        if not self.sound_busy.acquire(blocking=False):
            return
        cancelled = self.sound_cancelled

        def play():
            try:
                play_windows_sound(self.data, cancelled, event)
            except ImportError:
                pass
            finally:
                self.sound_busy.release()

        try:
            threading.Thread(target=play, daemon=True).start()
        except RuntimeError:
            self.sound_busy.release()

    def show(self, label, audio, popup, *, event='joined'):
        if audio:
            try:
                self.play_sound(event)
            except (RuntimeError, OSError, tk.TclError):
                pass
        if popup:
            try:
                self.notify(label)
            except tk.TclError:
                pass

    def notify(self, label):
        if not self.popup or not self.popup.winfo_exists():
            popup = self.popup = tk.Toplevel(self.root)
            popup.title('Heroes Async')
            popup.configure(bg=theme.DARK, highlightbackground=theme.BRASS, highlightthickness=1)
            popup.attributes('-topmost', True)
            popup.geometry('-24-80')
            theme._style(popup)
        popup = self.popup
        toast = ttk.Button(popup, text=label, style='Gold.TButton', takefocus=True)
        toast.pack(fill='x', padx=4, pady=4)

        def dismiss():
            if not toast.winfo_exists():
                return
            toast.destroy()
            if not popup.winfo_children():
                popup.destroy()

        toast.configure(command=dismiss)
        self.root.after(8000,dismiss)

    def options(self, parent, game):
        if not self.path:
            return
        previous = parent.grab_current()
        box = tk.Toplevel(parent)
        box.title('Notifications')
        box.configure(bg=theme.DARK)
        theme._style(box)
        box.transient(parent)
        box.bind('<Escape>', lambda event: box.destroy())
        box.grab_set()
        panel = ttk.Frame(box, padding=12)
        panel.pack(fill='both', expand=True, padx=1, pady=1)
        panel.columnconfigure(0, weight=1)
        ttk.Label(panel, text='Notifications', style='Heading.TLabel').grid(
            row=0, column=0, columnspan=3, sticky='w', padx=10)
        def label(text,row,col=0,span=1):
            ttk.Label(panel,text=text).grid(row=row,column=col,columnspan=span,padx=10,pady=6,sticky='w')
        label('Keep the lobby open or minimized and syncing.\nOne chat alert until the lobby sees it as read.',1,span=3)
        label('Sound',2,1)
        label('Pop-up',2,2)
        values = {}
        for row,(key,title) in enumerate(EVENTS.items(),3):
            label(title,row)
            values[key] = [tk.BooleanVar(box,value=v) for v in self.settings[key]]
            for i,var in enumerate(values[key],1):
                button = ttk.Checkbutton(panel,variable=var)
                button.grid(row=row,column=i)
        muted = set(self.settings['mute'])
        mute = tk.BooleanVar(box,value=game in muted)
        if game:
            choice = ttk.Frame(panel)
            choice.grid(row=7,column=0,columnspan=3,sticky='w',padx=10)
            ttk.Checkbutton(choice,text='Mute this game',variable=mute).pack(anchor='w')
            title = self.titles.get(game)
            if title:
                ttk.Label(choice,text=title,wraplength=300).pack(anchor='w')
        else:
            label('Select a game in the lobby to mute it.',7,span=3)
        status = ttk.Label(panel, wraplength=300)
        status.grid(row=6, column=0, columnspan=3, sticky='w', padx=10)

        def save():
            if game:
                (muted.add if mute.get() else muted.discard)(game)
            updated = {**self.settings, **{k:[b.get() for b in pair] for k,pair in values.items()}}
            updated['mute'] = sorted(muted)
            try:
                tmp = self.path.with_suffix('.tmp')
                tmp.write_text(json.dumps(updated))
                os.replace(tmp,self.path)
            except OSError:
                status.configure(text='Could not save. Please try again.')
                return
            if game and (game in self.settings['mute']) != (game in muted):
                self.previous.pop(game, None)
            self.settings = updated
            box.destroy()
        ttk.Button(panel,text='Test chat alert',command=lambda:self.show('New chat (test)',
            *[v.get() for v in values['chat']], event='chat')).grid(row=8,column=0,pady=10)
        ttk.Button(panel, text='Save on this PC', command=save, style='Gold.TButton').grid(
            row=8, column=1, columnspan=2, padx=8)
        box.wait_window()
        if previous and previous.winfo_exists():
            previous.grab_set()
