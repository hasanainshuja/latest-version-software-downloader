# Version history and archive

This folder keeps a copy of each earlier version of Latest Version Software Downloader, so you can look back, compare, or return to one. For the newest version, use the [Releases page](https://github.com/hasanainshuja/latest-version-software-downloader/releases).

The newest version is listed first. **See what changed** shows every line that was added or removed since the version before it.

| Version | Date | Copy | Compare |
| --- | --- | --- | --- |
| **1.0 (current)** | 2026-12-26 | [Newest code](https://github.com/hasanainshuja/latest-version-software-downloader/tree/v1.0) | [See what changed](https://github.com/hasanainshuja/latest-version-software-downloader/compare/a895dc8...6f8dcb4) |
| 6. First public 1.0 | 2026-12-26 | [6-first-public-1.0](6-first-public-1.0) | [See what changed](https://github.com/hasanainshuja/latest-version-software-downloader/compare/db099f4...a895dc8) |
| 5. Renamed to 1.0 | 2026-12-26 | [5-renamed-1.0](5-renamed-1.0) | [See what changed](https://github.com/hasanainshuja/latest-version-software-downloader/compare/52e5993...db099f4) |
| 4. Version 1.2.1 | 2026-12-26 | [4-version-1.2.1](4-version-1.2.1) | [See what changed](https://github.com/hasanainshuja/latest-version-software-downloader/compare/2a66884...52e5993) |
| 3. Version 1.2 | 2026-12-26 | [3-version-1.2](3-version-1.2) | [See what changed](https://github.com/hasanainshuja/latest-version-software-downloader/compare/5425f77...2a66884) |
| 2. Version 1.1 | 2026-12-26 | [2-version-1.1](2-version-1.1) | [See what changed](https://github.com/hasanainshuja/latest-version-software-downloader/compare/10646b1...5425f77) |
| 1. First version | 2026-12-26 | [1-first-version](1-first-version) | |

The numbers go from 1.2.1 back to 1.0 because the early versions were tests before the first public release.

## What changed

**1.0 (current)**
- A program's details are shown line by line, with its systems in a list beside them
- "OS images" is now called "Linux OS images"
- Raspberry Pi OS moved into "Linux OS images ARM64"
- Added the [help guide](../HELP.md), pictures and network drive advice

**6. First public 1.0**
- Recognizes 115 more programs, and keeps 54 of them up to date
- Never replaces a file with an older version
- Remembers GitHub's answers for an hour, to stay under its limit
- Shows results in one window, with one name per line

**5. Renamed to 1.0**
- Changed the version number to 1.0
- Adds missing version numbers to file names

**4. Version 1.2.1**
- Reads folders on network drives reliably

**3. Version 1.2**
- Puts the program's name in front of unclear file names

**2. Version 1.1**
- Added "Keep older versions" and "Find older versions"
- Added "More folders", to look after subfolders by system
- Added operating system images
- Removed support for Intel Macs

**1. First version**
- Keeps a folder of full offline installers up to date

## Running an earlier version

These are copies of the code, so they need [Python](https://www.python.org/downloads/) 3.9 or newer. Download the project, open a terminal in the version's folder, and run:

```
python run.py
```

Earlier versions have problems that were fixed later, and they share their settings with the version you use now. Try them on a copy of your software folder.

## Releasing a new version

1. Copy the current version here before changing its number, for example for 1.0:
   ```
   mkdir archive/7-version-1.0
   git archive v1.0 run.py software_downloader LICENSE | tar -x -C archive/7-version-1.0
   ```
2. Give the new version its own number, such as 1.1, in `software_downloader/core.py`. Never reuse a number.
3. Add it to this page, then push a new tag, such as `v1.1`. Earlier releases and their downloads stay on the Releases page.
