# Latest Version Software Downloader

**Keep your installers fresh, and ready to use without internet.**

Do you keep a folder of setup files for your favorite programs? They go out of date quickly, and updating them by hand is slow. This app does it for you.

Choose your folder, tick the systems you want, and press **Update**. The app finds the newest versions and downloads them for you. It doesn't install anything on your computer. It only keeps the installer files ready for when you need them.

<img src="docs/main-window.png" alt="The main window, with installers that can be updated and ones that are up to date" width="800">

After each check or update, you get a clear summary:

<img src="docs/results.png" alt="The results window after a check" width="500">

## Features

**Keeps your installers up to date**

- Recognizes the installers already in your folder, and more than 150 programs in total
- Downloads the newest version of about 80 programs, including Firefox, Chrome, LibreOffice, GIMP, VLC, Python, FreeCAD, KiCad, OBS Studio, Signal and VirtualBox
- Gets full offline installers, so you can install without internet
- Prefers the installer for all users of a computer when there's a choice
- Lets you check for updates first, without downloading anything

**Works for every system**

- Runs on Windows, Mac (Apple Silicon) and Linux, on both Intel/AMD and ARM computers
- Downloads for any mix of systems, whichever computer you use it on
- Can keep Ubuntu, Linux Mint, Debian, Fedora, CachyOS and Raspberry Pi OS images up to date too
- Can use a separate folder for each system, and can update installers on a network drive ([keep the app itself on your computer](#using-a-network-drive))

**Careful with your files**

- Downloads only from a fixed list of official sources, never from a web search
- Checks downloads against the maker's SHA-256 checksum when one is available
- Deletes an old version only after the new one has downloaded completely, or keeps it if you prefer
- Never replaces a file with an older version
- Never downloads, updates or deletes paid software
- Leaves unknown files alone, and subfolders too unless you choose them

**Easy to use**

- Shows progress, speed and time left, with pause, resume and cancel
- Continues an interrupted download where it stopped
- Finds older versions you no longer need and lets you choose which to delete
- Adds the program's name and version to unclear file names
- Makes a readable list of what each program is for, which works offline
- Shows which programs are open source, free or paid
- Tells you when a program only offers a web installer
- Uses stable versions by default, with beta versions available for some programs
- Lets you sort and group the list, and add your own programs
- Comes with a [help guide](HELP.md) that explains every option

**Small and free**

- One small file per system, with nothing to install
- Free and open source under the MIT license

## How it works

When you press **Update**, the app:

1. Scans the folder and recognises the installers in it.
2. Looks up the latest version from the **official source** for each program: the vendor's own "latest" link, or the project's official GitHub releases.
3. Downloads the **full offline package**, for any mix of Windows / macOS / Linux on x64 and ARM64. Where there's a choice it uses the all-users installer (MSI or system installer).
4. Puts the **program's name** in front of file names that don't say what they are: `imager_2.1.0.exe` is saved as `Raspberry Pi Imager - imager_2.1.0.exe`. A missing **version number** is added too: `googlechrome.dmg` becomes `googlechrome-159.0.8154.113.dmg`. Files you already have keep their names.
5. Checks each download's **SHA-256** when the source publishes one the app can use, as most GitHub projects and many vendors do.
6. **Deletes the old version** once the new one has downloaded and verified. Tick **Keep older versions** to keep it instead.
7. Writes **`SOFTWARE_LIST.html`** and **`SOFTWARE_LIST.md`** into the folder. Both list every installer with a plain-English description of what it is, its version, platform, size and silent-install hint, and both work offline.
8. **Warns about web-only installers** (Steam, Spotify, Office, Creative Cloud, Battle.net, EA app...). It skips them and lists them at the end, because a stub like `SteamSetup.exe` won't work without internet.
9. Shows whether each program is **open source** ("Yes", "No (free)" or "No (paid)").
10. **Never touches paid software.** SOLIDWORKS, AutoCAD, MATLAB, Acrobat Pro, Office and Creative Cloud are recognised and listed, but never downloaded, updated or deleted. You can mark any other program as paid in the custom catalog.
11. **Leaves subfolders alone unless you choose them.** Press **More folders...** to say which ones hold installers, and for which systems (for example `Mac Software` or `Linux`). New downloads for that system then go there. All others, such as `LLM Models/` or `SOLIDWORKS 2025/` are never scanned, updated or deleted from. They appear in the software list for reference only, with their size and file count.
12. **Stable by default, beta on request.** Select a program and press **Get beta version** to also keep its beta / experimental build (Firefox Beta, Thunderbird Beta, Chrome Beta, Brave Beta, VS Code Insiders, and the pre-releases of Git, KeePassXC, OBS, Audacity, PowerToys and ShareX). The stable installer always stays, and the beta is saved next to it. When no beta is newer than stable, nothing extra is downloaded and an outdated beta is removed. Press **Stop getting beta** and the beta copy is removed on the next Update.

13. **Operating system images too.** It can keep the newest Ubuntu LTS, Linux Mint, Debian, Fedora, CachyOS and Raspberry Pi OS images, checked against the published SHA-256. Tick **Linux OS images x64** or **Linux OS images ARM64**, and use **More folders...** to keep them in a separate folder. An image is only replaced by a newer one of the same release (26.04 by 26.04.1, not 24.04 by 26.04). Windows images are listed but have to be downloaded by hand, because Microsoft only gives out temporary links.

It shows a progress bar with speed and time left, and has **Pause / Resume** and **Cancel**. Partial downloads are kept, so they resume even after you close the app.

## Download

Get the build for your system from the [Releases](../../releases) page:

| System | File |
| --- | --- |
| Windows, most PCs (Intel / AMD) | `LatestVersionSoftwareDownloader-1.0-windows-x64.exe` |
| Windows on ARM (Snapdragon) | `LatestVersionSoftwareDownloader-1.0-windows-arm64.exe` |
| Mac with Apple Silicon (M1 or newer) | `LatestVersionSoftwareDownloader-1.0-macos-arm64.zip` |
| Linux, most PCs (Intel / AMD) | `LatestVersionSoftwareDownloader-1.0-linux-x64.tar.gz` |
| Linux on ARM (such as a 64-bit Raspberry Pi) | `LatestVersionSoftwareDownloader-1.0-linux-arm64.tar.gz` |

Intel Macs are not supported: the app doesn't run on them or download installers made only for them.

There's nothing to install. The apps aren't code-signed, so your system may warn you the first time:

- **Windows:** if it says "Windows protected your PC", click **More info**, then **Run anyway**.
- **Mac:** unzip it and open the app once. If macOS blocks it, go to **System Settings > Privacy & Security** and click **Open Anyway**.
- **Linux:** extract the file, then double-click the app or run it from a terminal.

**Which Linux?** The same file works on **CachyOS, Debian 12+, Linux Mint 21+, Ubuntu 22.04+ and Fedora**, and on most other distributions from 2022 or later.

**One file for every system:** the Python source *is* that file. Any machine with Python 3.9+ can run it:

```
python run.py
```

(On Linux you may need Tk first: `sudo apt install python3-tk`.) The app uses only the Python standard library, so there's nothing to `pip install`.

## Using a network drive?

The app can update installers stored on a network drive or shared folder. For the best results:

> **Warning:** Keep the app itself on your computer, not on the network drive. Network drives can disconnect for a moment, and the app may then fail to start or stop working. On Windows you may see an error such as "The directory name is invalid".

1. Save the app in a folder on your computer.
2. Open it there, and choose the network folder as your **software folder**.
3. Keep the connection on until the update is finished. If it drops, reconnect and press **Update** again.

## Using it

For an explanation of every box, button and column, see the **[Help guide](HELP.md)**.

1. Choose your **software folder** (it's created if it doesn't exist).
2. Tick the **platforms** you want installers for. You can keep Windows, Mac and Linux installers in the same folder.
3. The table shows what is **in your folder**, including files the app doesn't recognise and subfolders (both are left alone). Switch to **All programs I can add** to tick more. Programs already in the folder are ticked automatically. Only the ticked platforms are checked and downloaded: files for other platforms stay in the folder as they are, shown greyed out as "Skipped (other system)". **Click a column heading** to organise the table by it: Keep, Status, Category, Open source and Beta put the programs in titled groups, Software and File in folder sort A-Z. Click again to reverse, and a third time for the standard order. The choice is remembered.
4. Press **Update**, or **Check only** to see what's new without downloading anything.
5. Press **Open software list** to see the generated list.
6. If you keep older versions, press **Find older versions** to list every file that has a newer version next to it. Tick the ones you don't want and delete them. Nothing is ticked for you, and the app asks before deleting. Turning **Keep older versions** off again means the next **Update** deletes them.

Some programs, such as Chrome, always use the same file name. When you keep older versions, the previous copy is renamed, for example `googlechrome (older 2026-12-26).dmg`.

Clicking a row shows what the program does and which platforms it's available for.

## Adding your own software

Press **Edit custom catalog**. That opens `catalog.custom.json` in your settings folder. Entries there are added to the built-in [`catalog.json`](software_downloader/catalog.json), and an entry with the same `id` replaces the built-in one. Restart the app after editing.

```json
{
  "software": [
    {
      "id": "example", "name": "Example App", "category": "Utilities", "license": "open-source",
      "description": "What it does, in plain words.",
      "homepage": "https://example.org",
      "targets": [
        { "platforms": ["windows-x64"], "type": "github",
          "repo": "owner/project", "asset": "^ExampleSetup-[\\d.]+-x64\\.exe$" },
        { "platforms": ["macos-arm64"], "type": "direct",
          "url": "https://example.org/download/latest/mac", "file": "^Example-[\\d.]+\\.dmg$" },
        { "platforms": ["linux-x64"], "type": "html-index",
          "index": "https://example.org/releases/latest/", "asset": "^example-[\\d.]+-x86_64\\.AppImage$",
          "sha256_suffix": ".sha256" }
      ]
    },
    {
      "id": "mycad", "name": "My CAD Suite", "license": "commercial",
      "description": "Paid CAD program, installer from the vendor portal.",
      "match": ["^MyCAD.*Setup\\.exe$", "^MyCAD \\d{4}"]
    },
    {
      "id": "somestub", "name": "Some Launcher", "offline": false, "license": "freeware",
      "description": "...", "note": "Only a web installer exists.",
      "match": ["^SomeLauncherSetup.*\\.exe$"]
    }
  ]
}
```

| Field | Meaning |
| --- | --- |
| `platforms` | Any of `windows-x64`, `windows-arm64`, `macos-arm64`, `linux-x64`, `linux-arm64`, and for whole operating systems `os-x64`, `os-arm64` |
| `type: github` | Latest non-prerelease release of `repo`; picks the asset matching `asset` and verifies its SHA-256 |
| `type: direct` | A vendor URL that always redirects to the newest file; `file` matches the downloaded file name |
| `type: html-index` | A vendor download directory page; picks the highest version matching `asset` |
| `dir`, `path` | Optional, `html-index` only: when each release has its own folder, a regular expression for those folders, and the path inside |
| `sha256_file` | Optional, `html-index` only: name of the checksum list next to the file, such as `SHA256SUMS` |
| `line` | Optional: regular expression for the release. Old versions are only deleted automatically within the same release |
| `asset` / `file` | Regular expression. Also used to find the **old** copies to delete, so make it specific |
| `older` | Optional: regular expression for names that only older versions had, so that they count as old copies |
| `version` | Optional: regular expression that finds the version in the file name (or URL) |
| `version_url`, `version_find` | Optional, `direct` only: the vendor's page or list with the version, for files whose name has no version number, and a regular expression that finds it there |
| `href`, `base` | Optional, `html-index` only: regular expression that finds the links on the page, and the address the files are under |
| `sha256_url` | Optional, `direct` only: address of the vendor's published SHA-256 for the latest file |
| `rename` | Optional; avoids name clashes, e.g. `"{stem} ARM64{ext}"` |
| `beta` | Optional. Enables the beta button for this target. Its fields override the stable ones, e.g. `{"url": ".../beta"}`, or for GitHub `{"asset": "^App-[\\d.]+-beta\\d+\\.exe$"}`. Use `{}` when pre-releases have the same file names. Beta files must have names that can't be confused with stable ones |
| `offline: false` | Marks a web-installer-only program; `match` lists file names to detect it |
| `license` | `open-source`, `freeware` or `commercial`. **`commercial` is never downloaded, updated or deleted**; `match` also recognises folder names |
| `names` | Optional: short names that already make a file name clear, such as `["Firefox"]` for Mozilla Firefox. Without a match, the program's name is put in front of the file name |
| `license_label` | Optional custom text for the Open source column |

Only add sources you trust: the vendor's own site or the project's official GitHub repository.

## Safety notes

* Sources are fixed in the catalog. The app never searches the web for downloads, which is how people end up with fake "download" sites.
* Downloads must use HTTPS. The one exception is a plain-HTTP mirror when the SHA-256 came from the vendor over HTTPS, and a mismatched file is deleted.
* It never looks inside a subfolder you haven't chosen, and never deletes paid (commercial) software.
* Updating a beta never deletes the stable installer, and updating stable never deletes the beta.
* Old versions are only deleted **after** the new file has fully downloaded and passed verification.
* The GitHub API allows 60 lookups an hour without a login. Its answers are remembered for an hour, so checking first and updating afterwards counts once. If you track a lot of software, add a free GitHub token (no permissions needed) in the app.

## Version history

See the **[archive](archive/README.md)** for copies of earlier versions and what changed in each one.

## Building it yourself

```
pip install pyinstaller
pyinstaller --onefile --windowed --name LatestVersionSoftwareDownloader --add-data "software_downloader/catalog.json;software_downloader" run.py
```

(Use `:` instead of `;` in `--add-data` on macOS and Linux.) PyInstaller can only build for the system it runs on, so the included GitHub Actions workflow builds all five versions. It also runs each one, and tries the Linux app on every distribution listed above. Push a tag like `v1.0` and the files are attached to a Release.

## License

MIT. See [LICENSE](LICENSE).
