# PROJECT BURST - launcher

Play your own copy of the DMM version of the game again, offline, as the game's offline version 9.0: your story,
gallery, music and characters on the DMM client (version 8.4.0) with a small plugin.

**No game files here.** You bring the client, the game's asset files and your own data folder; the launcher only reads
them. The one file added to your client folder is the plugin loader (`winhttp.dll`), and Uninstall removes it again.

This is a fan project. It is not connected to the makers or publishers of the game.

## What this repository holds

The launcher as it is shipped in the player kit, one commit for each released version:

| Folder or file | What it is |
| --- | --- |
| `launcher/` | the launcher (Python with a Tk window, started by a small PowerShell script) |
| `Start Launcher.cmd`, `Quick Start.bat` | how a player starts it |
| `game/` | empty folders for the player's own files, with a note in each |
| `PLAYER_GUIDE.txt` | the full guide: what you need, install, every page, uninstall |
| `NOTICES.txt`, `LICENSE.txt` | credits and licences |
| `kit.json` | which parts belong to the kit; the launcher fills it in |
| `updates/burst.json` | the list of the newest versions that the Update button reads |

## Getting it

Download `launcher-<version>.zip` from the newest release, unpack it into a folder of its own and open
`Start Launcher.cmd`. Its other parts (saves, plugin, language pack; about 40 MB) are downloaded from their own release
pages when you press the button for it at the first setup. Later the Update button gets what is new: nothing is
looked up or downloaded before you press it.

Without internet on that computer: put the zips from the release pages, unchanged, into a folder `updates` beside
`launcher`, together with `updates/burst.json` from this repository.

## Requirements

Windows 10 or 11 (64-bit), Python 3.12 or later from python.org, and your own client, asset and data folders.
`PLAYER_GUIDE.txt` lists them exactly.

## Licence

Our own code is under the MIT licence (`LICENSE.txt`).
