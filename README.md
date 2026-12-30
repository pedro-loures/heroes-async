# Heroes Async

*One map. Different schedules.*

**Heroes Async** is a platform for playing **Heroes of Might and Magic III** with friends on your own schedule. Finish your turn tonight and a friend can pick it up tomorrow, even when your PC is off. Heroes Async sends the save automatically.

**Alphamigos Alpha 2** supports Windows x64 and experimental Ubuntu. Everyone in a game should use the same release.

[Experimental Ubuntu package](https://github.com/pedro-loures/heroes-async/releases/download/alphamigos-alpha-2/heroes-async-linux.deb) and [Ubuntu source](https://github.com/pedro-loures/heroes-async/releases/download/alphamigos-alpha-2/Heroes-Async-Linux-Source.zip). The instructions below cover Windows.

Optional diagnostic sharing starts off. Change it under Options > Logs. Choose **Options → Send a bug report or suggestion** even if log sharing is off. Avoid including passwords or personal details.

**[Download Alphamigos for Windows x64](https://github.com/pedro-loures/heroes-async/releases/download/alphamigos-alpha-2/Heroes-Async-Online-Setup.exe)**  ·  **[Open the Cloudflare lobby](https://heroes-async-stage-a.ploures2.workers.dev/)**  ·  [Full Alpha changelog](CHANGELOG.md)  ·  [Alphamigos release notes](https://github.com/pedro-loures/heroes-async/releases/tag/alphamigos-alpha-2)

## Start your first game

Youâ€™ll each need a Windows x64 PC, an internet connection and your own compatible Heroes III game files. Everyone in the game should install the same build.

1. **Install the app.** Save `Heroes-Async-Online-Setup.exe` in **Downloads** and run it. Stay online while setup downloads support files from Python.org. Follow the prompts to select your Heroes III files. [How to install with a OneDrive link](docs/onedrive/README.md)
2. **Sign in.** Create an account with your email and password, or use the same account you use in the [web lobby](https://heroes-async-stage-a.ploures2.workers.dev/).
3. **Invite a friend.** Choose **New game** and start with two human players. Select **Copy code** and send it privately. Your friend chooses **Join game**, enters the code and picks a seat.
4. **Take your turn.** When you see **Your turn**, choose **Play turn** in the Windows app. Click **End Turn** when youâ€™re done. Wait for the lobby to show itâ€™s the next playerâ€™s turn before shutting down.

**Windows warning** · The Alphamigos installer is unsigned. If Windows blocks it, stop and share the warning with the person who invited you.

## Windows updates

If you already play an older release, install Alpha 2 once. Future engine, launcher or Python runtime changes may still require another installer.

The Windows lobby checks GitHub for updates. To check again, choose **Options → Check for updates**. Finish your turn and wait for it to sync before choosing **Update and restart**. Choose **Later** to keep playing. The app verifies the signed update catalog and checks the download before installing it.

If an update fails, reopen Heroes Async and check again when you’re online. Keep your current installation and any unsent turn on the same PC. If the app cannot identify the version for a game, stop and contact the person who invited you. Don’t start a replacement game or move your saves.

## Between turns

| Task | What to do |
| --- | --- |
| Check whose turn it is | Open [My games](https://heroes-async-stage-a.ploures2.workers.dev/) from a browser. Play your turn in the Windows app. |
| Send a message | Choose **Chat** beside a game, or press <kbd>Tab</kbd> on the adventure map, type and press <kbd>Enter</kbd>. |
| Retry an interrupted upload | Reconnect on the same PC, reopen the app with the same account and choose **Options → Sync now**. Wait for the turn to pass. |

**Who can see chat?** Everyone in the game, including people who join later, can read saved messages. Your display name is the part of your email address before `@`.

## Source and licenses

- [Windows engine source](https://github.com/pedro-loures/heroes-async/releases/download/alphamigos-alpha-2/Heroes-Async-Engine-Source.zip) includes `ENGINE-LICENSE.txt`, `COPYING.GPLv3`, `R006-BUILD-NOTES.md`, `third-party/qt/README.txt` and `third-party/README.txt`.
- [Ubuntu source](https://github.com/pedro-loures/heroes-async/releases/download/alphamigos-alpha-2/Heroes-Async-Linux-Source.zip) includes `BUILD.md` and `notices/README.txt`.
- [Desktop app](platform_app/) · [Windows setup](tools/WindowsSetup.cs) · [Build constants](build/Build.cs) · [Rebuild Windows Setup](tools/WINDOWS-SETUP.md) · [Build tools](tools/) · [Windows runtime terms](tools/windows-terms.txt)
- [Release checksums](release/sha256.json) · [Windows engine versions](release/engine.json) · [Ubuntu engine version](release/linux-engine.json)

The Windows engine notice licenses the Heroes Async engine changes under GPL version 2 or later. The combined modified VCMI clients and launchers are distributed under GPL version 3. See the source archives for individual upstream terms and exceptions. You must supply your own Heroes III game files.

### Qt checksum clarification

The Windows player’s Qt notice labels `173c2326dae138bbb0d98921e9d911e55c00163d93a6db29f294b5e19ff306ae` as the recipe checksum. That SHA-256 identifies the upstream Qt 5.15.19 single-source archive. The SHA-256 of the packaged `third-party/qt/msys2/PKGBUILD` is `ee99372a5e8ab7d89658efd1089a62283bd4c394a270fc46681404f76b2fc905`.

VCMI Team — [VCMI Project asset sources and contributors](https://github.com/vcmi/vcmi-assets) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Ubuntu replaces the timer warning sound, omits seven tutorial videos, and normalizes text line endings. This credit covers VCMI Project assets only. See the individual notices for third-party files.

The hero window commander icon uses [Fantasy Class Icons](https://opengameart.org/content/fantasy-class-icons) by Clint Bellanger, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/). Heroes Async ships the icon unchanged from [VCMI](https://github.com/vcmi/vcmi-assets/blob/develop/AUTHORS).

## Hosting

The [Worker configuration example](cloud/wrangler.accounts.example.jsonc) uses an example service name and database placeholder. The example keeps registration, scheduled indexing and the public workers.dev address off. It shows the LiveReports class and authenticated download bindings. The hosted service uses separate settings for open registration and five-minute archive indexing. It contains no operator credentials. The archive index does not delete saves. Feedback cleanup is disabled by default.

The example requires a separate database, schema preparation, private credentials and the exact release assets. Review migrations before deploying. The Windows app uses the public GitHub release for updates. The hosted update endpoints require a signed-in session.
