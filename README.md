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
* **Full File & Folder Management:** Import, extract, copy, move, create, and delete files and folders seamlessly.
* **Drag & Drop:** Drag and drop files or ZIP archives directly into the browser window.
* **Smart File Launching:** Double-click video, audio, image, and text files to open them in their corresponding built-in tool.
* **Themed Text Editor:** Edit plain text and source-code files inside a matching themed editor.
* **Quick Terminal Access:** Type `cmd` in the address bar and press **Enter** to launch a terminal in the current vault folder.
* **IDE:** You can `write` code and it show `Syntax highlighting` and it have a file tree and it looks good.

---

## Supported Media & Text Formats

| Category | Supported Extensions |
| --- | --- |
| **Video** | `.mp4` `.avi` `.mkv` `.mov` `.wmv` `.flv` `.webm` |
| **Audio** | `.mp3` `.wav` `.ogg` `.flac` `.m4a` `.aac` `.wma` `.opus` |
| **Images** | `.png` `.jpg` `.jpeg` `.gif` `.bmp` `.webp` `.tif` `.tiff` `.ico` |
| **Text & Code** | `.txt` `.md` `.py` `.json` `.csv` `.log` `.xml` `.html` `.htm` `.css` `.js` `.ts` `.yaml` `.yml` `.ini` `.toml` `.rst` `.sql` `.sh` `.bat` `.ps1` `.c` `.h` `.cpp` `.java` |

> **Note:** Media codec availability can vary depending on your operating system.

---

## Requirements

* **Python** with **Tkinter** available
* **PySide6**
* **tkinterdnd2**

Install the required Python packages:

```powershell
python -m pip install PySide6 tkinterdnd2

```

> **Optional CLI Tools:** Python, Java, GCC, and other command-line utilities are optional. To run them inside the terminal, install them separately and ensure their executable paths are configured in your system `PATH`.

---

## Run

Start Universal Vault from the project directory:

```powershell
python main.py

```

1. Open an existing archive with **OPEN VAULT**, or import files directly into the current in-memory vault.
2. Click **SAVE VAULT** whenever you are ready to write your in-memory vault changes to disk.

---

## Terminal Notes

* **Working Copy & Sync:** Typing `cmd` in the address bar opens your system shell inside a temporary working copy of the vault starting at the active virtual folder. When you exit the terminal, added, modified, and deleted files are synced back into the in-memory vault. Remember to save the vault afterward to persist changes to the archive file.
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

### Terminal

| Shortcut | Action |
| --- | --- |
| **Ctrl + L** | Clear the display |
| **Up / Down** | Browse command history |

---

## Project Layout

```text
Universal_Vault/
├── Tools/            # Built-in media viewers, text editor, and shell terminal modules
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

works (test3)
