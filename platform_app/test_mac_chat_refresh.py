"""The account lobby must receive a turn while the chat dialog stays open."""
import tkinter as tk
import unittest
from tkinter import ttk
from unittest.mock import patch

import windows_sync as sync


def widgets(parent):
    for child in parent.winfo_children():
        yield child
        yield from widgets(child)


class LobbyClient:
    def fetch(self, path, body=None):
        if path == '/chat':
            return b'[]', {}
        if path == '/account/preferences':
            return b'{}', {}
        assert path == '/matches/demo/chat'
        return b'{"messages":[],"older":false}', {}


class ChatRefreshTest(unittest.TestCase):
    def test_badges_are_optional_and_mac_only(self):
        client=sync.Client('a'*64)
        client.games=lambda:dict(games=[],player='simulated')
        with patch.object(client,'fetch',return_value=(b'["demo"]',{})) as fetch:
            with patch.object(sync.engine,'MAC',False):
                client.refresh()
                fetch.assert_not_called()
            with patch.object(sync.engine,'MAC',True):
                client.refresh()
                fetch.assert_called_once_with('/chat')
                self.assertEqual(client.unread,{'demo'})
                fetch.side_effect=sync.Offline('fixture')
                self.assertEqual(client.refresh()['games'],[])
                self.assertFalse(client.unread)

    def test_turn_arrives_during_chat(self):
        mac=patch.object(sync.engine,'MAC',True)
        mac.start()
        self.addCleanup(mac.stop)
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        client = LobbyClient()
        client.preferences = {}
        client.unread={'demo'}
        game = dict(game='demo', day=1, rev=0, seat=0, active=1)
        refreshed = dict(game, rev=1, active=0)
        client.refresh = lambda: dict(games=[refreshed])
        result = []
        with patch('map_inventory.report', return_value={'titles': {}}), \
             patch('lobby_art.desktop_bitmaps', return_value={}):
            sync.lobby(root, None, None, ['Red', 'Blue'], standalone=True,
                       account=(client, dict(games=[game])))
            games = next(w for w in widgets(root) if isinstance(w, tk.Listbox))
            buttons = {w['text']: w for w in widgets(root) if isinstance(w, ttk.Button)}
            self.assertIn('New chat', games.get(0))
            self.assertIn('Waiting for Blue', games.get(0))
            timers = set(root.tk.call('after', 'info'))

            def observe():
                box = next(w for w in root.winfo_children() if isinstance(w, tk.Toplevel))
                draft = next(w for w in widgets(box) if isinstance(w, ttk.Entry))
                draft.insert(0, 'Still typing')
                if not timers.intersection(root.tk.call('after', 'info')):
                    box.destroy()
                    return

                def check():
                    if 'Your turn' in games.get(0):
                        result.append((draft.get(), games.curselection(),
                                       buttons['Play turn'].instate(['!disabled'])))
                        box.destroy()
                    else:
                        box.after(100, check)
                box.after(35000, box.destroy)
                check()

            root.after(50, observe)
            buttons['Chat'].invoke()
            self.assertEqual(result, [('Still typing', (0,), True)],
                             'Lobby did not refresh in the open chat')
            # Closing chat triggers a final refresh. Drain its UI callback.
            root.after(500, root.quit)
            root.mainloop()


if __name__ == '__main__':
    unittest.main()
