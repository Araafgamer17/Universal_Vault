# Universal Vault

Universal Vault is a cyber-green desktop file browser for ZIP-based vaults. It includes media viewers, a text editor, and a shell terminal for working with files inside the current vault.

## Features

- Open `.zip`, `.vault`, and `.axv` archives; save as `.zip` or `.vault`.
- Import, extract, copy, move, create, and delete files and folders.
- Drag and drop files or ZIP archives into the browser.
- Double-click video, audio, image, and text files to open them in the matching tool.
- Use the themed text editor for common text and source-code files.
- Type `cmd` in the address bar and press Enter to open a terminal in the current vault folder.

### Supported media and text formats

- **Video:** `.mp4`, `.avi`, `.mkv`, `.mov`, `.wmv`, `.flv`, `.webm`
- **Audio:** `.mp3`, `.wav`, `.ogg`, `.flac`, `.m4a`, `.aac`, `.wma`, `.opus`
- **Images:** `.png`, `.jpg`, `.jpeg`, `.gif`, `.bmp`, `.webp`, `.tif`, `.tiff`, `.ico`
- **Text:** `.txt`, `.md`, `.py`, `.json`, `.csv`, `.log`, `.xml`, `.html`, `.htm`, `.css`, `.js`, `.ts`, `.yaml`, `.yml`, `.ini`, `.toml`, `.rst`, `.sql`, `.sh`, `.bat`, `.ps1`, `.c`, `.h`, `.cpp`, `.java`

Codec support for media can depend on the operating system.

## Requirements

- Python with Tkinter available.
- PySide6.
- tkinterdnd2.

Install the Python packages:

```powershell
python -m pip install PySide6 tkinterdnd2

```

Python, Java, GCC, and other command-line tools are optional. To run them from the terminal, install them separately and make sure their executable paths are available in `PATH`.

## Run

From the project directory:

```powershell
python main.py

```

Open an archive with **OPEN VAULT**, or import files into the current in-memory vault. Use **SAVE VAULT** to write the current vault to disk.

## Terminal notes

Typing `cmd` in the address bar opens the system shell in a temporary working copy of the vault, starting at the current virtual folder. When the terminal exits, the browser syncs added, changed, and deleted files back into the in-memory vault. Save the vault afterward to persist those changes to the archive.

The terminal runs with your normal operating-system permissions; it is not a security sandbox. Commands can access files outside the vault. Only changes inside the terminal's working copy are synced back into the vault.

## Keyboard shortcuts

* **F11:** Toggle fullscreen.
* **Esc:** Exit fullscreen.
* In the text editor: **Ctrl+O** open, **Ctrl+S** save, **Ctrl+Shift+S** save as, **Ctrl+N** new document.
* In the terminal: **Ctrl+L** clear the display; **Up/Down** browse command history.

## Project layout

```text
main.py
Tools/
  Audio_player.py
  Picture_viewer.py
  Terminal.py
  Text_editor.py
  Video_player.py

```

## Preview

<img width="852" alt="Universal Vault main window" src="https://raw.githubusercontent.com/Araafgamer17/Universal_Vault/refs/heads/main/readme-assets/Preview.png" />
