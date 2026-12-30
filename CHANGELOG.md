# Heroes Async · Alpha changelog

[Back to Heroes Async](README.md) · [All releases](https://github.com/pedro-loures/heroes-async/releases)

`+` Added · `*` Changed or fixed · `-` Removed

[Alphamigos 2.0.2](#alphamigos-202) · [Alphamigos 2.0.1](#alphamigos-201) · [Alphamigos Alpha 2](#alphamigos-alpha-2) · [Archive maintenance](#archive-maintenance) · [Save archive](#save-archive) · [Alphamigos with chat](#alphamigos-with-chat) · [Alphamigos](#alphamigos) · [Windows pilot](#windows-pilot)

## Alphamigos 2.0.2

[Release notes](https://github.com/pedro-loures/heroes-async/releases/tag/alphamigos-2.0.2) · [Full diff](https://github.com/pedro-loures/heroes-async/compare/alphamigos-2.0.1...alphamigos-2.0.2)

- `+` Sign in and My games now show the browser version and open GitHub or the changelog in a new tab.
- Windows and Ubuntu downloads are unchanged from 2.0.1.

## Alphamigos 2.0.1

[Release notes](https://github.com/pedro-loures/heroes-async/releases/tag/alphamigos-2.0.1) · [Full diff](https://github.com/pedro-loures/heroes-async/compare/alphamigos-alpha-2...alphamigos-2.0.1)

### Lobby and alerts

- `*` The Windows lobby shows each game's name, day, your colour and status in a table.
- `*` If a game link is out of date, the Windows lobby keeps the selection empty until you choose a game.
- `+` Mute alerts for individual games in the Windows or browser lobby.
- `+` Windows and browser players can get alerts when a player joins or a new chat message arrives.
- `+` The Windows app uses separate sounds for player joins and new chat messages.

### Installation and updates

- `*` Windows Setup now handles OneDrive ZIP links that redirect before the download starts.
- `*` Windows players on Alphamigos Alpha 2 can install 2.0.1 from **Options → Check for updates**. Finish your turn and let it sync before updating.
- `*` The Windows x64 installer and matching source are included. The experimental Ubuntu package and its matching source are unchanged from Alpha 2.

## Alphamigos Alpha 2

29 December 2026 · [Release notes](https://github.com/pedro-loures/heroes-async/releases/tag/alphamigos-alpha-2) · [Full diff](https://github.com/pedro-loures/heroes-async/compare/alphamigos-archive-bridge...alphamigos-alpha-2)

### Windows and Ubuntu

- `+` Added an experimental Ubuntu 26.04 package for 64-bit Intel and AMD PCs.
- `+` Added a matching Ubuntu source download.
- `*` The web lobby suggests a download for your device. Other downloads stay available.
- `+` Added an illustrated [OneDrive installation guide](docs/onedrive/README.md).
- `+` Added Windows setup source, rebuild instructions and third-party notices.
- `+` Included offline credits for the VCMI Team and Clint Bellanger in Windows setup.

### Windows updates

- `+` The lobby checks for updates. You can also use **Options → Check for updates**.
- `+` Choose **Update and restart** or **Later** after your turn has synced.
- `+` The app checks the signed update list and verifies the package before installing.
- `+` Added game version checks when joining or resuming a match.
- `*` Install Alpha 2 once to get app updates. Engine or runtime changes may still need a new installer.

**Older games** — Keep your previous installation. If a game won’t open, leave its saves in place and contact the person who invited you.

### Invitations and starting choices

- `+` Choose your colour, faction, hero and bonus in the browser for supported classic and Horn of the Abyss maps.
- `*` The Horn of the Abyss hero list respects map restrictions and heroes already taken.
- `+` For other modded maps, reserve a colour in the browser and choose **Finish setup** on Windows with the same account.
- `+` The lobby shows which colours are open, taken or still setting up.
- `*` Play waits until everyone has finished choosing.

### Maps and mods on Windows

- `+` The map picker now finds supported .h3m and .vmap maps inside installed mods, including packaged maps.
- `+` Added checks for missing mods, map mismatches and unavailable starting choices.
- `+` Added checks for map difficulty, recruitment, artifact combinations and town events.
- `*` Modded games use their own map and mod versions. Keep the matching content installed.
- `*` For Horn of the Abyss, everyone needs the same map and VCMI HotA 1.8.005.

### Lobby and settings

- `*` Moved Maps and Sync now into **Options**. Windows players will also find Mods and Logs there.
- `+` Added account settings for music, sound effects, hero movement, battle speed and map scrolling.
- `+` Toggle edge scrolling, movement paths and battle turn order.
- `+` Hosts can set the difficulty for everyone and reuse compatible starting choices.
- `*` End Turn saves changes to your account. Resolution and window mode stay on each computer.
- `*` Turn uploads take priority. Settings can sync later if the connection drops.

### Chat fixes

- `*` Fixed the turn indicator getting stuck while Chat was open. You can keep typing a draft while the lobby refreshes.
- `*` Fixed chat input and incoming messages following the wrong player when a saved adventure map reopened.

### Feedback and diagnostics

- `+` Send a private bug report or suggestion from **Options**. Include up to 2,000 characters.
- `+` Reports include the app version and operating system. You can retry a failed submission.
- `+` Added a separate log sharing switch under **Options → Logs** on Windows.
- `*` Automatic diagnostics stayed off for this release. The server discarded opt-in events. Manual reports still worked.

## Archive maintenance

29 December 2026 · [Release notes](https://github.com/pedro-loures/heroes-async/releases/tag/alphamigos-archive-bridge) · [Full diff](https://github.com/pedro-loures/heroes-async/compare/alphamigos-archive-only...alphamigos-archive-bridge)

- `*` Prepared the server for optional diagnostics. Collection stayed off.
- `*` Kept save archiving active and left the Windows downloads unchanged. No reinstall needed.

## Save archive

28 December 2026 · [Release notes](https://github.com/pedro-loures/heroes-async/releases/tag/alphamigos-archive-only) · [Full diff](https://github.com/pedro-loures/heroes-async/compare/alphamigos-chat...alphamigos-archive-only)

- `+` Added a private archive for saved turns and a check that each copy matches the original.
- `+` Added account storage for gameplay settings and new-game choices ahead of the Alpha 2 controls.
- `*` Archive work runs in the background after a turn and on a schedule.
- `*` All uploaded saves stayed on Cloudflare. This update did not delete older turns or change the installer.
- `*` Updated the repository front page with a Windows quick start, lobby links and the Alphamigos name for the friends alpha.

## Alphamigos with chat

28 December 2026 · [Release notes](https://github.com/pedro-loures/heroes-async/releases/tag/alphamigos-chat) · [Full diff](https://github.com/pedro-loures/heroes-async/compare/alphamigos...alphamigos-chat)

- `+` Added a separate chat for each game in the web and Windows lobbies.
- `+` On the adventure map, press **Tab** to type and **Enter** to send.
- `+` Added earlier messages. Friends who join later can catch up.
- `+` Added delivery retries and checks to keep a retried message from appearing twice.
- `*` Messages are limited to 1,000 characters. Players see the part of your email address before @.
- `*` Both players need a chat-enabled build to talk from the map.

## Alphamigos

28 December 2026 · [Release notes](https://github.com/pedro-loures/heroes-async/releases/tag/alphamigos) · [Full diff](https://github.com/pedro-loures/heroes-async/compare/windows-pilot-2026-12-28...alphamigos)

- `-` Turned off local network discovery during hero selection and multiplayer turns.
- `-` Stopped accepting incoming game connections during those steps.
- `*` The game server runs inside the Windows app. Online turn handoffs still use the lobby.
- `*` Windows setup downloads two runtime files from Python.org. Stay online for the 11 MB download.
- `+` Added Windows component terms, engine build instructions and links to dependency sources.

## Windows pilot

28 December 2026 · [Release notes](https://github.com/pedro-loures/heroes-async/releases/tag/windows-pilot-2026-12-28) · [First snapshot](https://github.com/pedro-loures/heroes-async/tree/windows-pilot-2026-12-28)

### First playable release

- `+` Added a Windows x64 installer. Bring your own compatible Heroes III files.
- `+` Create an account, sign in and see your games in the web or Windows lobby.
- `+` Start a game, copy its invitation code and share it privately with friends.
- `+` Choose a map, take a seat and pick your starting hero.
- `+` Play classic maps or set up Horn of the Abyss with matching content.
- `+` Added solo play. End Turn lets the computer play and saves your next day.

### Taking turns

- `+` End Turn uploads the save automatically. Once it syncs, your friend can play with your PC off.
- `+` The lobby checks for turns every 30 seconds. Use **Sync now** for an immediate check.
- `+` Interrupted uploads stay on your computer. Reopen the lobby on that PC to retry.
- `+` Check whose turn it is in the browser and open the Windows app to play.
- `+` Use your own Heroes III menu artwork in the browser. The files stay on your device.
- `+` Published matching engine source, version information and file checksums.
