class ImageEditorTab(BaseTool):
    def __init__(self, parent):
        super().__init__(
            parent,
            "Image Text Editor",
            "Detect text in an image, replace it with an edit that matches the "
            "original's colours and typography, and export a clean PDF.")
        self.image = None
        self.regions, self.style, self.edits, self.history = [], {}, {}, []
        self.selected = None
        self.reader = None
        self.scale = 1
        self.text = tk.StringVar()
        self._edit_pending = None
        self.serif_var = tk.BooleanVar(value=False)
        self.bold_var = tk.BooleanVar(value=False)
        self.italic_var = tk.BooleanVar(value=False)
        self.feather_var = tk.IntVar(value=2)
        self.region_style = {}

        split = tk.Frame(self.body, bg=Theme.BG)
        split.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(split, bg=Theme.CANVAS_BG, highlightthickness=0, bd=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Button-1>", self.select)
        self.canvas.bind("<Configure>", lambda e: self.render())

        panel = tk.Frame(split, bg=Theme.PANEL, width=320)
        panel.pack(side="right", fill="y")
        panel.pack_propagate(False)
        btns = tk.Frame(panel, bg=Theme.PANEL)
        btns.pack(fill="x", padx=16, pady=(16, 8))
        FlatButton(btns, "Open Image", self.open_image).pack(fill="x", pady=3)
        FlatButton(btns, "Detect Text", self.detect, kind="primary").pack(fill="x", pady=3)
        FlatButton(btns, "Undo", self.undo).pack(fill="x", pady=3)
        FlatButton(btns, "Export PDF", self.export).pack(fill="x", pady=3)

        tk.Label(panel, text="Correction", bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(12, 4))
        self.entry = tk.Entry(panel, textvariable=self.text, bg=Theme.PANEL_ALT,
                              fg=Theme.TEXT, insertbackground=Theme.ACCENT,
                              relief="flat", font=("Segoe UI", 10),
                              disabledbackground=Theme.PANEL,
                              disabledforeground=Theme.TEXT_DIM)
        self.entry.pack(fill="x", padx=16, pady=(0, 8))
        self.entry.config(state="disabled")
        self.text.trace_add("write", self._on_text_change)

        tk.Label(panel, text="Typeface", bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(8, 4))
        TogglePill(panel, "Serif", self.serif_var, self._on_style_change).pack(anchor="w", padx=16)
        TogglePill(panel, "Bold", self.bold_var, self._on_style_change).pack(anchor="w", padx=16)
        TogglePill(panel, "Italic", self.italic_var, self._on_style_change).pack(anchor="w", padx=16)

        tk.Label(panel, text="Edge feather", bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(12, 4))
        tk.Scale(panel, from_=0, to=6, orient="horizontal",
                 variable=self.feather_var, showvalue=True,
                 bg=Theme.PANEL, fg=Theme.TEXT, troughcolor=Theme.BORDER,
                 highlightthickness=0, bd=0, sliderrelief="flat",
                 activebackground=Theme.ACCENT,
                 command=lambda v: self.render()).pack(fill="x", padx=16)

        self.status = tk.Label(panel, text="Open an image to begin",
                               bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                               font=("Segoe UI", 9), wraplength=280, justify="left")
        self.status.pack(anchor="w", padx=16, pady=(16, 8))
        self._draw_empty_state()

    def _draw_empty_state(self):
        self.canvas.delete("all")
        w = self.canvas.winfo_width() or 800
        h = self.canvas.winfo_height() or 500
        self.canvas.create_text(w // 2, h // 2 - 12, text="No image loaded",
                                fill=Theme.TEXT_DIM, font=("Segoe UI", 14, "bold"))
        self.canvas.create_text(w // 2, h // 2 + 16,
                                text="Open an image, then click Detect Text",
                                fill=Theme.TEXT_DIM, font=("Segoe UI", 10))

    def open_image(self):
        path = filedialog.askopenfilename(
            filetypes=[("Images", "*.jpg *.jpeg *.png *.bmp *.tif *.tiff")])
        if not path:
            return
        self.image = Image.open(path).convert("RGB")
        self.regions, self.edits, self.history = [], {}, []
        self.style, self.region_style = {}, {}
        self.selected = None
        self.text.set("")
        self.entry.config(state="disabled")
        self.status.config(text="Click Detect Text.")
        self.render()

    def detect(self):
        if self.image is None:
            return
        self.status.config(text="Detecting text...")
        self.update_idletasks()
        def worker():
            if self.reader is None:
                self.reader = easyocr.Reader(["en"], gpu=False)
            results = self.reader.readtext(np.array(self.image))
            regions = []
            for box, text, _c in results:
                xs, ys = zip(*box)
                regions.append((min(xs), min(ys), max(xs), max(ys), text))
            self.after(0, lambda: self._finish_detect(regions))
        threading.Thread(target=worker, daemon=True).start()

    def _finish_detect(self, regions):
        self.regions = regions
        self.style = {i: analyse_region(self.image, (r[0], r[1], r[2], r[3]))
                      for i, r in enumerate(regions)}
        self.selected = None
        self.entry.config(state="disabled")
        self.status.config(text=f"{len(self.regions)} regions detected. Click one.")
        self.render()

    def _current_style(self, i):
        return self.region_style.get(i, {
            "serif": self.serif_var.get(),
            "bold": self.bold_var.get(),
            "italic": self.italic_var.get(),
        })

    def _on_style_change(self):
        if self.selected is not None:
            self.region_style[self.selected] = {
                "serif": self.serif_var.get(),
                "bold": self.bold_var.get(),
                "italic": self.italic_var.get(),
            }
        self.render()

    def _composite(self, include_outlines=True):
        if self.image is None:
            return None
        out = self.image.copy()
        draw = ImageDraw.Draw(out)
        feather = max(0, self.feather_var.get())
        for i, replacement in self.edits.items():
            x1, y1, x2, y2, _ = self.regions[i]
            bg, fg, _ = self.style.get(i, ((255, 255, 255), (0, 0, 0), y2 - y1))
            st = self._current_style(i)
            erase_region(out, (x1, y1, x2, y2), bg, fg, feather)
            font = fit_font(draw, replacement, x2 - x1, y2 - y1,
                            st["bold"], st["italic"], st["serif"])
            try:
                l, t, r, b = draw.textbbox((0, 0), replacement, font=font)
                th = b - t
            except AttributeError:
                _, th = draw.textsize(replacement, font=font)
                l = t = 0
            ty = y1 + max(0, ((y2 - y1) - th) // 2)
            draw.text((x1 - l, ty - t), replacement, font=font, fill=fg)
        if include_outlines:
            for i, (x1, y1, x2, y2, _) in enumerate(self.regions):
                color = Theme.SELECT if i == self.selected else "#7ee787"
                draw.rectangle((x1, y1, x2, y2), outline=color,
                               width=3 if i == self.selected else 1)
        return out

    def render(self):
        if self.image is None:
            self._draw_empty_state()
            return
        w, h = self.image.size
        cw = max(1, self.canvas.winfo_width())
        ch = max(1, self.canvas.winfo_height())
        self.scale = min(cw / w, ch / h)
        preview = self._composite(include_outlines=True)
        resized = preview.resize(
            (max(1, int(w * self.scale)), max(1, int(h * self.scale))),
            Image.LANCZOS)
        self.photo = ImageTk.PhotoImage(resized)
        self.canvas.delete("all")
        ix = max(0, (cw - resized.width) // 2)
        iy = max(0, (ch - resized.height) // 2)
        self.canvas.create_image(ix, iy, anchor="nw", image=self.photo)

    def select(self, event):
        if self.image is None:
            return
        cw, ch = max(1, self.canvas.winfo_width()), max(1, self.canvas.winfo_height())
        rw, rh = int(self.image.width * self.scale), int(self.image.height * self.scale)
        ix, iy = max(0, (cw - rw) // 2), max(0, (ch - rh) // 2)
        x, y = (event.x - ix) / self.scale, (event.y - iy) / self.scale
        for i, (x1, y1, x2, y2, original) in enumerate(self.regions):
            if x1 <= x <= x2 and y1 <= y <= y2:
                self.selected = i
                st = self._current_style(i)
                self.serif_var.set(st["serif"])
                self.bold_var.set(st["bold"])
                self.italic_var.set(st["italic"])
                self.text.set(self.edits.get(i, original))
                self.entry.config(state="normal")
                self.entry.focus_set()
                self.render()
                return

    def _on_text_change(self, *_):
        if self.selected is None:
            return
        if self._edit_pending is not None:
            self.after_cancel(self._edit_pending)
        self._edit_pending = self.after(150, self._commit_edit)

    def _commit_edit(self):
        self._edit_pending = None
        if self.selected is None:
            return
        i = self.selected
        value = self.text.get()
        original = self.regions[i][4]
        current = self.edits.get(i, original)
        if value == current:
            return
        self.history.append(self.edits.copy())
        if value == original:
            self.edits.pop(i, None)
        else:
            self.edits[i] = value
        self.render()

    def undo(self):
        if not self.history:
            return
        self.selected = None
        self.edits = self.history.pop()
        self.text.set("")
        self.entry.config(state="disabled")
        self.render()

    def export(self):
        if self.image is None:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".pdf", filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        out = self._composite(include_outlines=False)
        out.save(path, "PDF", resolution=150)
        messagebox.showinfo("Export", "PDF saved successfully.")


class PDFToWordTab(BaseTool):
    def __init__(self, parent):
        super().__init__(parent, "PDF to Word",
            "Convert a text-based PDF to an editable .docx. Runs locally with pdf2docx.")
        card = self.card()
        card.pack(fill="x", pady=8)
        tk.Label(card, text="PDF file", bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(14, 4))
        row = tk.Frame(card, bg=Theme.PANEL)
        row.pack(fill="x", padx=16, pady=(0, 12))
        self.path_var = tk.StringVar()
        tk.Entry(row, textvariable=self.path_var, bg=Theme.PANEL_ALT, fg=Theme.TEXT,
                 relief="flat", font=("Segoe UI", 10)).pack(
            side="left", fill="x", expand=True, ipady=5)
        FlatButton(row, "Browse", self._browse).pack(side="left", padx=(8, 0))
        FlatButton(card, "Convert to Word", self._convert, kind="primary").pack(
            anchor="w", padx=16, pady=(0, 16))
        self.log = tk.Text(self.body, bg=Theme.CANVAS_BG, fg=Theme.TEXT,
                           relief="flat", font=("Consolas", 9), height=10,
                           state="disabled", wrap="word")
        self.log.pack(fill="both", expand=True, pady=(12, 0))

    def _browse(self):
        p = filedialog.askopenfilename(filetypes=[("PDF", "*.pdf")])
        if p:
            self.path_var.set(p)

    def _log(self, msg):
        self.log.config(state="normal")
        self.log.insert("end", msg + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def _convert(self):
        src = self.path_var.get().strip()
        if not src or not os.path.exists(src):
            self._log("Pick a PDF first.")
            return
        if not HAS_PDF2DOCX:
            self._log("pdf2docx is not installed. Run: pip install pdf2docx")
            return
        dst = filedialog.asksaveasfilename(
            defaultextension=".docx", filetypes=[("Word", "*.docx")])
        if not dst:
            return
        def worker():
            try:
                self.after(0, lambda: self._log(f"Opening {os.path.basename(src)}..."))
                from pdf2docx import Converter
                conv = Converter(src)
                self.after(0, lambda: self._log("Converting..."))
                conv.convert(dst)
                conv.close()
                self.after(0, lambda: self._log(f"Done -> {dst}"))
            except Exception as e:
                self.after(0, lambda e=e: self._log(f"Error: {e}"))
        threading.Thread(target=worker, daemon=True).start()


class TextToVoiceTab(BaseTool):
    def __init__(self, parent):
        super().__init__(parent, "Text to Voice",
            "Read text aloud with your OS voice and save it as WAV.")
        card = self.card()
        card.pack(fill="both", expand=True, pady=8)
        tk.Label(card, text="Text", bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(14, 4))
        self.textbox = tk.Text(card, bg=Theme.PANEL_ALT, fg=Theme.TEXT,
                               relief="flat", font=("Segoe UI", 10),
                               insertbackground=Theme.ACCENT, height=10, wrap="word")
        self.textbox.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        row = tk.Frame(card, bg=Theme.PANEL)
        row.pack(fill="x", padx=16, pady=(0, 12))
        tk.Label(row, text="Rate", bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9)).pack(side="left")
        self.rate = tk.IntVar(value=170)
        tk.Scale(row, from_=80, to=300, orient="horizontal",
                 variable=self.rate, showvalue=True, bg=Theme.PANEL,
                 fg=Theme.TEXT, troughcolor=Theme.BORDER, highlightthickness=0,
                 bd=0, length=160).pack(side="left", padx=(6, 12))
        FlatButton(row, "Speak", self._speak, kind="primary").pack(side="left")
        FlatButton(row, "Save WAV", self._save_wav).pack(side="left", padx=(6, 0))
        self.status = tk.Label(card, text="", bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                               font=("Segoe UI", 9))
        self.status.pack(anchor="w", padx=16, pady=(0, 12))

    def _speak(self):
        if not HAS_TTS:
            messagebox.showerror("TTS", "pyttsx3 is not installed.")
            return
        text = self.textbox.get("1.0", "end").strip()
        if not text:
            return
        def worker():
            try:
                engine = pyttsx3.init()
                engine.setProperty("rate", self.rate.get())
                engine.say(text)
                engine.runAndWait()
            except Exception as e:
                self.after(0, lambda: self.status.config(text=f"Error: {e}"))
        threading.Thread(target=worker, daemon=True).start()

    def _save_wav(self):
        if not HAS_TTS:
            messagebox.showerror("TTS", "pyttsx3 is not installed.")
            return
        text = self.textbox.get("1.0", "end").strip()
        if not text:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".wav", filetypes=[("WAV", "*.wav")])
        if not path:
            return
        def worker():
            try:
                engine = pyttsx3.init()
                engine.setProperty("rate", self.rate.get())
                engine.save_to_file(text, path)
                engine.runAndWait()
                self.after(0, lambda: self.status.config(text=f"Saved -> {path}"))
            except Exception as e:
                self.after(0, lambda: self.status.config(text=f"Error: {e}"))
        threading.Thread(target=worker, daemon=True).start()


class VoiceToTextTab(BaseTool):
    def __init__(self, parent):
        super().__init__(parent, "Voice to Text",
            "Transcribe speech from your microphone using an offline Vosk model.")
        card = self.card()
        card.pack(fill="x", pady=8)
        row = tk.Frame(card, bg=Theme.PANEL)
        row.pack(fill="x", padx=16, pady=(14, 8))
        tk.Label(row, text="Vosk model folder", bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        self.model_var = tk.StringVar(value="")
        tk.Entry(row, textvariable=self.model_var, bg=Theme.PANEL_ALT, fg=Theme.TEXT,
                 relief="flat", font=("Segoe UI", 10)).pack(
            side="left", fill="x", expand=True, padx=(8, 8), ipady=4)
        FlatButton(row, "Browse", self._browse).pack(side="left")
        tk.Label(card,
                 text="Download a model at alphacephei.com/vosk/models and unzip it.",
                 bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9), wraplength=800, justify="left").pack(
            anchor="w", padx=16, pady=(0, 8))
        btns = tk.Frame(card, bg=Theme.PANEL)
        btns.pack(fill="x", padx=16, pady=(0, 12))
        self.record_btn = FlatButton(btns, "Start listening", self._toggle_listen,
                                     kind="primary")
        self.record_btn.pack(side="left")
        FlatButton(btns, "Save transcript", self._save).pack(side="left", padx=(6, 0))
        self.out = tk.Text(self.body, bg=Theme.CANVAS_BG, fg=Theme.TEXT,
                           relief="flat", font=("Segoe UI", 10), wrap="word")
        self.out.pack(fill="both", expand=True, pady=(12, 0))
        self.listening = False
        self._stop_flag = threading.Event()

    def _browse(self):
        p = filedialog.askdirectory()
        if p:
            self.model_var.set(p)

    def _toggle_listen(self):
        if self.listening:
            self._stop_flag.set()
            self.record_btn.config(text="Start listening")
            self.listening = False
            return
        if not HAS_VOSK:
            messagebox.showerror("Vosk", "vosk / sounddevice are not installed.")
            return
        model_dir = self.model_var.get().strip()
        if not model_dir or not os.path.isdir(model_dir):
            messagebox.showerror("Vosk", "Pick a valid Vosk model folder first.")
            return
        self.listening = True
        self._stop_flag.clear()
        self.record_btn.config(text="Stop")
        threading.Thread(target=self._listen_worker, args=(model_dir,), daemon=True).start()

    def _listen_worker(self, model_dir):
        try:
            model = vosk.Model(model_dir)
            samplerate = 16000
            q = queue.Queue()
            def callback(indata, frames, time_, status):
                q.put(bytes(indata))
            rec = vosk.KaldiRecognizer(model, samplerate)
            with sd.RawInputStream(samplerate=samplerate, blocksize=8000,
                                   dtype="int16", channels=1, callback=callback):
                while not self._stop_flag.is_set():
                    data = q.get()
                    if rec.AcceptWaveform(data):
                        res = json.loads(rec.Result())
                        text = res.get("text", "").strip()
                        if text:
                            self.after(0, lambda t=text: self._append(t))
            final = json.loads(rec.FinalResult())
            if final.get("text"):
                self.after(0, lambda t=final["text"]: self._append(t))
        except Exception as e:
            self.after(0, lambda: messagebox.showerror("Vosk", str(e)))
        finally:
            self.after(0, lambda: setattr(self, "listening", False))

    def _append(self, text):
        self.out.insert("end", text + " ")
        self.out.see("end")

    def _save(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".txt", filetypes=[("Text", "*.txt")])
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            f.write(self.out.get("1.0", "end").strip())


class VideoToAudioTab(BaseTool):
    def __init__(self, parent):
        super().__init__(parent, "MP4 to MP3",
            "Extract the audio track from a video file. Uses ffmpeg.")
        card = self.card()
        card.pack(fill="x", pady=8)
        tk.Label(card, text="Video file", bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=16, pady=(14, 4))
        row = tk.Frame(card, bg=Theme.PANEL)
        row.pack(fill="x", padx=16, pady=(0, 12))
        self.path_var = tk.StringVar()
        tk.Entry(row, textvariable=self.path_var, bg=Theme.PANEL_ALT, fg=Theme.TEXT,
                 relief="flat", font=("Segoe UI", 10)).pack(
            side="left", fill="x", expand=True, ipady=5)
        FlatButton(row, "Browse", self._browse).pack(side="left", padx=(8, 0))
        opts = tk.Frame(card, bg=Theme.PANEL)
        opts.pack(fill="x", padx=16, pady=(0, 12))
        tk.Label(opts, text="Bitrate (kbps)", bg=Theme.PANEL, fg=Theme.TEXT_DIM,
                 font=("Segoe UI", 9)).pack(side="left")
        self.bitrate = tk.IntVar(value=192)
        tk.Scale(opts, from_=64, to=320, orient="horizontal",
                 variable=self.bitrate, showvalue=True, bg=Theme.PANEL,
                 fg=Theme.TEXT, troughcolor=Theme.BORDER, highlightthickness=0,
                 bd=0, length=160).pack(side="left", padx=(6, 0))
        FlatButton(card, "Extract MP3", self._extract, kind="primary").pack(
            anchor="w", padx=16, pady=(0, 16))
        self.status = tk.Label(self.body, text="", bg=Theme.BG,
                               fg=Theme.TEXT_DIM, font=("Segoe UI", 9))
        self.status.pack(anchor="w", pady=(8, 0))

    def _browse(self):
        p = filedialog.askopenfilename(
            filetypes=[("Video", "*.mp4 *.mkv *.mov *.avi *.webm *.m4v")])
        if p:
            self.path_var.set(p)

    def _extract(self):
        src = self.path_var.get().strip()
        if not src or not os.path.exists(src):
            self.status.config(text="Pick a video first.")
            return
        if shutil.which("ffmpeg") is None:
            messagebox.showerror("ffmpeg missing",
                "ffmpeg is not on PATH. Install with: winget install ffmpeg")
            return
        dst = filedialog.asksaveasfilename(
            defaultextension=".mp3", filetypes=[("MP3", "*.mp3")])
        if not dst:
            return
        kbps = self.bitrate.get()
        def worker():
            self.after(0, lambda: self.status.config(
                text=f"Extracting {os.path.basename(src)} -> {os.path.basename(dst)}..."))
            try:
                cmd = ["ffmpeg", "-y", "-i", src, "-vn",
                       "-ab", f"{kbps}k", "-ar", "44100", dst]
                proc = subprocess.run(cmd, capture_output=True, text=True)
                if proc.returncode != 0:
                    raise RuntimeError(proc.stderr.strip().splitlines()[-1])
                self.after(0, lambda: self.status.config(text=f"Done -> {dst}"))
            except Exception as e:
                self.after(0, lambda e=e: self.status.config(text=f"Error: {e}"))
        threading.Thread(target=worker, daemon=True).start()


class App:
    def __init__(self, root):
        self.root = root
        root.title("Multi-Tool Suite")
        root.geometry("1280x860")
        root.minsize(980, 640)
        root.configure(bg=Theme.BG)
        bar = tk.Frame(root, bg=Theme.PANEL, height=52)
        bar.pack(fill="x", side="top")
        bar.pack_propagate(False)
        tk.Label(bar, text="  Multi-Tool Suite", bg=Theme.PANEL, fg=Theme.TEXT,
                 font=("Segoe UI", 11, "bold")).pack(side="left")
        self.tabs_frame = tk.Frame(root, bg=Theme.PANEL)
        self.tabs_frame.pack(fill="x", side="top")
        self.tab_buttons = []
        self.content = tk.Frame(root, bg=Theme.BG)
        self.content.pack(fill="both", expand=True)
        tab_defs = [
            ("Image Editor", ImageEditorTab),
            ("PDF to Word", PDFToWordTab),
            ("Text to Voice", TextToVoiceTab),
            ("Voice to Text", VoiceToTextTab),
            ("MP4 to MP3", VideoToAudioTab),
        ]
        self.pages = {}
        for name, cls in tab_defs:
            btn = tk.Label(self.tabs_frame, text=name, bg=Theme.PANEL,
                           fg=Theme.TEXT_DIM, font=("Segoe UI", 10),
                           padx=18, pady=10, cursor="hand2")
            btn.pack(side="left")
            btn.bind("<Button-1>", lambda e, n=name: self._show(n))
            self.tab_buttons.append((name, btn))
        for name, cls in tab_defs:
            self.pages[name] = cls(self.content)
        self._show("Image Editor")

    def _show(self, name):
        for n, btn in self.tab_buttons:
            btn.config(fg=Theme.TEXT if n == name else Theme.TEXT_DIM,
                       bg=Theme.PANEL_ALT if n == name else Theme.PANEL)
        for n, page in self.pages.items():
            page.pack_forget()
        self.pages[name].pack(fill="both", expand=True)


root = tk.Tk()
app = App(root)
root.mainloop()
