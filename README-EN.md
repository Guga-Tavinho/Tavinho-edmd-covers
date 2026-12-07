<p align="right">
  <a href="./README.md">Português</a> |
  <strong>English</strong> |
  <a href="./README-ES.md">Español</a>
</p>

# Cover Art Firmware for EverDrive-MD V2

Firmware for the EverDrive-MD V2 that shows **game covers in the file browser**. When the cursor is on a ROM, its cover appears next to the list, like in modern flashcart menus.

It comes with **EDMD Cover Tools**, a Windows program that installs the firmware on the SD card and adds covers for your games.

<h2 align="center">🎥 Video Demonstration</h2>

<p align="center">
  <a href="https://www.youtube.com/watch?v=ZBZwvmXG3as&t=1s">
    <img
      src="https://i.imgur.com/IX8iTHN.jpeg"
      alt="Watch the video demonstration"
      width="700"
    >
  </a>
</p>

<p align="center">
  Click the image to watch it on YouTube.
</p>

## What you need

- An EverDrive-MD V2 with an SD card.
- A PC with Windows 10 or 11 (64-bit) and an internet connection.

## Download

- **EDMD Cover Tools:** download [`EDMD-Cover-Tools.exe`](https://github.com/Guga-Tavinho/Tavinho-edmd-covers/releases/tag/Cover-Tools-2.0). No install needed, just open it.
- **Firmware:** EDMD Cover Tools downloads and installs it for you. To do it by hand, get it from the [releases](https://github.com/Guga-Tavinho/Tavinho-edmd-covers/releases) in Portuguese (`COVERS-PTBR.BIN`), English (`COVERS-EN.BIN`) or Spanish (`COVERS-ES.BIN`).

The `.exe` is not signed, so Windows may show a SmartScreen warning. Click **More info → Run anyway**.

## How to use

### 1. Install the firmware

1. Put the EverDrive SD card in the PC and open **EDMD Cover Tools**. It finds the card on its own; if it doesn't, choose the card at the top of the window.
2. In **Install firmware**, choose the language and click **Install to card**. The `.BIN` file is copied to the root of the SD card.
3. Put the SD card in the EverDrive, open the **OS Update** menu and choose the `.BIN` file.

You only need to do this once. Adding or changing covers later does not require updating the firmware again.

### 2. Add the covers

1. **My games** lists the games on the card and which ones already have a cover.
2. To get covers, use one of these:
   - **Search covers online:** downloads covers from the [`covers-pack`](https://github.com/Guga-Tavinho/Tavinho-edmd-covers/tree/main/covers-pack) folder, with more than 800 games.
   - **Search covers locally:** uses images from a folder on your computer, matched by game name.
   - **Choose cover…:** picks the cover for a single game. **Adjust crop…** lets you change the framing.
3. In **Generate .PAK**, click **Generate .PAK**. The covers are written to the card.
4. Put the SD card in the EverDrive and open the file browser.

The preview shows how each cover will look on the EverDrive before you write it.

## Good to know

- Covers are shown for `.bin` ROMs.
- Covers are stored in `0.PAK` and `A.PAK` to `Z.PAK` at the root of the SD card, split by the first letter of the game name (`0.PAK` is for names that start with a number).
- Each `.PAK` holds up to **150 covers**, for up to **4,050 covers** in total.
- On screen, a cover is 128x160 pixels with 16 colors. The program converts it from PNG or JPG.
- The firmware also fixes page switching in the file browser: when you go to the next or previous page, the cursor moves to the first game on the page.
- EDMD Cover Tools can also write the cover for a single game, delete all covers from the card (with a backup) and export the list of games without a cover.
- The firmware does not change the EverDrive recovery area. If the console does not start after the update, turn it on while holding **A+B+C** to go back to the recovery firmware.

# Credits

Cover art firmware and tool by: Tavinho Games

Follow on Instagram: **[@tavinho.games](https://instagram.com/tavinho.games)**  
Subscribe to the channel: **[youtube.com/@tavinho-games](https://youtube.com/@tavinho-games)**
