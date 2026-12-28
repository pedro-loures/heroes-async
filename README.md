# Heroes Async

Play asynchronous turns with friends through the [Heroes Async lobby](https://heroes-async-stage-a.ploures2.workers.dev/). Each player needs their own compatible Heroes III files. The Windows x64 installer is unsigned. Sign in to the lobby to download the installer and matching engine source.

## Windows release of 28 December 2026

The Windows hero picker and multiplayer turn client use an in-process game server with LAN discovery and TCP hosting disabled. Apply tools/no-lan-picker.patch and tools/no-lan-roster.patch to their respective variants as described in the engine archive. The [SHA-256 checksums](release/sha256.json) identify the installer, engine source ZIP, Worker bundle, source modules and download parts. [Engine revisions and binaries](release/engine.json) identify the native dependencies.

This archive contains the deployed Worker modules, the Python and JSON application files embedded in the installer, and build tools from the corresponding engine source archive. The configuration example omits the live database ID. The full engine tree, notices, dependencies and license information are in Heroes-Async-Engine-Source.zip. VCMI is distributed under the GNU GPL. See that archive for the applicable terms and the individual dependency licenses.

The installer and engine archive are separate downloads. This repository snapshot does not include the original game, deployment credentials, player data, signing material or a complete installer build environment. The checksums identify the distributed files. A clean installer rebuild has not been verified.
