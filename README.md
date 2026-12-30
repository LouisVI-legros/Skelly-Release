<p align="center">
  <img src="preview.gif" width="160" alt="Skelly, an animated pixel-art skeleton">
</p>

<h1 align="center">Skelly</h1>

<p align="center"><strong>A little companion for your Linux desktop.</strong></p>
<p align="center">Python · Qt 6 · Fedora KDE · v0.1.0 (experimental)</p>

Skelly combines a window-aware animated pixel-art mascot, an AI chat interface and local productivity tools. The idea is to turn a conventional desktop assistant into a small character that moves, reacts and can be customized, while giving users explicit choices about their data and AI provider.

The mascot and desktop tools can be used without connecting an AI account. Cloud and local inference are optional.

[Installation](#getting-started) · [Screenshots](#screenshots) · [Features](#features) · [Privacy](#privacy-and-security) · [User guide](docs/USAGE.md)

## Screenshots
### Live desktop demonstration

![Skelly in action](docs/media/skelly-demo.gif)
<p align="center">
  <img src="docs/media/chat-demo.png" width="650" alt="Skelly chat window displaying a fictional conversation">
</p>

*Chat interface with synthetic demonstration messages, in French. No account is connected.*

| Temporary chat | Smart Motion |
| --- | --- |
| <img src="docs/media/temporary-chat.png" width="400" alt="Temporary chat with history and memory disabled"> | <img src="docs/media/smart-motion-menu.png" width="300" alt="Smart Motion controls and animation tests"> |

The screenshots are actual Qt interface captures in an isolated offscreen test session, not a recording of a live Fedora desktop or a connected AI session. Appearance can vary by desktop theme. The animation at the top previews the bundled sprite.



## Features

- **Desktop companion:** drag, resize, hide, follow the cursor, react to battery and CPU use, sleep, moods, and spontaneous scenes.
- **Smart Motion:** 43 motion entries across walking, running, flying, jumping, hovering, landing, dodging and generic motorcycle riding. Configurable 30/60 FPS target, obstacle avoidance and diagnostics. Actual motion depends on the compositor.
- **Your character:** import a transparent PNG for simple animated movement, import a full sprite pack for articulated poses, or recolor the default skeleton with the supplied sprite generator.
- **AI chat:** optional Codex app-server connection using your own ChatGPT account, model and reasoning selection, quota display, or a locally installed GGUF model via llama.cpp. No credentials are bundled.
- **Privacy:** empty first-run history and memory, local archives, opt-in memory, temporary conversations, optional encrypted chat history, and a journal of explicit remote sends.
- **Input:** local push-to-record dictation with Whisper, local OCR, document attachments, selected screen capture and annotation.
- **Utilities:** resource monitor, application and window controls, volume, brightness, Wi-Fi/Bluetooth, file search, metadata-cleaned copies, PDF conversion/merge/compression, batch renaming, package installation and a local update center.
- **Extras:** small games, focus timer, daily reminders and keyboard shortcut launcher.

This is an experimental first public release. The application menus currently use French; this documentation is in English. It does not import any previous personal profile or conversations.

## Getting started

Target: Fedora KDE Plasma with Python 3 and Qt6. XWayland is recommended for window positioning. Other Linux setups have not been validated.

Install required dependencies yourself:

```bash
sudo dnf install python3-pyqt6 python3-pillow python3-cryptography xorg-x11-server-Xwayland
```

Clone or download this repository, then from its root:

```bash
bash install.sh
~/.local/bin/skelly
```

You can also run the source directly with Python 3:

```bash
python3 skelly.py
```

The installer verifies the asset checksums, installs only under your user directories, makes a launcher and menu entry, and does not request administrator access, install packages, authenticate, or automatically launch the app. Autostart is a separate setting.

### AI setup

Skelly can be used without any account. To use cloud chat, install the official Codex CLI yourself following [OpenAI's documentation](https://developers.openai.com/codex/cli/). Click **Se connecter** in the chat and sign in with your own account. The dedicated Codex home is inside Skelly's data directory. Model and quota availability depend on your account and the installed CLI version. Protocol compatibility may change.

For local inference, install `llama-cli` and obtain a compatible GGUF model from a trusted source. Use **Compte et modèle → Choisir un modèle local GGUF**. The app does not download the model. Local inference does not use a cloud provider, but native tools and third-party binaries must still be trusted. Remote chat remains a distinct, explicit choice.

Optional tools for local functionality include `pw-record` (PipeWire), `whisper-cli` and a compatible multilingual model named `ggml-base.bin` under `$XDG_DATA_HOME/skelly/voice/` (or `~/.local/share/skelly/voice/`), `tesseract`, `poppler-utils`, `wmctrl`, `brightnessctl`, `playerctl`, `ghostscript` and appropriate system utilities. Install only the tools you need. See the app messages if a tool is absent.

For step-by-step installation and troubleshooting, see [INSTALLATION.md](docs/INSTALLATION.md). For individual features and their limitations, see [USAGE.md](docs/USAGE.md).

## Create your character

Right-click the mascot → **Character / Personnage**.

- Import a transparent PNG (up to 2048 × 2048) for simple bobbing/rotating motion. A single picture cannot create individually articulated poses; use a full pack for that.
- Import a folder of custom PNG atlases. Only known image filenames are imported, dimensions are checked, files are re-encoded and the catalog is controlled by the app. Restart to apply.
- Restore the built-in skeleton at any time.

To generate a recolored skeleton (requires Pillow):

```bash
python3 tools/generate_sprites.py --accent '#dfae63' --out ./my-character
```

<img src="docs/media/character-menu.png" width="320" alt="Character import and restore menu">

See [CHARACTERS.md](CHARACTERS.md) for the atlas layout.

## Privacy and security

Read [SECURITY.md](SECURITY.md) before connecting a provider or installing updates. The app does **not** promise anonymity, absolute sandboxing or independently audited cryptographic security. No personal data, authentication files, actual conversations, past user settings, or personal artwork are shipped in this repository.

## Tests

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -v
```

The included tests cover the simulated Codex protocol, local storage, encryption, safe update-package checks, attachment parsing, window placement, all motion trajectories, and character import. Live Codex authentication, a real Fedora/KWin session, microphone hardware and real GGUF inference need additional manual testing. See [TESTING.md](TESTING.md).

## Project structure

| Area | Main files |
| --- | --- |
| Desktop mascot and application | `skelly.py`, `companion.py`, `motion.py`, `smart_motion.py` |
| AI and conversation | `core.py`, `chat_ui.py`, `history_store.py`, `vault.py` |
| Desktop integration and utilities | `kwin_bridge.py`, `workstation.py`, `workspace_ui.py`, `control_ui.py` |
| Character assets | `assets/`, `character_pack.py`, `tools/generate_sprites.py` |
| Automated validation | `test_*.py`, `assets.sha256` |

See [Architecture](docs/ARCHITECTURE.md) for data flow and implementation boundaries.

## Roadmap

- Validate movement and placement on a real Fedora KDE/Wayland desktop.
- Test live provider authentication and GGUF inference across supported configurations.
- Expand character packs and improve onboarding.
- Improve UI language coverage, theme compatibility and accessibility.
- Review security boundaries and add regression tests.

These are planned improvements rather than claims of current support.

## Development and AI disclosure

## Development & AI Transparency

Skelly is a personal project I created to explore AI integration, desktop automation and privacy-oriented software design.

I relied extensively on ChatGPT to develop this project. Most of the source code, automated tests and technical documentation were generated with its assistance.

My contribution focused on defining the concept, selecting features, designing the user experience, testing the application, providing iterative feedback and establishing privacy and security requirements.

I do not claim to have written the code independently. I want to be fully transparent about how this project was developed and the role AI played throughout the process.

This public edition features an original pixel-art skeleton and deliberately excludes the personal data and customizations of my private version.

Contributions, suggestions and feedback are welcome. Skelly is an independent project and is not affiliated with OpenAI or KDE.

## Uninstall

Close Skelly, then run `bash uninstall.sh` (or the installed copy in its app directory). It removes the application and launcher only; data is retained. See SECURITY.md for removing personal data.

## License

Distributed under the [MIT License](LICENSE). Third-party dependencies and optional models retain their own licenses.
