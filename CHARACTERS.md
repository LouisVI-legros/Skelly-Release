# Character packs

The default character is generated from original pixel-art primitives in `tools/generate_sprites.py`. No artist sprite sheet, game asset or external image is required.

For a new character, import one transparent PNG in the mascot menu. The app generates simple motion-compatible atlases. It does not infer a skeleton, animate individual limbs or automatically generate a motorcycle pose. For higher fidelity, supply all of the following exact transparent PNG layouts using the supplied assets as templates.

| File | Dimensions | Layout |
|---|---:|---|
| skelly.png | 1536 × 2288 | 8 columns × 11 rows, 192 × 208 cells: idle, right walk, left walk, greeting, jump, error, rest, thinking, success, two rows of gaze directions |
| icon.png | 192 × 208 | avatar and launcher |
| life.png | 1280 × 960 | 4 × 3, 320 × 320 cells: neutral, sleeping, battery, heat, drink, happy, tired, sulk, tease, annoyed, reading, spare |
| motion.png | 1252 × 1252 | 4 × 4, 313 × 313 cells: bar, cursor, catch, hide, phone, coffee, yawn, computer, umbrella, shiver, dance, clap, chat, entrance, two spare |
| smart-*.png | 1024 × 1024 each | 4 × 4, 256 × 256 cells, 16 frames per clip |

Use the 43 named files in assets as a filename list. All frames must contain some non-transparent pixels. Keep placement and scale consistent. Do not include executable code, credentials or other private information. The importer accepts the PNGs only; settings, scripts and arbitrary manifest files are ignored. The app reconstructs the motion catalog from its bundled catalog and recalculates alpha bounds. Choose a directory or a directory containing an assets subdirectory.

The built-in animation set is a lightweight procedural approximation; trajectories differ even where some sprite poses are shared. Custom packs can use richer individual illustrations and poses.
