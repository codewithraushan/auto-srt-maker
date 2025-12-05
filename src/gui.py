import threading
import sys
import os
import time
import tempfile
import shutil
import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from pathlib import Path


class GuiApp:
    """Single-input GUI for generating SRT from audio/video.

    Features:
    - Select one input file (audio or video)
    - Optional output path (if omitted, a temp SRT is created)
    - Choose Whisper model and optional language
    - Determinate progress bar with percent and ETA
    - Captions preview area
    - Manual "Save As" to persist the generated SRT
    """

    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Auto SRT Maker")
        root.geometry("900x640")
        root.minsize(720, 480)

        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        frame = ttk.Frame(root, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        # File selectors
        self.input_var = tk.StringVar()
        self._last_temp_srt = None

        row = 0
        ttk.Label(frame, text="Input File (audio or video):").grid(
            column=0, row=row, sticky=tk.W
        )
        # keep references to entries so we can optionally register DND targets
        self.input_entry = ttk.Entry(frame, textvariable=self.input_var, width=72)
        self.input_entry.grid(column=1, row=row, sticky=tk.W)
        # try to enable drag-and-drop if tkinterdnd2 is available
        try:
            from tkinterdnd2 import DND_FILES

            self._dnd_available = True
            # register the entry as a drop target
            try:
                self.input_entry.drop_target_register(DND_FILES)
                self.input_entry.dnd_bind("<<Drop>>", self._on_drop)
            except Exception:
                # some builds expose dnd via root.tk; attempt a generic bind fallback
                try:
                    self.input_entry.dnd_bind("<<Drop>>", self._on_drop)
                except Exception:
                    self._dnd_available = False
        except Exception:
            self._dnd_available = False
        ttk.Button(frame, text="Browse", command=self.browse_input).grid(
            column=2, row=row, padx=6
        )

        # (removed explicit output path UI — SRT is generated to a temporary file and
        # saved only when the user clicks Save)

        # Options
        row += 1
        ttk.Label(frame, text="Model:").grid(
            column=0, row=row, sticky=tk.W, pady=(8, 2)
        )
        self.model_var = tk.StringVar(value="small")
        ttk.Combobox(
            frame,
            values=["tiny", "base", "small", "medium", "large"],
            textvariable=self.model_var,
            state="readonly",
            width=14,
        ).grid(column=1, row=row, sticky=tk.W, pady=(8, 2))

        # Put language on its own row to avoid layout overlap
        row += 1
        ttk.Label(frame, text="Language (optional):").grid(
            column=0, row=row, sticky=tk.W, pady=(6, 0)
        )
        self.language_var = tk.StringVar(value="")
        ttk.Entry(frame, textvariable=self.language_var, width=12).grid(
            column=1, row=row, sticky=tk.W, pady=(6, 0)
        )

        # Caption presets and split options (max chars/words/durations)
        # Try to import caption presets from config; fall back to sensible defaults
        try:
            from config.caption_options import CaptionPresets, CaptionConfig

            _CAPTION_PRESETS = CaptionPresets
            _CAPTION_CONFIG_CLASS = CaptionConfig
        except Exception:
            _CAPTION_PRESETS = None
            _CAPTION_CONFIG_CLASS = None

        # expose to instance methods
        self._CAPTION_PRESETS = _CAPTION_PRESETS
        self._CAPTION_CONFIG_CLASS = _CAPTION_CONFIG_CLASS

        row += 1
        ttk.Label(frame, text="Caption Preset:").grid(
            column=0, row=row, sticky=tk.W, pady=(6, 0)
        )
        self.preset_var = tk.StringVar(value="INSTAGRAM")
        preset_values = ["INSTAGRAM", "EDUCATIONAL", "CONVERSATIONAL"]
        self.preset_cb = ttk.Combobox(
            frame,
            values=preset_values,
            textvariable=self.preset_var,
            state="readonly",
            width=18,
        )
        self.preset_cb.grid(column=1, row=row, sticky=tk.W, pady=(6, 0))
        try:
            self.preset_cb.bind("<<ComboboxSelected>>", self._on_preset_change)
        except Exception:
            pass

        # numeric override fields
        # get defaults from preset if available
        try:
            if _CAPTION_PRESETS:
                _def = _CAPTION_PRESETS.INSTAGRAM
                default_max_chars = str(_def.max_chars)
                default_max_words = str(_def.max_words)
                default_max_duration = str(_def.max_duration)
                default_min_duration = str(_def.min_duration)
            else:
                default_max_chars = "22"
                default_max_words = "4"
                default_max_duration = "1.8"
                default_min_duration = "0.5"
        except Exception:
            default_max_chars = "22"
            default_max_words = "4"
            default_max_duration = "1.8"
            default_min_duration = "0.5"

        row += 1
        ttk.Label(frame, text="Max chars:").grid(
            column=0, row=row, sticky=tk.W, pady=(6, 0)
        )
        self.max_chars_var = tk.StringVar(value=default_max_chars)
        ttk.Entry(frame, textvariable=self.max_chars_var, width=8).grid(
            column=1, row=row, sticky=tk.W, pady=(6, 0)
        )

        ttk.Label(frame, text="Max words:").grid(
            column=2, row=row, sticky=tk.W, pady=(6, 0)
        )
        self.max_words_var = tk.StringVar(value=default_max_words)
        ttk.Entry(frame, textvariable=self.max_words_var, width=8).grid(
            column=3, row=row, sticky=tk.W, pady=(6, 0)
        )

        row += 1
        ttk.Label(frame, text="Max duration (s):").grid(
            column=0, row=row, sticky=tk.W, pady=(6, 0)
        )
        self.max_duration_var = tk.StringVar(value=default_max_duration)
        ttk.Entry(frame, textvariable=self.max_duration_var, width=8).grid(
            column=1, row=row, sticky=tk.W, pady=(6, 0)
        )

        ttk.Label(frame, text="Min duration (s):").grid(
            column=2, row=row, sticky=tk.W, pady=(6, 0)
        )
        self.min_duration_var = tk.StringVar(value=default_min_duration)
        ttk.Entry(frame, textvariable=self.min_duration_var, width=8).grid(
            column=3, row=row, sticky=tk.W, pady=(6, 0)
        )

        # Generate button, Cancel button and progress
        row += 1
        self.cancel_btn = ttk.Button(
            frame, text="Cancel", command=self.cancel_generation, state=tk.DISABLED
        )
        self.cancel_btn.grid(column=1, row=row, padx=6, pady=(8, 2))
        # hide Cancel initially; show only when generation starts
        try:
            self.cancel_btn.grid_remove()
        except Exception:
            pass

        self.generate_btn = ttk.Button(
            frame, text="Generate SRT", command=self.on_generate
        )
        self.generate_btn.grid(column=2, row=row, padx=6, pady=(8, 2))

        row += 1
        self.progress_frame = ttk.Frame(frame)
        self.progress_frame.grid(
            column=0, row=row, columnspan=3, sticky=(tk.W + tk.E), pady=(6, 8)
        )
        self.progress = ttk.Progressbar(
            self.progress_frame, mode="determinate", maximum=100
        )
        self.progress.pack(fill=tk.X, expand=True, side=tk.LEFT)
        self.percent_label = ttk.Label(self.progress_frame, text="0%", width=8)
        self.percent_label.pack(side=tk.RIGHT, padx=(8, 0))

        row += 1
        # ETA label remains hidden until generation starts; will show remaining time like "02:30 left"
        self.eta_label = ttk.Label(frame, text="--:--")
        self.eta_label.grid(column=0, row=row, columnspan=3, sticky=tk.W)
        self.progress_frame.grid_remove()
        self.eta_label.grid_remove()

        # Captions preview
        row += 1
        self.captions_label = ttk.Label(frame, text="Captions Preview:")
        self.captions_label.grid(column=0, row=row, sticky=tk.W)
        row += 1
        self.captions_text = tk.Text(frame, height=20, wrap=tk.WORD)
        self.captions_text.grid(
            column=0, row=row, columnspan=3, sticky=(tk.N + tk.S + tk.E + tk.W)
        )
        # hide captions until generation completes
        self.captions_text.grid_remove()
        self.captions_label.grid_remove()

        # Save button
        row += 1
        self.save_btn = ttk.Button(
            frame, text="Save SRT As...", command=self.save_as, state=tk.DISABLED
        )
        self.save_btn.grid(column=2, row=row, padx=6, pady=(8, 2))
        # hide Save until generation completes
        try:
            self.save_btn.grid_remove()
        except Exception:
            pass

        # make grid expand
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(row - 1, weight=1)

        # set up original stdout/stderr references (we won't redirect to GUI)
        self.orig_stdout = sys.stdout
        self.orig_stderr = sys.stderr

        # internal state for ETA calculation
        self._last_progress_time = None
        self._last_progress_value = 0.0

    def browse_input(self):
        try:
            path = filedialog.askopenfilename(
                parent=self.root,
                filetypes=[
                    ("Video files", ("*.mp4", "*.mkv", "*.mov", "*.avi")),
                    ("Audio files", ("*.wav", "*.mp3", "*.m4a", "*.flac")),
                    ("All files", ("*",)),
                ],
            )
            if path:
                self.input_var.set(path)
                # remember last input for save-as suggestion
                try:
                    self._last_input = path
                except Exception:
                    pass
        except Exception as e:
            try:
                messagebox.showerror("File selection error", str(e))
            except Exception:
                pass
            # no GUI logs shown per user preference
            print(f"browse_input error: {e}")

    def _on_preset_change(self, event=None):
        # update numeric fields when user chooses a preset
        try:
            name = (self.preset_var.get() or "").upper()
            if not self._CAPTION_PRESETS:
                return
            preset = getattr(self._CAPTION_PRESETS, name, None)
            if not preset:
                return
            # preset has attributes: max_chars, max_words, max_duration, min_duration
            try:
                self.max_chars_var.set(str(preset.max_chars))
                self.max_words_var.set(str(preset.max_words))
                self.max_duration_var.set(str(preset.max_duration))
                self.min_duration_var.set(str(preset.min_duration))
            except Exception:
                pass
        except Exception:
            pass

    def browse_output(self):
        try:
            # kept for backward-compat but not used by UI — let user save via Save button
            path = filedialog.asksaveasfilename(
                parent=self.root,
                defaultextension=".srt",
                filetypes=[("SRT file", ("*.srt",))],
            )
            if path:
                # no output_var in UI; copy from temp if available
                if (
                    hasattr(self, "_last_temp_srt")
                    and self._last_temp_srt
                    and Path(self._last_temp_srt).exists()
                ):
                    shutil.copyfile(self._last_temp_srt, path)
                else:
                    # if no temp, just create an empty file
                    with open(path, "w", encoding="utf-8") as fh:
                        fh.write("")
        except Exception as e:
            try:
                messagebox.showerror("File selection error", str(e))
            except Exception:
                pass
            print(f"browse_output error: {e}")

    def write_log(self, message: str):
        # No GUI-visible logs per user preference. Keep this method as a no-op.
        return

    def on_generate(self):
        input_path = self.input_var.get().strip()
        # no output path from UI — generate to a hidden temp file and enable Save after
        output = None

        if not input_path:
            messagebox.showerror(
                "Missing input", "Please select an audio or video file to transcribe."
            )
            return

        # always create a temp file for generator output
        fd, tmp = tempfile.mkstemp(suffix=".srt")
        os.close(fd)
        output = tmp
        self._last_temp_srt = tmp
        # remember the input path so Save can suggest a sensible filename
        self._last_input = input_path

        # disable UI
        self.generate_btn.config(state=tk.DISABLED)
        # ensure Save is hidden while generating
        try:
            self.save_btn.grid_remove()
        except Exception:
            pass
        # enable and show cancel button
        self._cancel_request = False
        try:
            self.cancel_btn.grid()
            self.cancel_btn.config(state=tk.NORMAL)
        except Exception:
            # fallback: enable if showing
            try:
                self.cancel_btn.config(state=tk.NORMAL)
            except Exception:
                pass
        self.progress["value"] = 0
        self.percent_label.config(text="0%")
        self.eta_label.config(text="--:--")
        # show progress widgets now
        try:
            self.progress_frame.grid()
            self.eta_label.grid()
        except Exception:
            pass
        # clear preview area (hidden until result)
        try:
            self.captions_text.delete(1.0, tk.END)
            self.captions_text.grid_remove()
            # hide preview label while generating
            try:
                self.captions_label.grid_remove()
            except Exception:
                pass
        except Exception:
            pass

        # build caption options object from UI fields if possible
        caption_options = None
        try:
            if getattr(self, "_CAPTION_CONFIG_CLASS", None):
                try:
                    max_chars = int(self.max_chars_var.get())
                except Exception:
                    max_chars = None
                try:
                    max_words = int(self.max_words_var.get())
                except Exception:
                    max_words = None
                try:
                    max_duration = float(self.max_duration_var.get())
                except Exception:
                    max_duration = None
                try:
                    min_duration = float(self.min_duration_var.get())
                except Exception:
                    min_duration = None

                # if any were parsed, fill missing with preset or defaults
                preset_cfg = None
                try:
                    if getattr(self, "_CAPTION_PRESETS", None):
                        preset_cfg = getattr(
                            self._CAPTION_PRESETS,
                            (self.preset_var.get() or "INSTAGRAM").upper(),
                            None,
                        )
                except Exception:
                    preset_cfg = None

                if max_chars is None and preset_cfg:
                    max_chars = preset_cfg.max_chars
                if max_words is None and preset_cfg:
                    max_words = preset_cfg.max_words
                if max_duration is None and preset_cfg:
                    max_duration = preset_cfg.max_duration
                if min_duration is None and preset_cfg:
                    min_duration = preset_cfg.min_duration

                # final fallback defaults
                if max_chars is None:
                    max_chars = 22
                if max_words is None:
                    max_words = 4
                if max_duration is None:
                    max_duration = 1.8
                if min_duration is None:
                    min_duration = 0.5

                caption_options = self._CAPTION_CONFIG_CLASS(
                    max_chars, max_words, max_duration, min_duration
                )
        except Exception:
            caption_options = None

        t = threading.Thread(
            target=self._worker,
            args=(
                input_path,
                output,
                self.model_var.get(),
                self.language_var.get(),
                caption_options,
            ),
            daemon=True,
        )
        t.start()

    def _worker(self, input_path, output, model_name, language, caption_options=None):
        class _GenerationCancelled(Exception):
            pass

        try:
            # Ensure `src` package directory is importable when GUI is launched.
            src_dir = os.path.dirname(os.path.abspath(__file__))
            if src_dir not in sys.path:
                sys.path.insert(0, src_dir)

            # lazy import the srt_generator package
            import srt_generator as generate_srt

            start_time = time.time()

            def progress_cb(percent: float, eta_seconds: float | None = None):
                # percent is expected 0..100, eta_seconds may be None
                # If user requested cancel, raise to abort generation
                if getattr(self, "_cancel_request", False):
                    raise _GenerationCancelled("User cancelled generation")
                self._update_progress(percent, eta_seconds)

            # call generator with progress callback

            # call generator with progress callback
            try:
                # pass caption_options through if provided
                kwargs = dict(
                    model_name=model_name,
                    progress_callback=progress_cb,
                    language=(language if language else None),
                )
                if caption_options is not None:
                    kwargs["caption_options"] = caption_options

                generate_srt.generate_srt_from_audio(output, input_path, **kwargs)
                elapsed = time.time() - start_time
                print(f"Finished successfully in {elapsed:.1f}s.")
            except _GenerationCancelled:
                # user cancelled; clean up temp and update UI
                try:
                    if (
                        hasattr(self, "_last_temp_srt")
                        and self._last_temp_srt
                        and Path(self._last_temp_srt).exists()
                    ):
                        os.remove(self._last_temp_srt)
                        self._last_temp_srt = None
                except Exception:
                    pass

                # schedule UI update for cancellation
                def _on_cancel():
                    try:
                        self.progress_frame.grid_remove()
                    except Exception:
                        pass
                    try:
                        self.eta_label.config(text="Generation cancelled")
                    except Exception:
                        pass
                    self.generate_btn.config(state=tk.NORMAL)
                    try:
                        self.cancel_btn.grid_remove()
                    except Exception:
                        try:
                            self.cancel_btn.config(state=tk.DISABLED)
                        except Exception:
                            pass

                self.root.after(0, _on_cancel)
                return

            # load generated SRT into preview
            try:
                with open(output, "r", encoding="utf-8") as fh:
                    srt_text = fh.read()
            except Exception:
                srt_text = "(could not read generated SRT)"

            def _show_result():
                # show success message and reveal preview + enable save
                try:
                    self.eta_label.config(text="SRT generated successfully")
                except Exception:
                    pass
                try:
                    self.captions_label.grid()
                except Exception:
                    pass
                try:
                    self.captions_text.grid()
                    self.captions_text.delete(1.0, tk.END)
                    self.captions_text.insert(tk.END, srt_text)
                except Exception:
                    pass
                # hide cancel and show save button
                try:
                    self.cancel_btn.grid_remove()
                except Exception:
                    try:
                        self.cancel_btn.config(state=tk.DISABLED)
                    except Exception:
                        pass
                try:
                    self.save_btn.grid()
                    self.save_btn.config(state=tk.NORMAL)
                except Exception:
                    try:
                        self.save_btn.config(state=tk.NORMAL)
                    except Exception:
                        pass

            self.root.after(0, _show_result)

        except Exception as e:
            import traceback

            tb = traceback.format_exc()
            self.write_log(f"Error: {e}\n{tb}\n")
            try:
                messagebox.showerror("Error", str(e))
            except Exception:
                pass
        finally:
            # restore stdout/stderr and re-enable UI on main thread
            def _cleanup():
                sys.stdout = self.orig_stdout
                sys.stderr = self.orig_stderr
                self.generate_btn.config(state=tk.NORMAL)
                try:
                    self.cancel_btn.grid_remove()
                except Exception:
                    try:
                        self.cancel_btn.config(state=tk.DISABLED)
                    except Exception:
                        pass

            self.root.after(0, _cleanup)

    def _update_progress(self, percent: float, eta_seconds: float | None = None):
        # schedule UI update
        def _do():
            try:
                val = max(0.0, min(100.0, float(percent)))
            except Exception:
                val = 0.0
            self.progress["value"] = val
            self.percent_label.config(text=f"{int(val)}%")
            if eta_seconds is None:
                self.eta_label.config(text="--:--")
            else:
                try:
                    sec = int(max(0, float(eta_seconds)))
                except Exception:
                    sec = 0
                if sec <= 0:
                    # avoid showing "00:00 left" while finishing; leave placeholder
                    self.eta_label.config(text="--:--")
                else:
                    m = sec // 60
                    s = sec % 60
                    # display remaining time as mm:ss left (no "ETA" keyword)
                    self.eta_label.config(text=f"{m:02d}:{s:02d} left")

        try:
            self.root.after(0, _do)
        except Exception:
            pass

    def cancel_generation(self):
        # User requested cancellation; set flag which will be observed by progress_cb
        try:
            self._cancel_request = True
        except Exception:
            self._cancel_request = True
        try:
            self.cancel_btn.config(state=tk.DISABLED)
            self.eta_label.config(text="Cancelling...")
        except Exception:
            pass

    def save_as(self):
        # Ask user where to save current SRT preview. If the output_var points to a temp file, copy it.
        try:
            # propose a filename based on the last input file
            suggested = None
            try:
                if hasattr(self, "_last_input") and self._last_input:
                    suggested = Path(self._last_input).with_suffix(".srt").name
            except Exception:
                suggested = None

            path = filedialog.asksaveasfilename(
                parent=self.root,
                defaultextension=".srt",
                filetypes=[("SRT file", ("*.srt",))],
                initialfile=suggested,
            )
            if not path:
                return

            # if we have a temp srt, copy; else write from preview
            if self._last_temp_srt and Path(self._last_temp_srt).exists():
                shutil.copyfile(self._last_temp_srt, path)
            else:
                # write current preview text
                text = self.captions_text.get(1.0, tk.END)
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)

            # remove temporary srt after successful save
            try:
                if (
                    hasattr(self, "_last_temp_srt")
                    and self._last_temp_srt
                    and Path(self._last_temp_srt).exists()
                ):
                    try:
                        os.remove(self._last_temp_srt)
                    except Exception:
                        pass
                    self._last_temp_srt = None

            except Exception:
                pass

            messagebox.showinfo("Saved", f"SRT saved to: {path}")
        except Exception as e:
            try:
                messagebox.showerror("Save error", str(e))
            except Exception:
                pass
            self.write_log(f"save_as error: {e}\n")


def main():
    root = tk.Tk()
    app = GuiApp(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise
