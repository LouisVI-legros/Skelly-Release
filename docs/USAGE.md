# User guide

Skelly's interface is currently primarily in French. The following workflows describe the available features; optional tools and provider integrations depend on your setup.

## The companion

Right-click the mascot to open its menu. Drag it to reposition it. Use Smart Motion to enable autonomous movement, configure fluidity, test a motorcycle animation or inspect the available motion entries. Use the diagnostic controls if placement behaves unexpectedly. The 30/60 FPS setting is a target, not a performance guarantee.

To choose a different character, open the character menu and import a transparent PNG or full character atlas pack. See [the character format](../CHARACTERS.md). A single image supports simple sprite movements; articulated actions require a complete pack.

## AI chat

Open the conversation window with the mascot menu. The window includes conversation history, a new-chat control, attachments, screen capture, OCR and dictation.

- Cloud: install the official Codex CLI and use **Se connecter**. Sign in with your own account, then select an available model and reasoning level. This connection may transmit selected data to the external provider.
- Local: install a suitable local inference executable and select a compatible GGUF file in the model menu. Local inference needs adequate system resources.
- Without either option, the mascot and independent utilities are still available.

Use **Conversation temporaire** to avoid writing the conversation to Skelly's local history or memory. This does not alter provider-side retention. Enable persistent memory and optional encrypted chat history only if you want those features. Encryption does not protect all application data.

## Files and vision

Use **Joindre** to choose an attachment. Use **Vision** to capture an area of the screen and annotate it, or extract text from an image. Review the content before sending it to the AI. OCR and dictation rely on optional local tools; audio is transcribed locally when configured.

## Desktop tools

Use the tools and settings menu for resource monitoring, window and application management, file utilities, reminders, small games and the focus timer. The set of usable system operations depends on your platform and installed tools. Review confirmation dialogs before changing system settings or manipulating files. Try document utilities on copies, not originals.

## Privacy checklist

- Keep personal data out of public examples and character packs.
- Choose local rather than remote inference when cloud sharing is not desired.
- Use temporary chat for conversations that should not enter the app's local history.
- Review explicitly selected attachments and captures before remote transmission.
- Read [SECURITY.md](../SECURITY.md) to understand the limits of these controls.
