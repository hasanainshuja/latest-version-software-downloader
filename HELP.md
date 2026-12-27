# Help: what every option does

This guide explains every box, button and column in Latest Version Software Downloader, from the top of the window to the bottom. To download the app or see what it can do, go to the [README](README.md).

- [Quick start](#quick-start)
- [Software folder](#software-folder)
- [Download installers for](#download-installers-for)
- [Keep older versions and GitHub token](#keep-older-versions-and-github-token)
- [The software table](#the-software-table)
- [Program details](#program-details)
- [Buttons](#buttons)
- [Progress and log](#progress-and-log)
- [The results window](#the-results-window)
- [The More folders window](#the-more-folders-window)
- [The Older versions window](#the-older-versions-window)
- [Common questions](#common-questions)

![The main window](docs/main-window.png)

## Quick start

1. Press **Browse...** and choose the folder with your installers.
2. Under **Download installers for**, tick the systems you want.
3. Press **Check only** to see what's new. Nothing is downloaded or deleted.
4. Press **Update** to download the new versions.

> **Good to know:** by default, **Update** deletes an old installer once its newer version has downloaded completely. To keep old installers, tick **Keep older versions** first.

## Software folder

| Option | What it does |
| --- | --- |
| Folder box | The folder the app keeps up to date. You can also type a folder here. If it doesn't exist yet, **Update** creates it. |
| **Browse...** | Lets you pick the folder, then scans it. |
| **Open folder** | Opens the folder on your computer. |
| **More folders...** | Lets you include subfolders, and a separate folder for operating system images. See [The More folders window](#the-more-folders-window). |

## Download installers for

Tick every system you want installers for. It doesn't have to be the system you're using now. Each ticked program is downloaded for every ticked system it's available for.

| Box | What it's for |
| --- | --- |
| **Windows x64** | Programs for most Windows PCs (Intel or AMD) |
| **Windows ARM64** | Programs for Windows PCs with an ARM processor, such as Snapdragon |
| **macOS Apple Silicon** | Programs for Macs with an M1 chip or newer |
| **Linux x64** | Programs for Linux on most PCs (Intel or AMD) |
| **Linux ARM64** | Programs for Linux on ARM computers |
| **Linux OS images x64** | Linux itself, for Intel or AMD computers: Ubuntu, Linux Mint, Debian, Fedora and CachyOS |
| **Linux OS images ARM64** | Linux itself, for ARM computers: Ubuntu, Debian and Fedora, plus Raspberry Pi OS, which only works on a Raspberry Pi |

**Programs or operating systems?** The "Linux" boxes are for programs that run on Linux. The "Linux OS images" boxes are for installing Linux itself. These images are large, often several GB each.

Ticking an images box doesn't download all of its systems. Choose the ones you want in the table, under **All programs I can add**.

Files for systems you haven't ticked stay in the folder, unchanged.

## Keep older versions and GitHub token

| Option | What it does |
| --- | --- |
| **Keep older versions** | **Off (standard):** Update deletes an old installer once the newer one is complete. **On:** old installers stay in the folder. If you turn it off again, the next Update deletes them. |
| **GitHub token (optional)** | Most people can leave this empty. GitHub allows 60 lookups an hour without one. If the app says you've reached that limit, wait an hour or paste in a free GitHub token. It needs no permissions. It's saved as plain text in the app's settings on your computer and sent only to GitHub. |

## The software table

### Show

| Option | What it shows |
| --- | --- |
| **In my folder** | What's in your folder now, plus ticked programs that haven't been downloaded yet |
| **All programs I can add** | Every program the app knows for the systems you ticked. Tick one to download it on the next Update. |

### Columns

| Column | What it means |
| --- | --- |
| **Keep** | Ticked programs are kept up to date. Programs already in your folder are ticked for you. Click the box to change it. A dash means the app can't update it. |
| **Software** | The program's name |
| **File in folder** | The installers you have for it |
| **Status** | What the app found. See the list below. |
| **Category** | The kind of program, such as Media or Utilities |
| **Open source** | **Yes**, **Mostly**, **No (free)** or **No (paid)** |
| **Beta** | Whether you also get test versions. A dash means the app has no beta for it. |

**Click a column heading** to sort or group the table by it. Click again to reverse it, and a third time for the standard order. In a narrow window, the last columns are hidden to make room.

### Status messages

| Status | What it means |
| --- | --- |
| **Not checked yet** | You have this program, but the app hasn't looked for a new version since it was opened |
| **Not downloaded yet** | You ticked it, and Update will download it |
| **Update to ...** or **Update available** | A newer version is available |
| **Downloading ...** | It's being downloaded now |
| **Updated to ...** | The new version was just downloaded |
| **Up to date** | You have the newest version |
| **Update by hand** | The app can't download it automatically, so get it from the maker's website |
| **Web installer only** | The maker only offers a small installer that needs internet, so the app skips it |
| **Skipped (other system)** | It's only for systems you haven't ticked |
| **Paid - never updated** | Paid software. The app never downloads, changes or deletes it. |
| **Left alone** | A file the app doesn't recognise, or a subfolder you haven't chosen. It's never changed. |
| **Looked after** | The folder you chose for operating system images |
| **Error** | Something went wrong. The log at the bottom says what. |

## Program details

Click a program to see what it's for, whether it's open source, its status and the systems it's available for. In a small window this becomes a short paragraph, and in a very small one it's hidden to leave room for the table.

## Buttons

| Button | What it does |
| --- | --- |
| **Update** | Downloads new versions of the ticked programs, deletes old ones unless you keep them, and refreshes the software list |
| **Check only** | Looks for new versions without downloading or deleting anything |
| **Pause** / **Resume** | Pauses the download, then continues where it stopped |
| **Cancel** | Stops the run. The part already downloaded is kept, so the next Update continues from there. |
| **Get beta version** | Select a program first. The app then also keeps its newest test version, next to the stable one. Beta versions can be unstable. |
| **Stop getting beta** | Replaces the button above when beta is on. The next Update removes the beta copy, unless **Keep older versions** is on. |
| **No beta available** | Shown when the selected program has no beta the app can get |
| **Rescan** | Looks at the folder again, for example after you've added or removed files yourself |
| **Find older versions** | Lists files that have a newer version next to them, so you can choose which to delete. See [The Older versions window](#the-older-versions-window). |
| **Open software list** | Makes a page that says what each installer is for, and opens it. It's saved in your folder as `SOFTWARE_LIST.html` and works without internet. |
| **Edit custom catalog** | Opens a file where you can add programs yourself. This one is for advanced users: see [Adding your own software](README.md#adding-your-own-software). Restart the app afterwards. |

## Progress and log

- **The upper bar** shows the current download, with its speed and time left.
- **The lower bar (Overall)** shows how many programs are done.
- **The log** lists what the app did, including any errors. It's hidden when the window is short.

## The results window

This opens when a check or an update finishes. Each heading shows a number, with the names below it where they're useful:

- **Updates available** (after Check only) or **Downloaded** (after Update)
- **Failed**, with the reason
- **Already up to date**
- **Old versions deleted** (after Update)
- **Skipped** programs, either for other systems or with only a web installer
- **Paid software left alone**
- **Subfolders left untouched**

![The results window](docs/results.png)

## The More folders window

By default, the app never looks inside subfolders. Use this window to choose the ones it should keep up to date.

| Option | What it does |
| --- | --- |
| **Folder for operating system images** | Optional. Keeps the large Linux images in a folder of their own, which can be anywhere. **Browse...** picks it and **Clear** removes the choice. No files are deleted. |
| Subfolder table | Tick the systems each subfolder holds. New downloads for that system then go there. Subfolders without a tick are left alone. |
| **Save** | Uses your choices, and ticks the matching systems in the main window |
| **Cancel** | Closes the window without changing anything |

The app may suggest ticks based on a folder's name, such as "Mac Software". They only count after you press **Save**. Folders recognised as paid software aren't offered.

## The Older versions window

| Option | What it does |
| --- | --- |
| **Delete** column | Tick the files you want to delete. Nothing is ticked for you. |
| **Select all** / **Select none** | Ticks or unticks every file |
| **Delete ticked files** | Deletes them after asking you to confirm. They don't go to the Recycle Bin or Trash. |
| **Close** | Closes the window |

A star (*) means the file name has no version number, so the app judged its age by the file date.

## Common questions

**Will the app add programs I didn't ask for?**
No. It only updates programs that are ticked. Programs already in your folder are ticked for you, and you can untick them.

**I have Ubuntu for Intel/AMD. Why did I get the ARM64 one too?**
Each ticked program is downloaded for every ticked system. Untick **Linux OS images ARM64** if you don't need it.

**Can I get Windows or macOS itself?**
Not with this app. Microsoft only gives out temporary links, so Windows images have to be downloaded by hand. macOS images aren't offered.

**Can I use a network drive?**
Yes, for your software folder. Keep the app itself on your computer, because network drives can disconnect. See [Using a network drive?](README.md#using-a-network-drive)

**Are my choices remembered?**
Yes. The app saves your folder, systems, ticks and other settings for next time.
