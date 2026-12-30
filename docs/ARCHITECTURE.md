# Architecture overview

Skelly is a Python desktop application built around Qt widgets and a pixel-art animation system. It is not a web service.

```mermaid
flowchart TD
    U[User] --> UI[Qt desktop UI]
    UI --> M[Companion and Smart Motion]
    M --> K[Optional KWin integration]
    M --> A[Bundled or imported sprite assets]
    UI --> C[Conversation controller]
    C --> L[Local history and optional memory]
    C --> P{Selected AI backend}
    P -->|Cloud| R[Codex app-server]
    P -->|Local| G[llama-cli and GGUF model]
    UI --> T[Local desktop and document utilities]
```

## Component boundaries

- `skelly.py` coordinates the application, menus, chat and settings.
- `companion.py`, `motion.py`, `smart_logic.py` and `smart_motion.py` drive character behavior and movement. `kwin_bridge.py` integrates with the window manager.
- `core.py` contains backend communication and supporting logic. `chat_ui.py` renders conversation widgets.
- `history_store.py` and `vault.py` manage local conversation storage and optional encrypted history.
- `attachment_logic.py`, `dictation.py`, `workstation.py` and the workspace/control UI modules provide local utilities.
- `character_pack.py` validates imported sprite images; the default animation assets are bundled and checksum-verified.

## Storage and trust boundaries

The application uses separate XDG config and data directories. Provider authentication is stored in a dedicated Codex home. Runtime files are intentionally outside the repository. Local tools run as the current OS user; remote operations are distinct from offline utilities. See the [security notes](../SECURITY.md) for the limits of local encryption, remote communication, native tools and updates.

## Validation

Automated tests cover selected logic and mocked workflows. Live provider integration, hardware and compositor interaction remain manual validation tasks. See [TESTING.md](../TESTING.md).
