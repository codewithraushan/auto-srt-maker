import threading
import sys
import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from pathlib import Path


class GuiApp:
    """A compact, modern-looking Tkinter GUI for selecting audio/video and
    generating SRT files.

    Features:
    - Select video or audio file (audio takes precedence if both provided)
    - Select output SRT path
    - Choose model size
    - Generate button runs transcription in background
    - Indeterminate progress bar and log window
    """

    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Auto SRT Maker")
        root.geometry("760x520")
        root.minsize(700, 420)

        style = ttk.Style(root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        frame = ttk.Frame(root, padding=12)
        frame.pack(fill=tk.BOTH, expand=True)

        # File selectors
        self.video_var = tk.StringVar()
        self.audio_var = tk.StringVar()
        self.output_var = tk.StringVar()

        row = 0
        ttk.Label(frame, text="Video File:").grid(column=0, row=row, sticky=tk.W)
        ttk.Entry(frame, textvariable=self.video_var, width=70).grid(column=1, row=row, sticky=tk.W)
        ttk.Button(frame, text="Browse", command=self.browse_video).grid(column=2, row=row, padx=6)

        row += 1
        ttk.Label(frame, text="Audio File:").grid(column=0, row=row, sticky=tk.W)
        ttk.Entry(frame, textvariable=self.audio_var, width=70).grid(column=1, row=row, sticky=tk.W)
        ttk.Button(frame, text="Browse", command=self.browse_audio).grid(column=2, row=row, padx=6)

        row += 1
        ttk.Label(frame, text="Output SRT:").grid(column=0, row=row, sticky=tk.W)
        ttk.Entry(frame, textvariable=self.output_var, width=70).grid(column=1, row=row, sticky=tk.W)
        ttk.Button(frame, text="Save As", command=self.browse_output).grid(column=2, row=row, padx=6)

        # Options
        row += 1
        ttk.Label(frame, text="Model:").grid(column=0, row=row, sticky=tk.W, pady=(8, 2))
        self.model_var = tk.StringVar(value="small")
        ttk.Combobox(frame, values=["tiny", "base", "small", "medium", "large"], textvariable=self.model_var, state="readonly", width=12).grid(column=1, row=row, sticky=tk.W, pady=(8, 2))

        # Generate button and progress
        self.generate_btn = ttk.Button(frame, text="Generate SRT", command=self.on_generate)
        self.generate_btn.grid(column=2, row=row, padx=6, pady=(8, 2))

        row += 1
        self.progress = ttk.Progressbar(frame, mode="indeterminate")
        self.progress.grid(column=0, row=row, columnspan=3, sticky=(tk.W + tk.E), pady=(6, 8))

        # Log area
        row += 1
        ttk.Label(frame, text="Log:").grid(column=0, row=row, sticky=tk.W)
        row += 1
        self.log = tk.Text(frame, height=15, wrap=tk.WORD)
        self.log.grid(column=0, row=row, columnspan=3, sticky=(tk.N + tk.S + tk.E + tk.W))

        # make grid expand
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(row, weight=1)

        # set up original stdout/stderr references
        self.orig_stdout = sys.stdout
        self.orig_stderr = sys.stderr

    def browse_video(self):
        path = filedialog.askopenfilename(filetypes=[("Video files", "*.mp4;*.mkv;*.mov;*.avi"), ("All files", "*")])
        if path:
            self.video_var.set(path)
            if not self.output_var.get():
                self.output_var.set(str(Path(path).with_suffix('.srt')))

    def browse_audio(self):
        path = filedialog.askopenfilename(filetypes=[("Audio files", "*.wav;*.mp3;*.m4a;*.flac"), ("All files", "*")])
        if path:
            self.audio_var.set(path)
            if not self.output_var.get():
                self.output_var.set(str(Path(path).with_suffix('.srt')))

    def browse_output(self):
        path = filedialog.asksaveasfilename(defaultextension=".srt", filetypes=[("SRT file", "*.srt")])
        if path:
            self.output_var.set(path)

    def write_log(self, message: str):
        # schedule update on main thread
        def _append():
            self.log.insert(tk.END, message)
            self.log.see(tk.END)

        self.root.after(0, _append)

    def on_generate(self):
        audio = self.audio_var.get().strip()
        video = self.video_var.get().strip()
        output = self.output_var.get().strip()

        if not audio and not video:
            messagebox.showerror("Missing input", "Please select either an audio or a video file.")
            return
        if not output:
            messagebox.showerror("Missing output", "Please choose an output .srt path.")
            return

        # disable UI
        self.generate_btn.config(state=tk.DISABLED)
        self.progress.start(10)
        self.write_log("Starting transcription...\n")

        t = threading.Thread(target=self._worker, args=(audio, video, output, self.model_var.get()), daemon=True)
        t.start()

    def _worker(self, audio, video, output, model_name):
        try:
            # lazy import
            import generate_srt

            # apply options
            generate_srt.MODEL_NAME = model_name
            generate_srt.SPLIT_SEGMENTS = True

            # redirect prints to UI
            class Writer:
                def __init__(self, cb):
                    self.cb = cb

                def write(self, s):
                    if s and not s.isspace():
                        self.cb(s)

                def flush(self):
                    pass

            sys.stdout = Writer(self.write_log)
            sys.stderr = Writer(self.write_log)

            if audio:
                generate_srt.generate_srt_from_audio(audio, output)
            else:
                generate_srt.generate_srt_from_video(video, output)

            self.write_log("Finished successfully.\n")
        except Exception as e:
            import traceback

            tb = traceback.format_exc()
            self.write_log(f"Error: {e}\n{tb}\n")
            try:
                messagebox.showerror("Error", str(e))
            except Exception:
                pass
        finally:
            # restore stdout/stderr on main thread
            def _cleanup():
                sys.stdout = self.orig_stdout
                sys.stderr = self.orig_stderr
                self.progress.stop()
                self.generate_btn.config(state=tk.NORMAL)

            self.root.after(0, _cleanup)


def main():
    # configure logger for GUI (optional)
    try:
        from src.logger import configure_logger

        configure_logger(log_file="logs/gui.log", level=20)
    except Exception:
        pass

    root = tk.Tk()
    app = GuiApp(root)
    root.mainloop()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback

        tb = traceback.format_exc()
        try:
            with open("/tmp/gui_startup.log", "w", encoding="utf-8") as fh:
                fh.write(tb)
        except Exception:
            pass
        raise
