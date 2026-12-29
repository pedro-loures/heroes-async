# Mac game chat

Select a multiplayer game in My games and choose Chat. You can read and send messages even when another player has the turn. Only players in that game can read the conversation, including friends who join later.

The Mac lobby keeps checking for turns every 30 seconds while chat is open. A new turn leaves the draft and selected game in place. Pending turn delivery runs before the unread check. A missing send confirmation keeps the draft available for retry with the same message ID.

Names use the shared eight player colors. Message text remains light against the dark background.

## Local checks

Run these from the repository root with Python and Tk.

- `python platform_app/test_mac_chat.py` checks the eight name colors, history, read markers, a failed send and a retry.
- `python platform_app/test_mac_chat_refresh.py` checks unread handling and a turn arriving while a draft is open.

These tests use local fixtures and the Mac code path on Windows. Intel and Apple silicon installation and usability still need device checks. This branch contains source changes only.
