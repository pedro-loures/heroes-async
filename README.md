# Heroes Async

*One map. Different schedules.*

**Heroes Async** is a platform for playing **Heroes of Might and Magic III** with friends on your own schedule. Finish your turn tonight and a friend can pick it up tomorrow, even when your PC is off. Heroes Async sends the save automatically.

**Alphamigos** is our Windows alpha release for friends. If you're joining a game, use the build with per-game chat linked below.

**[Download Alphamigos for Windows x64](https://github.com/pedro-loures/heroes-async/releases/download/alphamigos-chat/Heroes-Async-Online-Setup.exe)**  ·  **[Open the Cloudflare lobby](https://heroes-async-stage-a.ploures2.workers.dev/)**  ·  [Alphamigos release notes](https://github.com/pedro-loures/heroes-async/releases/tag/alphamigos-chat)

## Start your first game

You’ll each need a Windows x64 PC, an internet connection and your own compatible Heroes III game files. Everyone in the game should install the same build.

1. **Install the app.** Save `Heroes-Async-Online-Setup.exe` in **Downloads** and run it. Stay online while setup downloads support files from Python.org. Follow the prompts to select your Heroes III files.
2. **Sign in.** Create an account with your email and password, or use the same account you use in the [web lobby](https://heroes-async-stage-a.ploures2.workers.dev/).
3. **Invite a friend.** Choose **New game** and start with two human players. Select **Copy code** and send it privately. Your friend chooses **Join game**, enters the code and picks a seat.
4. **Take your turn.** When you see **Your turn**, choose **Play turn** in the Windows app. Click **End Turn** when you’re done. Wait for the lobby to show it’s the next player’s turn before shutting down.

**Windows warning** · The Alphamigos installer is unsigned. If Windows blocks it, stop and share the warning with the person who invited you.

## Between turns

| Task | What to do |
| --- | --- |
| Check whose turn it is | Open [My games](https://heroes-async-stage-a.ploures2.workers.dev/) from a browser. Play your turn in the Windows app. |
| Send a message | Choose **Chat** beside a game, or press <kbd>Tab</kbd> on the adventure map, type and press <kbd>Enter</kbd>. |
| Retry an interrupted upload | Reconnect on the same PC, reopen the app with the same account and choose **Sync now**. Wait for the turn to pass. |

**Who can see chat?** Everyone in the game, including people who join later, can read saved messages. Your display name is the part of your email address before `@`.

## Source and licenses

[Engine source ZIP](https://github.com/pedro-loures/heroes-async/releases/download/alphamigos-chat/Heroes-Async-Engine-Source.zip) · [SHA-256 checksums](release/sha256.json) · [Engine versions](release/engine.json)

The Heroes Async engine changes are licensed under GPLv2 or later. The combined modified Windows clients and launchers are distributed under GPLv3. Upstream licenses and exceptions still apply.

<details>
<summary>Build notes and third-party dependencies</summary>

The engine ZIP contains the modified sources, build instructions and notices. Inside the archive, see `third-party/sources.txt` for dependency downloads, `third-party/qt/README.txt` for static Qt and `third-party/README.txt` for FFmpeg.

The Windows hero picker and multiplayer turn client use an in-process server with LAN discovery and TCP hosting disabled. Follow the archive instructions to apply [the picker patch](tools/no-lan-picker.patch) and [the roster patch](tools/no-lan-roster.patch) to their respective builds.

This repository contains the Cloudflare Worker, the Python and JSON files embedded in the installer, and engine build tools. The configuration example omits the live database ID. Setup downloads two runtime files from the official Python.org 3.12.10 x64 package (11 MB).

The original game, deployment credentials, player data, signing material and complete installer build environment are excluded. A clean installer rebuild remains unverified.

</details>
