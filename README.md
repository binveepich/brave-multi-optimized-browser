**English** | [Tiếng Việt](README.vi.md)

![Brave Multi-Optimized Browser: many accounts on one PC, each in its own separate Brave](docs/images/banner.png)

**Brave Multi-Optimized Browser (BmoB)** is an all-in-one manager for many accounts on Windows. Each account gets its own
Brave browser, so cookies and logins never mix, and you control all of them from one window.

![Searching for two client profiles, selecting both and opening them together](docs/images/demo.gif)

## Features

- **Picture cards** for every profile: your own picture, icon, color, label, group and note. The Brave window takes
  the color of its profile.
- **Many at once:** create, open, close, group, label or delete several profiles together, and arrange their open
  windows in a grid.
- **Shared extensions:** add one from the Chrome Web Store or a `.crx`/`.zip` file and every profile gets it. You can
  turn it off for single profiles.
- **Separate environments:** each profile can have its own proxy, language and start pages.
- **Trash:** deleted profiles can be restored, logins included.
- **Fits your PC:** picks a performance mode from your RAM, CPU and disk. You can change it by hand.
- **Your look:** light or dark theme, main color, card size, and whether notes show on the cards.
- **English and Vietnamese:** choose the language at the bottom left of the window.

## Getting started

You need 64-bit Windows 10 or 11 and [Python](https://www.python.org/downloads/) 3.10 or later. No other packages are
required.

1. Get the source: click **Code → Download ZIP** and unpack it, or use `git clone`.
2. Run `start.cmd`. The first time, it downloads Brave from Brave's official releases (about 260 MB) and checks its
   SHA-256.

Run `update.cmd` to update Brave. Do this often: Brave does not update itself when used this way.

## Screenshots

![Main window with profile cards, groups and which profiles are running](docs/images/main.png)

| Edit a profile | Shared extensions |
| :---: | :---: |
| ![Edit panel with picture, icon, color, name and group](docs/images/edit.png) | ![Extensions page with a field for a Chrome Web Store link](docs/images/extensions.png) |
| **Performance** | **Light theme** |
| ![Performance page with modes, animations and tab sleep](docs/images/performance.png) | ![Main window in the light theme](docs/images/main-light.png) |
| **Appearance** | |
| ![Appearance page with theme, main color and card size](docs/images/appearance.png) | |

The screenshots show sample data. The theme follows Windows.

## How profiles are separated

![Each profile is its own Brave with its own data folder; only extension code is shared](docs/images/how-it-works.svg)

Each profile is a separate Brave with its own data folder. Cookies, passwords, history, cache, extension data and
processes are never shared.

```text
workspace/
├── profiles/<id>/
│   ├── profile.json    name, group, label, proxy...
│   ├── avatar
│   └── browser/        all Brave data of this profile
├── extensions/         shared extension code
├── settings.json       performance and language
└── trash/
```

When a proxy is set, WebRTC is also kept from bypassing it.

**Limits to know about**

- Brave slightly changes some fingerprints (such as canvas) in each profile. BmoB does not fake any other
  device details, so websites may still recognize that profiles run on the same PC.
- When animations are off, websites are told that the browser prefers reduced motion.
- Without a proxy, all profiles share the same IP address.
- Brave encrypts logins with your Windows account. After copying `workspace/` to another PC, you have to log in again.
- Follow the terms of the services you use; many limit the number of accounts per person.

## Performance

The **Performance** page is set to **Automatic for this PC** by default. Changes apply the next time a profile is opened.

| Mode | Chosen when | Animations | Unused tabs | Opening several profiles |
|---|---|---|---|---|
| Light | 8 GB of RAM or less, or 4 CPU threads or fewer | Off | Sleep, maximum | One by one, 2.5 seconds apart |
| Balanced | 16 GB of RAM or less, or 8 CPU threads or fewer | Fast | Sleep, medium | One by one, 1 second apart |
| Full | The PC is faster than that | Full | Up to Brave | Right away |

If the data is on a hard disk (HDD), profiles open at least 1.5 seconds apart. When RAM is running out, BmoB asks
before opening more.

If Brave shows a black screen or closes by itself, turn on **Compatibility mode** on this page. If the manager window
itself is black, run `safe-mode.cmd`.

## Development

```text
brave_multi/
├── store.py         profile storage
├── browser.py       starts and controls Brave windows
├── performance.py   settings, look and the mode that fits the PC
├── extensions.py    shared extensions
├── server.py        local API, only listens on 127.0.0.1
├── fetch.py         downloads and updates Brave
├── i18n.py          interface language
├── launcher.py      start of the packaged BmoB.exe
└── ui/              HTML, CSS, JavaScript and translations
exe/                 builds BmoB.exe
tests/
```

```powershell
python -m unittest              # quick tests, no Brave needed
python tests/check_brave.py     # checks with a real Brave; opens a few windows and closes them
python tests/check_ui.py        # checks every function of the interface in Edge (needs: pip install playwright pillow)
python docs/make_images.py      # redraws the pictures above from sample data
python exe/build.py             # builds BmoB.exe into dist/ (needs: pip install pyinstaller)
```

To add a language, see [i18n.py](brave_multi/i18n.py). Read [CONTRIBUTING.md](CONTRIBUTING.md) before sending changes.

## License

[MIT](LICENSE). The project began as a fork of [portapps/brave-portable](https://github.com/portapps/brave-portable);
the current version is a rewrite and no longer uses code from that project.

This is an independent project, not affiliated with Brave Software. Brave is a trademark of Brave Software, Inc.
