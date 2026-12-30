# Installation and troubleshooting

Skelly targets Fedora KDE Plasma with Python 3 and Qt 6. This is an experimental release; support for other distributions, Windows and macOS is not established.

## 1. Download and extract

Download the repository archive from GitHub using **Code → Download ZIP**, or use Git to clone the repository. Extract the archive before attempting to execute anything. Open the extracted directory in Dolphin and open a terminal there. The directory must contain `install.sh` and `skelly.py`.

## 2. Install required packages

```bash
sudo dnf install python3-pyqt6 python3-pillow python3-cryptography xorg-x11-server-Xwayland
```

The system package installation requires administrator permissions. Skelly itself does not.

## 3. Install and start

Run the following commands in the extracted repository directory:

```bash
bash install.sh
~/.local/bin/skelly
```

The installer creates a user-local command and a KDE menu entry. Alternatively, skip installation and run `python3 skelly.py` in the source directory. Verify the bundled images beforehand with `sha256sum -c assets.sha256`.

Skelly starts with its default character and an empty profile. Right-click the mascot to access its menu, or open the chat. No account is required for basic desktop features.

## 4. Optional capabilities

| Capability | External prerequisites |
| --- | --- |
| Cloud AI | Official Codex CLI, supported app-server protocol, personal account |
| Local AI | Independently installed `llama-cli` and a compatible GGUF model |
| Speech-to-text | `pw-record`, `whisper-cli`, multilingual `ggml-base.bin` model |
| OCR and PDF utilities | `tesseract`, `poppler-utils`, `ghostscript` as applicable |
| Desktop/media controls | KWin, plus tools such as `wmctrl`, `brightnessctl`, `playerctl` where available |

Some operations depend on compositor, session, permissions and installed binaries. Optional tools are not downloaded automatically. See the [README](../README.md) for AI configuration and [SECURITY.md](../SECURITY.md) for data boundaries.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| Installer reports missing Fedora dependencies | Complete step 2 and run `bash install.sh` again. |
| Launcher not found | The previous installer run must have completed successfully; run step 3 from the extracted directory. |
| `install.sh` not found | Check `pwd` and `ls`; enter the directory that actually contains the script. |
| Mascot appears but AI chat is unavailable | The desktop features do not require AI; configure an optional provider separately. |
| Positioning or movement behaves unexpectedly | Check the Smart Motion diagnostic menu; compositor behavior differs across sessions. |
| Local speech, OCR or system tools unavailable | Check that the corresponding optional binary/model is installed. |
| Authentication or model catalog fails | Confirm the official CLI is installed and compatible; don't paste authentication tokens into bug reports. |

For a reproducible bug report, include the app version, distribution, KDE version, a minimal description and non-sensitive errors. Avoid sharing full logs, personal paths or raw credentials.

## Removal

Quit Skelly before running `bash uninstall.sh` from the extracted repository (or installed app directory).

The script removes the application and launcher, not your personal profile. See [SECURITY.md](../SECURITY.md#remove-local-data) for the separate local-data removal procedure.
