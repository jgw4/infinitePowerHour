# Infinite Power Hour
Do you know what a power hour is?? It's where you watch about a minute of a music video, then a transition video happens. When that transition happens, you sip the beer that you are holding. The video does that 60 times, 60 minutes, thus a power hour. You should have 4 beers by the end of the hour. Normally these are finely crafted pieces of cinema made by frat boys, but today I have made a tool that allows power hours to be created magically using either local files, youtube playlist URLs, or just random youtube videos.
![Player Window](img/screenshot1.png)
![Options Window](img/screenshot2.png)

At its core, this is a desktop Python app that:

- lets you choose music and transition sources in the `Options` window from a local folder, a YouTube playlist, or a lucky random YouTube pick
- uses VLC to play a random music clip followed by a transition, then loops forever until you stop it

I want to issue a definitive exe, .app and linux distributions down the road, but only once it gets a bit more poslish
## Requirements

- Python 3.11+
- VLC media player installed on Windows so `python-vlc` can talk to the native VLC runtime

```powershell
py -m pip install -r requirements.txt
```

## Install

[EXE Download (v0.1)](dist/InfinitePowerHour_0.1)

## Build EXE

Install PyInstaller:

```powershell
py -m pip install pyinstaller
```

Build the portable Windows executable:

```powershell
.\build_exe.ps1
```

The output file will be:

```text
dist\InfinitePowerHour.exe
```

## Run

```powershell
py app.py
```

## Notes

- Use `Options` to set sources, music lucky-mode genre filters, multiline custom lucky-term lists, clip lengths from 1 second up to full-video playback, and a session timer in whole minutes that defaults to 60.
- Music clips default to 50 seconds and transition clips default to 10 seconds.
- The transport bar below the player includes symbol controls for play, pause/resume, stop, skip, fullscreen, a dedicated `i` info button, and a volume slider.
- The entire `Options` window is resizable and scrollable.
- The UI uses an Apple-leaning light theme with San Francisco font when that font is available on the system; otherwise it falls back to the closest installed UI font.
- Folder and YouTube sources pick a random video, and timed clips jump to a random point inside that video.
- If the current clip comes from YouTube, the video title is shown below the player.
- Full screen mode expands only the video player, not the rest of the app window.
- The dedicated `i` info button opens the app's software attributions and license information.
- Lucky music mode searches YouTube for a random music video.
- Lucky transition mode chooses from the line-separated custom term list shown in `Options`, which is prefilled with the app's default random-video terms.
