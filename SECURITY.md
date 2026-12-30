# Privacy and security

## Data boundary

- Skelly uses `$XDG_DATA_HOME/skelly` and `$XDG_CONFIG_HOME/skelly` (defaults: `~/.local/share/skelly` and `~/.config/skelly`). Codex gets a separate `CODEX_HOME` within the data directory. No previous application data is migrated.
- The initial profile contains no messages, memories, reminders, account credentials, models or personal file locations. Memory is off by default. Local settings are created by the running app.
- A remote request can send the selected prompt, personality, opted-in memory and explicitly selected attachments to Codex. The application asks before sending any attachment to the provider. The provider may retain information under its own terms. Temporary Skelly conversations are not written to Skelly chat history or memory; this is not a promise about provider-side retention.
- Codex is run with read-only sandbox settings and no automatic approval in this client. Read-only does **not** mean files are unreadable: use a separate OS user or stronger OS-level isolation for sensitive work. The app-server and other installed programs are trusted binaries, not audited by this project.
- Screen capture, OCR and microphone recording are explicit actions. Dictation uses local transcription and does not send automatically. Temporary files can exist during processing; paths and file names may appear in local logs.
- Optional encrypted chat history uses local AES-GCM and a password-derived key. It protects chat JSON, not every file, memory entry, provider record or attachment. Encryption and its migration have not received an independent security audit. Keep your password safe.
- Local KWin integration reads window geometry and state for placement; it does not transmit this data to a provider. The public edition has no bundled location-based network weather feature or analytics service.
- Desktop and file tools run local commands. Review confirmations, particularly file operations and package installation. Do not run Skelly as root.
- Local update packages can replace executable Python code. Checksums check the contents, not publisher identity. Only install packages from a trusted source. No remote auto-updater is enabled. Avoid sharing unsolicited update archives.

## Remove local data

Close Skelly, sign out of Codex if used, and inspect these directories before removing them: `$XDG_DATA_HOME/skelly`, `$XDG_CONFIG_HOME/skelly` (default paths above). The uninstall script intentionally leaves them intact to prevent accidental loss. Removing the data directory removes local app history, memory, imported characters and the dedicated authentication state. It does not remove provider-side records or revoke external sessions. Use the provider's account settings as needed.

## Publishing safely

Commit source, bundled synthetic assets and documentation only. Never commit runtime data, screenshots containing real information, tokens, credentials, actual logs, user models or private character packs. Begin with a fresh Git history. Review all staged filenames and content before publishing. Report security issues privately to the maintainer using GitHub private vulnerability reporting if enabled; do not post credentials or sensitive examples in public issues.
