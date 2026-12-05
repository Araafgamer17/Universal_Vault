<div align="center">

<img src="https://capsule-render.vercel.app/api?type=waving&color=0:05190d,50:0d3b1e,100:00ff66&height=180&section=header&text=Universal%20Vault&fontSize=44&fontColor=00ff66&fontAlignY=38&desc=Cyber-Green%20Desktop%20File%20Browser%20for%20ZIP-Based%20Vaults&descAlignY=60&descColor=a8ffcb" alt="Universal Vault Banner" width="100%" />

<br />

[![Python](https://img.shields.io/badge/Python-Tkinter-00ff66?style=for-the-badge&logo=python&logoColor=05190d&labelColor=0d1f14)](#requirements)
[![Qt UI](https://img.shields.io/badge/UI-PySide6-00e65c?style=for-the-badge&logo=qt&logoColor=05190d&labelColor=0d1f14)](#requirements)
[![Archives](https://img.shields.io/badge/Archives-.ZIP%20%7C%20.VAULT%20%7C%20.AXV-00cc52?style=for-the-badge&labelColor=0d1f14)](#features)
[![Shell](https://img.shields.io/badge/Terminal-cmd%20Sync-00b347?style=for-the-badge&logo=windowsterminal&logoColor=00ff66&labelColor=0d1f14)](#terminal-notes)

</div>

---

**Universal Vault** is a cyber-green desktop file browser built for working inside ZIP-based vaults. It brings together archive management, dedicated media viewers, a themed text editor, and an integrated shell terminal in a single workspace.

## Features

* **Archive Support:** Open `.zip`, `.vault`, and `.axv` archives, and save your vault as `.zip` or `.vault`.
* **Full File & Folder Management:** Import, extract, copy, move, rename, create, and delete files and folders seamlessly.
* **Drag & Drop:** Drag and drop files or ZIP archives directly into the browser window.
* **Explorer-Style Browsing:** Browse local Windows drives from **This PC**, or open the virtual `Vault:/` location to manage archive contents in the same themed window.
* **Smart File Launching:** Double-click video, audio, image, and text files to open them in their corresponding built-in tool.
* **Themed, Tabbed Text Editor:** Edit multiple plain-text and source-code files in separate tabs, with independent save and unsaved-change handling. Syntax highlighting is enabled in the IDE only.
* **IDE Explorer:** Right-click a supported code file and choose **OPEN WITH IDE** for a VS Code-style file explorer, editor, and terminal with a fixed Explorer sidebar and a resizable, snapping workspace.
* **Paint Studio:** Right-click a folder and choose **New > Create Photo**, or right-click an image and choose **Edit Image**. Paint opens separately from the browser and saves edits back to the selected image or vault entry.
* **Quick Terminal Access:** Type `cmd` in the address bar and press **Enter** to launch a terminal in the current folder.

---

## Supported Media & Text Formats

| Category | Supported Extensions |
| --- | --- |
| **Video** | `.mp4` `.avi` `.mkv` `.mov` `.wmv` `.flv` `.webm` |
| **Audio** | `.mp3` `.wav` `.ogg` `.flac` `.m4a` `.aac` `.wma` `.opus` |
| **Images** | `.png` `.jpg` `.jpeg` `.gif` `.bmp` `.webp` `.tif` `.tiff` `.ico` |
| **Text & Code** | `.txt` `.md` `.py` `.pyi` `.pyw` `.json` `.csv` `.log` `.xml` `.html` `.htm` `.css` `.js` `.jsx` `.ts` `.tsx` `.yaml` `.yml` `.ini` `.toml` `.rst` `.sql` `.sh` `.bat` `.ps1` `.c` `.h` `.cpp` `.java` `.cs` `.go` `.rs` `.php` `.rb` `.swift` `.kt` `.kts` |

> **Note:** Media codec availability can vary depending on your operating system.

---

## Requirements

* **Python** with **Tkinter** available
* **PySide6**
* **tkinterdnd2**
* **Pillow** for ICO export

Install the required Python packages:

```powershell
python -m pip install PySide6 tkinterdnd2 Pillow

```

> **Optional CLI Tools:** Python, Java, GCC, and other command-line utilities are optional. To run them inside the terminal, install them separately and ensure their executable paths are configured in your system `PATH`.

## Paint Studio

Paint opens in its own window, not in an editor tab. It includes freehand and pixel brushes, erasing, lines, rectangles, ellipses, logo text, texture patterns, color and zoom controls, and undo/redo. In the main window, right-click a folder and select **New > Create Photo**, or right-click an image and select **Edit Image**. Press **Ctrl+S** in Paint to update the selected image; for vault files, close Paint and then save the vault archive.

Use **SAVE XML** to save an editable Paint project. **EXPORT** creates local PNG, JPEG, ICO, or SVG files; JPEG transparency is composited onto white. SVG preserves vector drawing operations and embeds any imported raster artwork.

---

## Run

Start Universal Vault from the project directory:

```powershell
python main.py

```

1. Browse local drives from **This PC**, or open an archive with **OPEN VAULT** to work in `Vault:/`.
2. Click **SAVE VAULT** whenever you are ready to write vault changes to disk.
3. Right-click a folder for **New > Create Photo** or right-click an image to edit it in Paint.

---

## Terminal Notes

* **Working Copy & Sync:** In `Vault:/`, `cmd` opens a temporary working copy and syncs changes back when the terminal exits; save the vault to persist them. In a local drive folder, the terminal opens directly in that folder.
* **IDE Working Copy:** **OPEN WITH IDE** opens the selected code file and full vault in a temporary workspace. When the IDE closes, its file changes sync back into the in-memory vault; save the vault to persist them.
* **Permissions & Scope:** The terminal runs with your standard operating-system permissions rather than a security sandbox—commands can access paths outside the vault, though only changes made inside the terminal's working copy are synced back into the vault.

---

## Keyboard Shortcuts

### Global

| Shortcut | Action |
| --- | --- |
| **F11** | Toggle fullscreen |
| **Esc** | Exit fullscreen |

### Text Editor

| Shortcut | Action |
| --- | --- |
| **Ctrl + O** | Open document |
| **Ctrl + S** | Save document |
| **Ctrl + Shift + S** | Save document as |
| **Ctrl + N** | New document |
| **Tab close button** | Close a document after handling unsaved changes |

### Terminal

| Shortcut | Action |
| --- | --- |
| **Ctrl + L** | Clear the display |
| **Up / Down** | Browse command history |

---

## Project Layout

```text
Universal_Vault/
├── Tools/            # Built-in media viewers, Paint Studio, text editor, IDE, and shell terminal modules
├── readme-assets/    # Preview screenshots and visual assets for documentation
├── .gitignore        # Git ignore rules for temporary and local files
├── README.md         # Project documentation, features, and setup instructions
└── main.py           # Main application entry point (Universal Vault Archive Manager)

```
---

## Preview

| ![Main Vault Browser](https://raw.githubusercontent.com/Araafgamer17/Universal_Vault/refs/heads/main/readme-assets/Preview.png) | ![Preview 2](https://raw.githubusercontent.com/Araafgamer17/Universal_Vault/refs/heads/main/readme-assets/preview2.png) |
| --- | --- |
|  |  |

| ![Preview 3](https://raw.githubusercontent.com/Araafgamer17/Universal_Vault/refs/heads/main/readme-assets/preview3.png) | ![Preview 4](https://raw.githubusercontent.com/Araafgamer17/Universal_Vault/refs/heads/main/readme-assets/preview4.png) |
| --- | --- |
|  |  |

| ![Preview 5](https://raw.githubusercontent.com/Araafgamer17/Universal_Vault/refs/heads/main/readme-assets/preview5.png) | ![Preview 6](https://raw.githubusercontent.com/Araafgamer17/Universal_Vault/refs/heads/main/readme-assets/preview6.png) |
| --- | --- |
|  |  |

---
