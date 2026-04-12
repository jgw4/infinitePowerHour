import random
import threading
import sys
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, ttk

import vlc
from yt_dlp import YoutubeDL


VIDEO_EXTENSIONS = {
    ".3gp",
    ".avi",
    ".flv",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp4",
    ".mpeg",
    ".mpg",
    ".webm",
    ".wmv",
}

MUSIC_SEARCH_TERMS = [
    "official music video",
    "live session music video",
    "indie music video",
    "country music video",
    "pop music video",
    "rock music video",
    "hip hop music video",
]

RANDOM_VIDEO_TERMS = [
    "retro commercial",
    "wildlife documentary clip",
    "science explainer",
    "street interview",
    "how it's made",
    "animation short",
    "youtube haiku",
    "sketch comedy",
    "adult swim bump"
]

MUSIC_GENRES = [
    "Any",
    "Pop",
    "Rock",
    "Hip Hop",
    "Country",
    "Electronic",
    "Jazz",
    "Indie",
    "Metal",
    "R&B",
]

@dataclass
class PlaybackItem:
    title: str
    media_url: str
    start_seconds: int = 0
    duration_seconds: Optional[int] = None
    source_label: str = ""
    is_youtube: bool = False


class SourceResolver:
    def __init__(self, vlc_instance: vlc.Instance) -> None:
        self.vlc_instance = vlc_instance
        self.media_probe_lock = threading.Lock()

    def build_item(
        self,
        bucket: str,
        mode: str,
        value: str,
        clip_seconds: Optional[int],
        lucky_query: str,
    ) -> PlaybackItem:
        if bucket == "music":
            if mode == "folder":
                return self._random_local_segment(value, duration=clip_seconds)
            if mode == "playlist":
                return self._random_playlist_segment(value, duration=clip_seconds)
            return self._random_youtube_segment(duration=clip_seconds, lucky_query=lucky_query)

        if mode == "folder":
            return self._random_local_segment(value, duration=clip_seconds)
        if mode == "playlist":
            return self._random_playlist_video(value, duration=clip_seconds)
        return self._random_youtube_segment(duration=clip_seconds, lucky_query=lucky_query)

    def _random_local_segment(self, folder: str, duration: Optional[int]) -> PlaybackItem:
        folder_path = Path(folder).expanduser()
        files = [path for path in folder_path.rglob("*") if path.suffix.lower() in VIDEO_EXTENSIONS]
        if not files:
            raise ValueError(f"No supported video files were found in {folder_path}.")

        selected = random.choice(files)
        total_seconds = self._probe_duration_seconds(str(selected))
        start_seconds = 0
        if duration and total_seconds > duration + 1:
            start_seconds = random.randint(0, max(0, total_seconds - duration))

        return PlaybackItem(
            title=selected.name,
            media_url=str(selected),
            start_seconds=start_seconds,
            duration_seconds=duration,
            source_label=f"Local file: {selected.name}",
        )

    def _random_playlist_segment(self, playlist_url: str, duration: int) -> PlaybackItem:
        entry = self._random_playlist_entry(playlist_url)
        return self._youtube_item_from_url(self._entry_to_url(entry), duration=duration)

    def _random_playlist_video(self, playlist_url: str, duration: Optional[int]) -> PlaybackItem:
        entry = self._random_playlist_entry(playlist_url)
        return self._youtube_item_from_url(self._entry_to_url(entry), duration=duration)

    def _random_youtube_segment(self, duration: Optional[int], lucky_query: str) -> PlaybackItem:
        query = lucky_query.strip() or random.choice(RANDOM_VIDEO_TERMS)
        sample_size = 25 if "music" in query.lower() else 40
        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            "extract_flat": "in_playlist",
        }
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(f"ytsearch{sample_size}:{query}", download=False)

        entries = [entry for entry in (info.get("entries") or []) if entry and entry.get("url")]
        if not entries:
            raise ValueError("YouTube search did not return any playable videos.")

        entry = random.choice(entries)
        return self._youtube_item_from_url(self._entry_to_url(entry), duration=duration)

    def _random_playlist_entry(self, playlist_url: str) -> dict:
        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            "extract_flat": "in_playlist",
        }
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(playlist_url, download=False)

        entries = [entry for entry in (info.get("entries") or []) if entry and entry.get("url")]
        if not entries:
            raise ValueError("The playlist did not contain any playable videos.")
        return random.choice(entries)

    def _entry_to_url(self, entry: dict) -> str:
        webpage_url = entry.get("webpage_url")
        if webpage_url:
            return webpage_url

        raw_url = entry.get("url")
        if not raw_url:
            raise ValueError("Playlist entry did not include a usable URL.")
        if raw_url.startswith("http://") or raw_url.startswith("https://"):
            return raw_url

        extractor = (entry.get("ie_key") or entry.get("extractor_key") or "").lower()
        if "youtube" in extractor:
            return f"https://www.youtube.com/watch?v={raw_url}"
        return raw_url

    def _youtube_item_from_url(self, url: str, duration: Optional[int]) -> PlaybackItem:
        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            "noplaylist": True,
            "format": (
                "best[acodec!=none][vcodec!=none][ext=mp4]/"
                "best[acodec!=none][vcodec!=none]/best"
            ),
        }
        with YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

        media_url = info.get("url")
        if not media_url:
            raise ValueError(f"Could not resolve a playable stream for {url}.")

        total_seconds = int(info.get("duration") or 0)
        start_seconds = 0
        if duration and total_seconds > duration + 1:
            start_seconds = random.randint(0, max(0, total_seconds - duration))

        title = info.get("title") or "YouTube video"
        return PlaybackItem(
            title=title,
            media_url=media_url,
            start_seconds=start_seconds,
            duration_seconds=duration,
            source_label=info.get("webpage_url", url),
            is_youtube=True,
        )

    def _probe_duration_seconds(self, media_path: str) -> int:
        with self.media_probe_lock:
            media = self.vlc_instance.media_new(media_path)
            media.parse_with_options(vlc.MediaParseFlag.local, 3000)
            duration_ms = media.get_duration()
        if duration_ms and duration_ms > 0:
            return duration_ms // 1000
        return 0


class PowerHourApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Infinite Power Hour")
        self.root.geometry("1200x760")
        self.root.minsize(960, 640)
        self.icon_image: Optional[tk.PhotoImage] = None

        self.instance = vlc.Instance("--quiet")
        self.player = self.instance.media_player_new()
        self.events = self.player.event_manager()
        self.events.event_attach(vlc.EventType.MediaPlayerEndReached, self._on_media_end)

        self.executor = ThreadPoolExecutor(max_workers=2)
        self.resolver = SourceResolver(self.instance)

        self.running = False
        self.paused = False
        self.fullscreen = False
        self.current_stage = "music"
        self.session_id = 0
        self.pending_after_id: Optional[str] = None
        self.pending_play_request: Optional[tuple[str, int]] = None
        self.future_cache: dict[str, Future] = {}
        self.stage_deadline_monotonic: Optional[float] = None
        self.remaining_stage_ms: Optional[int] = None
        self.session_timer_after_id: Optional[str] = None
        self.session_deadline_monotonic: Optional[float] = None
        self.remaining_session_ms: Optional[int] = None
        self.fullscreen_window: Optional[tk.Toplevel] = None
        self.fullscreen_video_frame: Optional[tk.Frame] = None

        self.music_mode = tk.StringVar(value="lucky")
        self.music_folder = tk.StringVar()
        self.music_playlist = tk.StringVar()
        self.transition_mode = tk.StringVar(value="lucky")
        self.transition_folder = tk.StringVar()
        self.transition_playlist = tk.StringVar()
        self.music_clip_seconds = tk.IntVar(value=50)
        self.transition_clip_seconds = tk.IntVar(value=10)
        self.music_full_video = tk.BooleanVar(value=False)
        self.transition_full_video = tk.BooleanVar(value=False)
        self.session_minutes = tk.IntVar(value=60)
        self.music_genre_vars = {genre: tk.BooleanVar(value=False) for genre in MUSIC_GENRES if genre != "Any"}
        self.music_custom_search = tk.StringVar()
        self.transition_custom_search = tk.StringVar(value="\n".join(RANDOM_VIDEO_TERMS))
        self.volume_var = tk.IntVar(value=80)
        self.pause_button_var = tk.StringVar(value="⏸")
        self.fullscreen_button_var = tk.StringVar(value="Full Screen")
        self.status_var = tk.StringVar(value="Open Options to choose sources, then press Start.")
        self.now_playing_var = tk.StringVar(value="Nothing playing yet.")
        self.video_title_var = tk.StringVar(value="")

        self._configure_styles()
        self._load_icon()
        self._build_ui()
        self.player.audio_set_volume(self.volume_var.get())
        self.root.after(250, self._bind_player_window)
        self.root.bind("<F11>", lambda _event: self.toggle_fullscreen())
        self.root.bind("<Escape>", lambda _event: self.exit_fullscreen())
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _preferred_font_family(self) -> str:
        families = set(tkfont.families())
        for candidate in (
            "SF Pro Text",
            "SF Pro Display",
            ".AppleSystemUIFont",
            "Helvetica Neue",
            "Segoe UI Variable",
            "Segoe UI",
        ):
            if candidate in families:
                return candidate
        return "TkDefaultFont"

    def _resource_path(self, filename: str) -> Path:
        if getattr(sys, "frozen", False):
            base_path = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
            return base_path / filename
        return Path(__file__).resolve().parent / filename

    def _configure_styles(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        font_family = self._preferred_font_family()
        self.root.configure(bg="#eef2f7")

        default_font = tkfont.nametofont("TkDefaultFont")
        default_font.configure(family=font_family, size=10)
        text_font = tkfont.nametofont("TkTextFont")
        text_font.configure(family=font_family, size=10)
        heading_font = tkfont.nametofont("TkHeadingFont")
        heading_font.configure(family=font_family, size=11, weight="bold")

        style.configure(".", background="#eef2f7", foreground="#1f2937")
        style.configure("TFrame", background="#eef2f7")
        style.configure("TLabel", background="#eef2f7", foreground="#1f2937")
        style.configure("TLabelframe", background="#f8fafc", bordercolor="#d6deea", relief="flat")
        style.configure("TLabelframe.Label", background="#f8fafc", foreground="#425466", font=(font_family, 10, "bold"))
        style.configure("TRadiobutton", background="#f8fafc", foreground="#1f2937")
        style.configure("TCheckbutton", background="#f8fafc", foreground="#1f2937")
        style.configure("TEntry", fieldbackground="#ffffff", bordercolor="#cfd8e3", lightcolor="#cfd8e3", darkcolor="#cfd8e3")
        style.configure("TCombobox", fieldbackground="#ffffff")
        style.configure("TScrollbar", troughcolor="#edf2f7", background="#c9d4e2")

        style.configure("PlayerShell.TFrame", background="#eef2f7")
        style.configure("PlayerBar.TFrame", background="#dfe7f1")
        style.configure("PlayerInfo.TFrame", background="#f8fbff")
        style.configure("PlayerInfo.TLabel", background="#f8fbff", foreground="#536174")
        style.configure("PlayerTitle.TLabel", background="#eef2f7", foreground="#1d2733", font=(font_family, 12, "bold"))
        style.configure(
            "PlayerButton.TButton",
            font=(font_family, 10, "bold"),
            padding=(12, 8),
            background="#ffffff",
            foreground="#1d2733",
            bordercolor="#d6deea",
            lightcolor="#ffffff",
            darkcolor="#d6deea",
        )
        style.map("PlayerButton.TButton", background=[("active", "#f8fbff")])
        style.configure(
            "UtilityButton.TButton",
            padding=(12, 8),
            background="#ffffff",
            foreground="#1d2733",
            bordercolor="#d6deea",
            lightcolor="#ffffff",
            darkcolor="#d6deea",
        )
        style.map("UtilityButton.TButton", background=[("active", "#f8fbff")])
        style.configure("VolumeLabel.TLabel", background="#dfe7f1", foreground="#536174", font=(font_family, 10))

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, style="PlayerShell.TFrame")
        outer.pack(fill="both", expand=True)
        outer.columnconfigure(0, weight=1)
        outer.rowconfigure(0, weight=1)
        outer.rowconfigure(1, weight=0)

        player_panel = ttk.Frame(outer, style="PlayerShell.TFrame")
        player_panel.grid(row=0, column=0, sticky="nsew")
        player_panel.columnconfigure(0, weight=1)

        self.video_container = ttk.Frame(player_panel, style="PlayerShell.TFrame")
        self.video_container.grid(row=0, column=0, sticky="nsew")
        self.video_container.columnconfigure(0, weight=1)
        self.video_container.rowconfigure(0, weight=1)
        self.video_container.bind("<Configure>", self._on_video_container_resize)

        self.video_frame = tk.Frame(
            self.video_container,
            bg="black",
            highlightthickness=1,
            highlightbackground="#d6deea",
            bd=0,
        )
        self.video_frame.grid(row=0, column=0, sticky="n")

        self.video_title_label = ttk.Label(
            player_panel,
            textvariable=self.video_title_var,
            font=("Segoe UI", 12, "bold"),
            anchor="center",
            justify="center",
            style="PlayerTitle.TLabel",
        )
        self.video_title_label.grid(row=1, column=0, sticky="ew", pady=(8, 4))

        info_row = ttk.Frame(player_panel, style="PlayerInfo.TFrame")
        info_row.grid(row=2, column=0, sticky="ew", pady=(4, 0))
        info_row.columnconfigure(0, weight=1)
        info_row.columnconfigure(1, weight=1)

        ttk.Label(
            info_row,
            textvariable=self.status_var,
            wraplength=540,
            justify="left",
            style="PlayerInfo.TLabel",
        ).grid(
            row=0, column=0, sticky="w", padx=12, pady=8
        )
        ttk.Label(
            info_row,
            textvariable=self.now_playing_var,
            wraplength=540,
            justify="left",
            font=("Segoe UI", 10, "bold"),
            style="PlayerInfo.TLabel",
        ).grid(row=0, column=1, sticky="e", padx=12, pady=8)

        transport_row = ttk.Frame(outer, style="PlayerBar.TFrame")
        transport_row.grid(row=1, column=0, sticky="ew")
        transport_row.columnconfigure(0, weight=1)

        all_controls = ttk.Frame(transport_row, style="PlayerBar.TFrame")
        all_controls.grid(row=0, column=0, pady=10)
        ttk.Button(all_controls, text="▶", command=self.start, width=4, style="PlayerButton.TButton").pack(side="left", padx=6)
        ttk.Button(
            all_controls,
            textvariable=self.pause_button_var,
            command=self.toggle_pause,
            width=4,
            style="PlayerButton.TButton",
        ).pack(
            side="left", padx=6
        )
        ttk.Button(all_controls, text="■", command=self.stop, width=4, style="PlayerButton.TButton").pack(side="left", padx=6)
        ttk.Button(all_controls, text="⏭", command=self.skip_current, width=4, style="PlayerButton.TButton").pack(side="left", padx=6)
        ttk.Button(all_controls, text="Options", command=self.open_options_dialog, style="UtilityButton.TButton").pack(side="left", padx=6)
        ttk.Button(
            all_controls,
            textvariable=self.fullscreen_button_var,
            command=self.toggle_fullscreen,
            style="UtilityButton.TButton",
        ).pack(side="left", padx=6)
        ttk.Button(all_controls, text="i", command=self.open_about_dialog, width=3, style="UtilityButton.TButton").pack(
            side="left", padx=6
        )
        ttk.Label(all_controls, text="🔊", style="VolumeLabel.TLabel").pack(side="left", padx=(16, 4))
        ttk.Scale(all_controls, from_=0, to=100, variable=self.volume_var, command=self._on_volume_change).pack(
            side="left", padx=(0, 8)
        )

        self._resize_video_frame()

    def _build_source_group(
        self,
        parent: ttk.Frame,
        label: str,
        mode_var: tk.StringVar,
        folder_var: tk.StringVar,
        playlist_var: tk.StringVar,
        lucky_text: str,
    ) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text=label, padding=10)

        ttk.Radiobutton(frame, text="Folder on this machine", value="folder", variable=mode_var).pack(
            anchor="w"
        )
        folder_row = ttk.Frame(frame)
        folder_row.pack(fill="x", pady=(4, 10))
        ttk.Entry(folder_row, textvariable=folder_var).pack(side="left", fill="x", expand=True)
        ttk.Button(folder_row, text="Browse", command=lambda: self._choose_folder(folder_var)).pack(
            side="left", padx=(8, 0)
        )

        ttk.Radiobutton(frame, text="YouTube playlist URL", value="playlist", variable=mode_var).pack(
            anchor="w"
        )
        ttk.Entry(frame, textvariable=playlist_var).pack(fill="x", pady=(4, 10))

        ttk.Radiobutton(frame, text=lucky_text, value="lucky", variable=mode_var).pack(anchor="w")
        return frame

    def _choose_folder(self, target_var: tk.StringVar) -> None:
        selected = filedialog.askdirectory()
        if selected:
            target_var.set(selected)

    def _bind_player_window(self) -> None:
        self.root.update_idletasks()
        self._set_player_target(self.video_frame)
        self._resize_video_frame()

    def _on_video_container_resize(self, _event) -> None:
        self._resize_video_frame()

    def _resize_video_frame(self) -> None:
        if self.fullscreen and self.fullscreen_video_frame is not None:
            screen_width = self.fullscreen_window.winfo_width() or self.root.winfo_screenwidth()
            screen_height = self.fullscreen_window.winfo_height() or self.root.winfo_screenheight()
            width = screen_width
            height = int(width * 9 / 16)
            if height > screen_height:
                height = screen_height
                width = int(height * 16 / 9)
            self.fullscreen_video_frame.configure(width=width, height=height)
            self.fullscreen_video_frame.place(relx=0.5, rely=0.5, anchor="center")
            return

        self.root.update_idletasks()
        container_width = self.video_container.winfo_width()
        if container_width <= 1:
            container_width = max(320, self.root.winfo_width() - 28)
        available_width = container_width
        target_height = max(180, int(available_width * 9 / 16))
        self.video_frame.configure(width=container_width, height=target_height)
        self.video_frame.grid_propagate(False)

    def _load_icon(self) -> None:
        icon_path = self._resource_path("img/beer_icon.png")
        if not icon_path.exists():
            return
        try:
            self.icon_image = tk.PhotoImage(file=str(icon_path))
            self.root.iconphoto(True, self.icon_image)
        except tk.TclError:
            self.icon_image = None

    def start(self) -> None:
        try:
            self._validate_inputs()
        except ValueError as exc:
            messagebox.showerror("Invalid configuration", str(exc))
            return

        self.stop(reset_status=False)
        self.running = True
        self.paused = False
        self.session_id += 1
        self.current_stage = "music"
        self.future_cache.clear()
        self.pause_button_var.set("⏸")
        self.status_var.set("Loading your first music clip...")
        self._start_session_timer()
        self._ensure_future("music", self.session_id)
        self._advance_to("music", self.session_id)

    def stop(self, reset_status: bool = True) -> None:
        self.running = False
        self.paused = False
        self.session_id += 1
        self.pending_play_request = None
        self.future_cache.clear()
        self.stage_deadline_monotonic = None
        self.remaining_stage_ms = None
        self.session_deadline_monotonic = None
        self.remaining_session_ms = None
        if self.pending_after_id:
            self.root.after_cancel(self.pending_after_id)
            self.pending_after_id = None
        if self.session_timer_after_id:
            self.root.after_cancel(self.session_timer_after_id)
            self.session_timer_after_id = None
        self.player.stop()
        self.pause_button_var.set("⏸")
        self.now_playing_var.set("Nothing playing yet.")
        self.video_title_var.set("")
        if reset_status:
            self.status_var.set("Playback stopped.")

    def toggle_pause(self) -> None:
        if not self.running:
            return
        if self.paused:
            self.paused = False
            self.player.pause()
            self.pause_button_var.set("⏸")
            if self.remaining_stage_ms is not None:
                self.stage_deadline_monotonic = time.monotonic() + (self.remaining_stage_ms / 1000)
                self.pending_after_id = self.root.after(
                    self.remaining_stage_ms,
                    lambda: self._finish_stage(self.current_stage, self.session_id),
                )
            if self.remaining_session_ms is not None:
                self.session_deadline_monotonic = time.monotonic() + (self.remaining_session_ms / 1000)
                self.session_timer_after_id = self.root.after(self.remaining_session_ms, self._handle_session_timeout)
            self.status_var.set("Playback resumed.")
            return

        self.paused = True
        self.player.pause()
        self.pause_button_var.set("▶")
        if self.pending_after_id:
            self.root.after_cancel(self.pending_after_id)
            self.pending_after_id = None
        if self.session_timer_after_id:
            self.root.after_cancel(self.session_timer_after_id)
            self.session_timer_after_id = None
        if self.stage_deadline_monotonic is not None:
            remaining = max(0, int((self.stage_deadline_monotonic - time.monotonic()) * 1000))
            self.remaining_stage_ms = remaining
        if self.session_deadline_monotonic is not None:
            self.remaining_session_ms = max(0, int((self.session_deadline_monotonic - time.monotonic()) * 1000))
        self.stage_deadline_monotonic = None
        self.session_deadline_monotonic = None
        self.status_var.set("Playback paused.")

    def skip_current(self) -> None:
        if not self.running:
            return
        if self.pending_after_id:
            self.root.after_cancel(self.pending_after_id)
            self.pending_after_id = None
        self.stage_deadline_monotonic = None
        self.remaining_stage_ms = None
        self.player.stop()
        next_stage = "transition" if self.current_stage == "music" else "music"
        self.current_stage = next_stage
        self.status_var.set(f"Skipped to next {next_stage} clip.")
        self._advance_to(next_stage, self.session_id)

    def toggle_fullscreen(self) -> None:
        if self.fullscreen:
            self.exit_fullscreen()
            return

        self.fullscreen = True
        self.fullscreen_window = tk.Toplevel(self.root)
        self.fullscreen_window.configure(bg="black")
        self.fullscreen_window.attributes("-fullscreen", True)
        self.fullscreen_window.bind("<Escape>", lambda _event: self.exit_fullscreen())
        self.fullscreen_window.bind("<F11>", lambda _event: self.exit_fullscreen())
        self.fullscreen_window.protocol("WM_DELETE_WINDOW", self.exit_fullscreen)
        self.fullscreen_video_frame = tk.Frame(self.fullscreen_window, bg="black", highlightthickness=0)
        self.fullscreen_video_frame.place(relx=0.5, rely=0.5, anchor="center")
        self._set_player_target(self.fullscreen_video_frame)
        self.fullscreen_button_var.set("Exit Full Screen")
        self.root.after(100, self._resize_video_frame)

    def exit_fullscreen(self) -> None:
        if not self.fullscreen:
            return
        self.fullscreen = False
        if self.fullscreen_window is not None:
            self.fullscreen_window.destroy()
        self.fullscreen_window = None
        self.fullscreen_video_frame = None
        self._set_player_target(self.video_frame)
        self.fullscreen_button_var.set("Full Screen")
        self.root.after(100, self._resize_video_frame)

    def open_options_dialog(self) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.title("Options")
        dialog.geometry("980x680")
        dialog.minsize(820, 560)
        dialog.resizable(True, True)
        dialog.transient(self.root)
        dialog.grab_set()

        container = ttk.Frame(dialog)
        container.pack(fill="both", expand=True)
        container.columnconfigure(0, weight=1)
        container.rowconfigure(0, weight=1)

        canvas = tk.Canvas(container, highlightthickness=0)
        canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        canvas.configure(yscrollcommand=scrollbar.set)

        body = ttk.Frame(canvas, padding=(14, 8, 14, 8))
        body_window = canvas.create_window((0, 0), window=body, anchor="nw")

        def _sync_scrollregion(_event) -> None:
            bbox = canvas.bbox("all")
            if bbox:
                canvas.configure(scrollregion=bbox)

        def _sync_body_width(event) -> None:
            canvas.itemconfigure(body_window, width=event.width)

        def _on_mousewheel(event) -> None:
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        def _bind_scroll(_event) -> None:
            canvas.bind_all("<MouseWheel>", _on_mousewheel)

        def _unbind_scroll(_event) -> None:
            canvas.unbind_all("<MouseWheel>")

        body.bind("<Configure>", _sync_scrollregion)
        canvas.bind("<Configure>", _sync_body_width)
        canvas.bind("<Enter>", _bind_scroll)
        canvas.bind("<Leave>", _unbind_scroll)

        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)

        self._build_source_group(
            parent=body,
            label="Music Source",
            mode_var=self.music_mode,
            folder_var=self.music_folder,
            playlist_var=self.music_playlist,
            lucky_text="I'm feeling lucky",
        ).grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 10))

        self._build_source_group(
            parent=body,
            label="Transition Source",
            mode_var=self.transition_mode,
            folder_var=self.transition_folder,
            playlist_var=self.transition_playlist,
            lucky_text="I'm feeling lucky",
        ).grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 10))

        self._build_search_controls(
            parent=body,
            row=1,
            column=0,
            title="Music Lucky Search Terms",
            preset_label="Genres",
            option_vars=self.music_genre_vars,
            custom_var=self.music_custom_search,
        )
        self._build_search_controls(
            parent=body,
            row=1,
            column=1,
            title="Transition Lucky Search Terms",
            preset_label=None,
            option_vars=None,
            custom_var=self.transition_custom_search,
        )

        self._build_duration_controls(
            body,
            row=2,
            column=0,
            columnspan=1,
            title="Music clip length",
            seconds_var=self.music_clip_seconds,
            full_var=self.music_full_video,
        )
        self._build_duration_controls(
            body,
            row=2,
            column=1,
            columnspan=1,
            title="Transition clip length",
            seconds_var=self.transition_clip_seconds,
            full_var=self.transition_full_video,
        )

        self._build_timer_controls(body, row=3, column=0, columnspan=2)

        ttk.Label(
            body,
            text="Use 1-36000 seconds, or enable full-video playback. Enter one lucky-search term per line.",
            justify="left",
        ).grid(row=4, column=0, columnspan=2, sticky="w", pady=(2, 12))

        actions = ttk.Frame(body)
        actions.grid(row=5, column=0, columnspan=2, sticky="e")
        ttk.Button(actions, text="Close", command=dialog.destroy).pack(side="left")
        canvas.update_idletasks()
        canvas.yview_moveto(0)

    def _build_search_controls(
        self,
        parent: ttk.Frame,
        row: int,
        column: int,
        title: str,
        preset_label: Optional[str],
        option_vars: Optional[dict[str, tk.BooleanVar]],
        custom_var: tk.StringVar,
    ) -> None:
        frame = ttk.LabelFrame(parent, text=title, padding=10)
        frame.grid(row=row, column=column, sticky="nsew", padx=(0, 8) if column == 0 else (8, 0), pady=(0, 10))
        frame.columnconfigure(0, weight=1)
        frame.columnconfigure(1, weight=1)

        custom_row = 0
        if preset_label and option_vars:
            ttk.Label(frame, text=preset_label).grid(row=0, column=0, columnspan=2, sticky="w")
            for index, (label, variable) in enumerate(option_vars.items()):
                ttk.Checkbutton(frame, text=label, variable=variable).grid(
                    row=1 + (index // 2),
                    column=index % 2,
                    sticky="w",
                    padx=(0, 10),
                    pady=(6 if index < 2 else 2, 0),
                )
            custom_row = 1 + ((len(option_vars) + 1) // 2)

        text_widget = tk.Text(frame, height=7, wrap="word", font=("Segoe UI", 10))
        text_widget.grid(
            row=custom_row,
            column=0,
            columnspan=2,
            sticky="nsew",
            pady=(10, 0),
        )
        text_widget.insert("1.0", custom_var.get())
        frame.rowconfigure(custom_row, weight=1)
        text_widget.bind(
            "<KeyRelease>",
            lambda _event, target=custom_var, widget=text_widget: target.set(widget.get("1.0", "end-1c")),
        )

    def _build_duration_controls(
        self,
        parent: ttk.Frame,
        row: int,
        column: int,
        columnspan: int,
        title: str,
        seconds_var: tk.IntVar,
        full_var: tk.BooleanVar,
    ) -> None:
        frame = ttk.LabelFrame(parent, text=title, padding=10)
        frame.grid(
            row=row,
            column=column,
            columnspan=columnspan,
            sticky="ew",
            pady=(0, 10),
            padx=(0, 8) if column == 0 and columnspan == 1 else (8, 0) if column == 1 else 0,
        )
        frame.columnconfigure(1, weight=1)

        ttk.Label(frame, text="Seconds").grid(row=0, column=0, sticky="w", padx=(0, 10))
        spinbox = ttk.Spinbox(frame, from_=1, to=36000, textvariable=seconds_var, width=8)
        spinbox.grid(row=0, column=1, sticky="w")
        ttk.Checkbutton(
            frame,
            text="Play full video",
            variable=full_var,
            command=lambda: self._toggle_spinbox_state(spinbox, full_var),
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self._toggle_spinbox_state(spinbox, full_var)

    def _build_timer_controls(self, parent: ttk.Frame, row: int, column: int, columnspan: int) -> None:
        frame = ttk.LabelFrame(parent, text="Session Timer", padding=10)
        frame.grid(
            row=row,
            column=column,
            columnspan=columnspan,
            sticky="ew",
            pady=(0, 8),
        )
        ttk.Label(frame, text="Stop playback after").grid(row=0, column=0, sticky="w", padx=(0, 10))
        ttk.Spinbox(frame, from_=0, to=1440, textvariable=self.session_minutes, width=8).grid(
            row=0, column=1, sticky="w"
        )
        ttk.Label(frame, text="minute(s). Use 0 to disable the timer.").grid(
            row=0, column=2, sticky="w", padx=(10, 0)
        )

    def open_about_dialog(self) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.title("About Infinite Power Hour")
        dialog.geometry("720x420")
        dialog.minsize(620, 340)
        dialog.transient(self.root)
        dialog.configure(bg="#f5f5f5")

        body = tk.Frame(dialog, bg="#f5f5f5", padx=14, pady=14)
        body.pack(fill="both", expand=True)
        body.grid_columnconfigure(0, weight=1)
        body.grid_rowconfigure(0, weight=1)

        about_text = (
            "Infinite Power Hour\n"
            "Built with Python and Tkinter.\n\n"
            "Included software and licenses:\n"
            "- Python: PSF License.\n"
            "- Tkinter / Tcl-Tk: Tcl/Tk license.\n"
            "- VLC media player runtime by VideoLAN: GPL-2.0-or-later.\n"
            "- python-vlc bindings by Olivier Aubert and contributors: LGPL-2.1-or-later.\n"
            "- yt-dlp by contributors: The Unlicense.\n\n"
            "This app also uses an AI generated beer icon asset created for this project."
        )

        about_box = tk.Text(
            body,
            wrap="word",
            font=("Segoe UI", 10),
            relief="flat",
            bg="#f5f5f5",
            highlightthickness=0,
            borderwidth=0,
        )
        about_box.grid(row=0, column=0, sticky="nsew")
        about_box.insert("1.0", about_text)
        about_box.configure(state="disabled")

        actions = tk.Frame(body, bg="#f5f5f5")
        actions.grid(row=1, column=0, sticky="e", pady=(12, 0))
        ttk.Button(actions, text="Close", command=dialog.destroy).pack(side="left")

    def _toggle_spinbox_state(self, spinbox: ttk.Spinbox, full_var: tk.BooleanVar) -> None:
        spinbox.state(["disabled"] if full_var.get() else ["!disabled"])

    def _on_volume_change(self, _value: str) -> None:
        self.player.audio_set_volume(int(float(self.volume_var.get())))

    def _current_clip_seconds(self, stage: str) -> Optional[int]:
        if stage == "music":
            return None if self.music_full_video.get() else max(1, int(self.music_clip_seconds.get()))
        return None if self.transition_full_video.get() else max(1, int(self.transition_clip_seconds.get()))

    def _current_lucky_query(self, stage: str) -> str:
        if stage == "music":
            custom_terms = self._parse_custom_terms(self.music_custom_search.get())
            if custom_terms:
                return random.choice(custom_terms)
            selected_genres = [genre for genre, selected in self.music_genre_vars.items() if selected.get()]
            if selected_genres:
                return f"{random.choice(selected_genres)} music video"
            return random.choice(MUSIC_SEARCH_TERMS)

        custom_terms = self._parse_custom_terms(self.transition_custom_search.get())
        if custom_terms:
            return random.choice(custom_terms)
        return ""

    def _parse_custom_terms(self, raw_value: str) -> list[str]:
        return [term.strip() for term in raw_value.splitlines() if term.strip()]

    def _set_player_target(self, frame: tk.Frame) -> None:
        self.root.update_idletasks()
        self.player.set_hwnd(frame.winfo_id())

    def _validate_inputs(self) -> None:
        for label, seconds_var, full_var in (
            ("Music", self.music_clip_seconds, self.music_full_video),
            ("Transitions", self.transition_clip_seconds, self.transition_full_video),
        ):
            if not full_var.get() and int(seconds_var.get()) < 1:
                raise ValueError(f"{label} clip length must be at least 1 second.")
        if int(self.session_minutes.get()) < 0:
            raise ValueError("Session timer minutes cannot be negative.")
        if self.transition_mode.get() == "lucky" and not self._parse_custom_terms(self.transition_custom_search.get()):
            raise ValueError("Transitions lucky mode needs at least one custom search term.")
        for label, mode_var, value_var in (
            ("Music", self.music_mode, self.music_folder if self.music_mode.get() == "folder" else self.music_playlist),
            (
                "Transitions",
                self.transition_mode,
                self.transition_folder if self.transition_mode.get() == "folder" else self.transition_playlist,
            ),
        ):
            mode = mode_var.get()
            value = value_var.get().strip()
            if mode in {"folder", "playlist"} and not value:
                raise ValueError(f"{label} needs a folder path or playlist URL.")
            if mode == "folder" and not Path(value).expanduser().exists():
                raise ValueError(f"{label} folder does not exist: {value}")

    def _advance_to(self, stage: str, session_id: int) -> None:
        if not self.running or self.paused or session_id != self.session_id:
            return

        future = self._ensure_future(stage, session_id)
        if future.done():
            try:
                item = future.result()
            except Exception as exc:  # noqa: BLE001
                self._handle_error(exc)
                return
            self.future_cache.pop(stage, None)
            self._play_item(item, stage, session_id)
            return

        self.pending_play_request = (stage, session_id)
        self.status_var.set(f"Loading {stage} source...")
        future.add_done_callback(lambda done: self.root.after(0, self._complete_pending_play, stage, session_id, done))

    def _complete_pending_play(self, stage: str, session_id: int, future: Future) -> None:
        if not self.running or self.paused or session_id != self.session_id:
            return
        if self.pending_play_request != (stage, session_id):
            return
        try:
            item = future.result()
        except Exception as exc:  # noqa: BLE001
            self._handle_error(exc)
            return

        self.future_cache.pop(stage, None)
        self.pending_play_request = None
        self._play_item(item, stage, session_id)

    def _ensure_future(self, stage: str, session_id: int) -> Future:
        cached = self.future_cache.get(stage)
        if cached and not cached.cancelled():
            return cached

        mode = self.music_mode.get() if stage == "music" else self.transition_mode.get()
        clip_seconds = self._current_clip_seconds(stage)
        lucky_query = self._current_lucky_query(stage)
        if stage == "music":
            value = (self.music_folder.get() if mode == "folder" else self.music_playlist.get()).strip()
        else:
            value = (
                self.transition_folder.get() if mode == "folder" else self.transition_playlist.get()
            ).strip()
        future = self.executor.submit(self.resolver.build_item, stage, mode, value, clip_seconds, lucky_query)
        self.future_cache[stage] = future
        return future

    def _start_session_timer(self) -> None:
        if self.session_timer_after_id:
            self.root.after_cancel(self.session_timer_after_id)
            self.session_timer_after_id = None
        minutes = int(self.session_minutes.get())
        if minutes <= 0:
            self.session_deadline_monotonic = None
            self.remaining_session_ms = None
            return
        total_ms = minutes * 60 * 1000
        self.remaining_session_ms = total_ms
        self.session_deadline_monotonic = time.monotonic() + (total_ms / 1000)
        self.session_timer_after_id = self.root.after(total_ms, self._handle_session_timeout)

    def _handle_session_timeout(self) -> None:
        if not self.running:
            return
        self.session_timer_after_id = None
        self.stop(reset_status=False)
        self.status_var.set("Session timer elapsed. Playback stopped.")

    def _play_item(self, item: PlaybackItem, stage: str, session_id: int) -> None:
        if not self.running or self.paused or session_id != self.session_id:
            return

        self.current_stage = stage
        self.remaining_stage_ms = item.duration_seconds * 1000 if item.duration_seconds else None
        self.stage_deadline_monotonic = None
        if self.pending_after_id:
            self.root.after_cancel(self.pending_after_id)
            self.pending_after_id = None

        media = self.instance.media_new(item.media_url)
        self.player.set_media(media)
        self.player.play()

        label = "Music clip" if stage == "music" else "Transition"
        self.now_playing_var.set(f"{label}: {item.title}")
        self.status_var.set(item.source_label)
        self.video_title_var.set(item.title if item.is_youtube else "")
        self.root.after(0, self._resize_video_frame)

        if item.start_seconds:
            self.root.after(1200, lambda: self._seek_if_current(item.start_seconds, session_id))

        next_stage = "transition" if stage == "music" else "music"
        self._ensure_future(next_stage, session_id)

        if item.duration_seconds:
            total_ms = (item.duration_seconds * 1000) + (1200 if item.start_seconds else 0)
            self.remaining_stage_ms = total_ms
            self.stage_deadline_monotonic = time.monotonic() + (total_ms / 1000)
            self.pending_after_id = self.root.after(total_ms, lambda: self._finish_stage(stage, session_id))

    def _seek_if_current(self, seconds: int, session_id: int) -> None:
        if not self.running or session_id != self.session_id:
            return
        self.player.set_time(seconds * 1000)

    def _finish_stage(self, stage: str, session_id: int) -> None:
        if not self.running or self.paused or session_id != self.session_id:
            return
        self.player.stop()
        self.pending_after_id = None
        self.stage_deadline_monotonic = None
        self.remaining_stage_ms = None
        next_stage = "transition" if stage == "music" else "music"
        self.current_stage = next_stage
        self._advance_to(next_stage, session_id)

    def _on_media_end(self, _event) -> None:
        self.root.after(0, self._handle_media_end)

    def _handle_media_end(self) -> None:
        if not self.running or self.paused:
            return
        if self.pending_after_id:
            return
        current_session = self.session_id
        next_stage = "transition" if self.current_stage == "music" else "music"
        self.current_stage = next_stage
        self._advance_to(next_stage, current_session)

    def _handle_error(self, exc: Exception) -> None:
        self.stop(reset_status=False)
        self.status_var.set(f"Playback error: {exc}")
        messagebox.showerror("Playback error", str(exc))

    def _on_close(self) -> None:
        self.stop()
        self.executor.shutdown(wait=False, cancel_futures=True)
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    ttk.Style().theme_use("clam")
    app = PowerHourApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
