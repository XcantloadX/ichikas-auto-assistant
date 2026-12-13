# Ichika's Auto Assistant

[Chinese](./README.md) | [English](./README.en.md)

<small>Related projects: [
    <a href="https://github.com/XcantloadX/kotones-auto-assistant">Kotone's Auto Assistant</a>,
    <a href="https://github.com/XcantloadX/kotonebot">kotonebot automation framework</a>
]
</small>

<center><img src="./iaa/assets/icon_round.png" width="128"/></center>

Ichika's Auto Assistant, abbreviated as iaa, is an automation script for daily tasks in Project SEKAI: COLORFUL STAGE!. It is built on the kotonebot automation framework and uses OpenCV to detect the screen state for automation.

> [!IMPORTANT]
> Ichika's Auto Assistant is **only intended for routine daily-task cleanup**. It does not and will not support cheating-related features, such as auto live behavior intended for ranking.

## Roadmap

* Reward claiming
    - [x] Claim gifts
    - [ ] Claim mission rewards, including pass rewards
* Watch ads (CM)
    - [x] Ads at Scramble Crossing
    - [ ] Ads in the music shop
* Auto live
    - [x] Basic functionality
    - [x] Farm live count / leader count (LIVE FINISH)
    - [x] Farm CLEAR count (complete 50 lives)
    - [x] Farm cleared-song count (complete 10 different songs)
* Multi-server support
    - [x] Taiwan server
    - [ ] Mainland China server
    - [ ] Global server
* Auto story
    - [x] Auto main story
    - [x] Auto current event story
* Area conversations
* Virtual live
* MySEKAI auto collection
* Native mobile runtime

## Disclaimer

By downloading and using Ichika's Auto Assistant, you acknowledge that you have read and agree to the following:

1. This project is **not cheat software** and does not modify game content.
2. You are responsible for any risk caused by using this project, including possible **account bans**.
3. This project is not affiliated with CraftEgg, Crypton Future Media, Colorful Palette, SEGA, Nuverse, or Ariel Network.
4. This project is provided for free and is **not allowed for commercial use**, including selling packaged builds of this project.
5. Any game assets used by this project, if any, come from SekaiViewer.

By continuing to download, install, or use this project, you confirm that you have fully read, understood, and agreed to the risks and terms above. If you do not agree, stop using this project immediately and delete all related files.

## Installation

Python 3.10 (Windows) is required.

```bash
pip install ichikas-auto-assistant
```

For regular users, the [LmmPyLauncher](https://github.com/kotonebot/LmmPyLauncher) launcher is recommended: double-click the exe and it will automatically set up Python, install and auto-update this program. See the [LmmPyLauncher section](#distributing-via-lmmpylauncher) below.

## Usage

The program provides both a GUI and a command line, unified under the `iaa` command. Configuration and logs are stored in `conf/` and `logs/` under the **current working directory** (the launcher sets the working directory to the exe location automatically).

### GUI

```bash
iaa gui
```

### CLI

```bash
# Show help
iaa --help
# List available tasks
iaa list tasks
# Run regular tasks according to the config
iaa run
# Explicitly run one or more tasks
iaa invoke start_game solo_live
# Run a single task
iaa invoke main_story
# Run auto live with parameters
iaa invoke auto_live --count-mode specify --count 10 --loop-mode list --auto-mode game_auto
```

`python -m iaa` is equivalent to `iaa`.

## Development

Install `just` first, then run:

```powershell
# Configure the Python environment
just setup
# Build resource files
just res

# Start the GUI
uv run launch_desktop.py
# Or use VS Code to start "main (GUI)"

# Start the CLI
uv run launch_cli.py ... # See Usage -> CLI above for arguments
```

For now, later development documentation can refer to Kotone's Auto Assistant.

#### Command-line usage

`iaa-cli.exe` wraps nothing: **every** argument is forwarded verbatim to `iaa`, and its exit code
becomes the process exit code — safe to embed in scripts:

```powershell
dist\iaa-cli.exe list tasks
dist\iaa-cli.exe run
dist\iaa-cli.exe invoke auto_live --count-mode specify --count 10
dist\iaa-cli.exe --debug run > out.txt   # output can be redirected
```

The CLI build performs **no environment setup** — no mirror probing, no update check, no package
install, no Python deployment. It locates an interpreter and starts, which takes about 0.5 s.
**Double-click `iaa.exe` once before using it**; otherwise the CLI reports "not installed, run the
GUI once" and exits with code 1.

#### Runtime behaviour

- The launcher switches the working directory to the exe location, so `conf/` and `logs/` end up
  next to the exe — same convention as running from source.
- Each start compares against the latest version on PyPI and auto-installs updates.
- `--skip-update` skips the update check; `--install-version=<ver>` installs a specific version.

#### Known limitations

1. **Before the package is published to PyPI**, a double-click fails because no version can be
   resolved. Verify the full chain with a local wheel instead:

   ```powershell
   dist\iaa.exe --install-from-package=dist\ichikas_auto_assistant-26.10.1-py3-none-any.whl
   ```

   That flag installs and then launches immediately, and implies `--skip-update`.

2. **The launcher prepares Python entirely on its own**: `python_path` in `launcher.json` (required,
   relative to the exe) points at `python-3.10.11\python.exe`. When that file is missing, the
   launcher asks once and downloads the embeddable Python into its parent directory; it never uses
   the Python on PATH. So a machine with 3.11/3.13 installed cannot break the install, and the
   user's global site-packages is left untouched. To ship your own Python distribution instead,
   point `python_path` at that distribution's `python.exe` (its directory and version are then
   independent of `python_version`).

3. **Do not run both exes at the same time**: they share `python-3.10.11/` and `conf/`, so
   concurrent starts can collide while updating packages or writing config.
4. **The GUI build takes no arguments**: unknown switches passed to `dist\iaa.exe` are dropped, and
   positionals such as `run` abort with an error. Use `dist\iaa-cli.exe` for command-line work.

### Contributing

TODO

## License

Ichika's Auto Assistant is open source under the GPLv3 license.
