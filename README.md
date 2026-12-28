# Heroes Async

Play asynchronous turns with friends through the [Heroes Async lobby](https://heroes-async-stage-a.ploures2.workers.dev/). Each player needs their own compatible Heroes III files. The Windows x64 installer is unsigned. Sign in to the lobby to download the installer and matching engine source.

## alphamigos with game chat for Windows x64

Choose Chat beside a multiplayer game, or press Tab on the adventure map to write a message and Enter to send. Game members, including friends who join later, can read the saved conversation. Names use the part of each account email before @. The in-game overlay shows recent messages. Open Chat in the lobby for earlier history.

Keep your internet connection on during installation. Setup retrieves Windows support files from Python.org. Both players should install the same version. For a first test, use a new private game with two human seats.

The Windows hero picker and multiplayer turn client use an in-process game server with LAN discovery and TCP hosting disabled. Apply tools/no-lan-picker.patch and tools/no-lan-roster.patch to their respective variants as described in the engine archive. The [SHA-256 checksums](release/sha256.json) identify the installer, engine source ZIP, Worker bundle, source modules and download parts. [Engine revisions and binaries](release/engine.json) identify the native dependencies.

This archive contains the release Worker modules, the Python and JSON application files embedded in the installer, and build tools from the corresponding engine source archive. The configuration example omits the live database ID. The Heroes Async engine changes are licensed under GPL version 2 or, at your option, any later version. The combined modified Windows clients and launchers are distributed under GPL version 3. Each upstream license and exception remains in effect.

Heroes-Async-Engine-Source.zip contains the modified engine sources, notices and build instructions. See third-party/sources.txt for the corresponding dependency downloads, third-party/qt/README.txt for static Qt and third-party/README.txt for FFmpeg. Setup retrieves two Windows runtime files directly from the official Python.org 3.12.10 x64 package. Keep your internet connection on for this 11 MB download.

The installer and engine archive are separate downloads. This repository snapshot does not include the original game, deployment credentials, player data, signing material or a complete installer build environment. The checksums identify the distributed files. A clean installer rebuild has not been verified.
