# Rebuild Windows Setup

Run these commands in PowerShell from the matching source checkout on 64-bit Windows. Use Python 3.11 or newer and the 64-bit .NET Framework 4.x C# compiler. The build runs offline. You do not need Heroes III game files to compile Setup.

Download the matching Heroes-Async-Online-Setup.exe from the release to your Downloads folder. The command below checks it against [the release hashes](../release/sha256.json) and reads its embedded player ZIP without executing the installer. Choose a new output directory for each build.

~~~powershell
python -I -B tools/rebuild_windows_setup.py --setup "$HOME/Downloads/Heroes-Async-Online-Setup.exe" --output build/rebuilt --launchers
~~~

If you already have the exact player ZIP for this revision, you can use it directly.

~~~powershell
python -I -B tools/rebuild_windows_setup.py --player "$HOME/Downloads/player.zip" --output build/from-zip
~~~

## Inputs and checks

Keep [Build.cs](../build/Build.cs) in the repository's build directory. Its constant identifies the required player ZIP. Setup checks that same hash at install time. The build tool copies the file to a temporary compilation directory alongside the verified player archive. The remaining inputs are in the tools directory.

- WindowsRuntime.cs, WindowsSetup.cs, LocalLogs.cs and HotASetup.cs
- CloudFolder.cs, CloudZip.cs and GameSource.cs
- windows-terms.txt and cloud_folder.py as embedded resources
- WindowsLauncher.cs for the optional launcher build

The installer output is Heroes-Async-Online-Setup.exe. The tool checks all three embedded resources and prints SHA-256 hashes. It refuses to overwrite an existing output directory. If an input fails verification, use the matching release and source revision.

The optional launchers are Heroes Async.exe and HeroesAsyncMods.exe. These are separate comparison builds. The original launchers stay inside the verified player archive. Compiler metadata can change executable hashes even with unchanged inputs.

This procedure recompiles the Windows installer around a prebuilt player. It does not rebuild the native game engine, Python runtime or dependencies, change the trusted update channel, sign a catalog or publish a release. Consult the engine source archive for the native build instructions.
