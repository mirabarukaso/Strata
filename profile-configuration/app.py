"""Tkinter profile app: compile settings and start settings."""

from __future__ import annotations

import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from catalog import START_CHOICES, compile_defaults, engine, engine_ids, start_defaults  # noqa: E402
from check import check_core, choose_start_core, load_stamp  # noqa: E402
from config_log import begin_log, log, log_exception  # noqa: E402
from generate import ensure_start_vision_bat, ready_dist, save_profile, write_build_bat, write_start_files  # noqa: E402
from settings import (  # noqa: E402
    default_port,
    next_free_port,
    output_dir,
    parse_port,
    port_is_free,
    save_default_port,
    save_output_dir,
    validate_output_dir,
)


class ProfileApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Strata portable profiles")
        self.geometry("860x860")
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=8, pady=8)
        self.compile_tab = ttk.Frame(notebook)
        self.start_tab = ttk.Frame(notebook)
        notebook.add(self.compile_tab, text="Compile")
        notebook.add(self.start_tab, text="Start")
        notebook.bind("<<NotebookTabChanged>>", self._on_tab)
        self.notebook = notebook
        self.compile_vars: dict[str, tk.StringVar] = {}
        self.start_vars: dict[str, tk.StringVar] = {}
        self._start_busy = False
        self._refreshing_start = False
        saved_output = output_dir()
        self.output_dir_var = tk.StringVar(value=str(saved_output) if saved_output else "")
        log(f"saved output directory: {saved_output or '(none)'}")
        self._build_compile()
        self._build_start()

    def _on_tab(self, _event=None) -> None:
        if self.notebook.index(self.notebook.select()) == 1:
            self._refresh_start_cores()

    def _output_controls(self, frame: ttk.Frame, row: int) -> None:
        ttk.Label(frame, text="Output directory").grid(row=row, column=0, sticky="w", padx=8, pady=6)
        line = ttk.Frame(frame)
        line.grid(row=row, column=1, sticky="ew", padx=8, pady=6)
        entry = ttk.Entry(line, textvariable=self.output_dir_var)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<FocusOut>", lambda _e: self._refresh_start_cores())
        ttk.Button(line, text="Browse", command=self._browse_output).pack(side="left", padx=4)
        ttk.Button(line, text="Save", command=self._save_output_clicked).pack(side="left")
        ttk.Label(
            frame,
            text="Compile objects, staged engines, the uv environment, and start scripts go here. Keep this folder outside the repo.",
            wraplength=720,
        ).grid(row=row + 1, column=0, columnspan=2, sticky="w", padx=8)

    def _browse_output(self) -> None:
        path = filedialog.askdirectory()
        if path:
            self.output_dir_var.set(path)
            self._refresh_start_cores()

    def _save_output_dir(self) -> Path:
        path = save_output_dir(self.output_dir_var.get())
        self.output_dir_var.set(str(path))
        log(f"output directory saved: {path}")
        if hasattr(self, "compile_status"):
            self.compile_status.set(f"Output directory saved as {path}.")
        if hasattr(self, "start_status"):
            self.start_status.set(f"Output directory saved as {path}.")
        if hasattr(self, "start_core_box"):
            self._refresh_start_cores()
        return path

    def _save_output_clicked(self) -> None:
        try:
            self._save_output_dir()
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Output directory", str(exc))

    def _current_dist(self) -> Path:
        self._save_output_dir()
        return ready_dist()

    def _build_compile(self) -> None:
        frame = self.compile_tab
        self._output_controls(frame, 0)
        ttk.Label(frame, text="Engine").grid(row=2, column=0, sticky="w", padx=8, pady=6)
        self.compile_core = tk.StringVar(value="q4-lite")
        box = ttk.Combobox(frame, textvariable=self.compile_core, values=engine_ids(), state="readonly")
        box.grid(row=2, column=1, sticky="ew", padx=8, pady=6)
        box.bind("<<ComboboxSelected>>", lambda _e: self._refresh_compile_fields())
        self.compile_fields = ttk.Frame(frame)
        self.compile_fields.grid(row=3, column=0, columnspan=2, sticky="nsew", padx=8)
        ttk.Button(frame, text="Generate BUILD bat", command=self._generate_build).grid(
            row=4, column=0, columnspan=2, pady=12
        )
        self.compile_status = tk.StringVar(value="Set the output directory, then generate BUILD-<core>.bat in the repo root.")
        ttk.Label(frame, textvariable=self.compile_status, wraplength=720).grid(
            row=5, column=0, columnspan=2, sticky="w", padx=8
        )
        frame.columnconfigure(1, weight=1)
        self._refresh_compile_fields()

    def _refresh_compile_fields(self) -> None:
        for child in self.compile_fields.winfo_children():
            child.destroy()
        self.compile_vars = {}
        spec = engine(self.compile_core.get())
        defaults = compile_defaults(self.compile_core.get())
        ttk.Label(self.compile_fields, text=spec["title"]).grid(row=0, column=0, columnspan=2, sticky="w", pady=4)
        summary = spec.get("summary") or ""
        if spec.get("geometry"):
            summary = (summary + f" Geometry `{spec['geometry']}`.").strip()
        ttk.Label(self.compile_fields, text=summary, wraplength=780, justify="left").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=4
        )
        extra = []
        if spec.get("cmake_flags"):
            extra.append("CMake flags: " + " ".join(spec["cmake_flags"]))
        extra.append(f"Program: {spec['exe']}")
        ttk.Label(self.compile_fields, text=" ".join(extra), wraplength=780, justify="left").grid(
            row=2, column=0, columnspan=2, sticky="w", pady=2
        )
        row = 3
        for field in spec["compile_fields"]:
            ttk.Label(self.compile_fields, text=field["label"]).grid(row=row, column=0, sticky="nw", pady=3)
            var = tk.StringVar(value=str(defaults[field["key"]]))
            self.compile_vars[field["key"]] = var
            if field["kind"] == "choice":
                widget = ttk.Combobox(self.compile_fields, textvariable=var, values=field["choices"], state="readonly")
            else:
                widget = ttk.Entry(self.compile_fields, textvariable=var)
            widget.grid(row=row, column=1, sticky="ew", pady=3)
            row += 1
            help_text = field.get("help") or ""
            if help_text:
                ttk.Label(self.compile_fields, text=help_text, wraplength=780, justify="left").grid(
                    row=row, column=0, columnspan=2, sticky="w", pady=(0, 6)
                )
                row += 1
        self.compile_fields.columnconfigure(1, weight=1)

    def _generate_build(self) -> None:
        core = self.compile_core.get()
        values = {key: var.get() for key, var in self.compile_vars.items()}
        try:
            dist = self._current_dist()
            path = write_build_bat(core, values)
        except Exception as exc:  # noqa: BLE001
            log_exception("compile bat failed", exc)
            messagebox.showerror("Compile profile", str(exc))
            return
        log(f"wrote {path} for {core} into {dist}")
        extra = ""
        if str(values.get("with_vision") or "OFF").upper() == "ON":
            extra = " BUILD-vision.bat was also written. Running the model bat compiles the picture reader if it is missing."
        self.compile_status.set(
            f"Wrote {path.name}. Run that bat to compile and stage {dist}\\engines\\{core}.{extra}"
        )

    def _scan_dist(self) -> Path | None:
        raw = self.output_dir_var.get().strip()
        if raw:
            try:
                return validate_output_dir(raw)
            except ValueError:
                return None
        return output_dir()

    def _kept_start_fields(self) -> dict[str, str]:
        return {key: var.get() for key, var in self.start_vars.items()}

    def _build_start(self) -> None:
        frame = self.start_tab
        self._output_controls(frame, 0)
        ttk.Label(frame, text="Engine core").grid(row=2, column=0, sticky="w", padx=8, pady=6)
        self.start_core = tk.StringVar(value="q4-lite")
        self.start_core_box = ttk.Combobox(frame, textvariable=self.start_core, values=(), state="readonly")
        self.start_core_box.grid(row=2, column=1, sticky="ew", padx=8, pady=6)
        self.start_core_box.bind("<<ComboboxSelected>>", lambda _e: self._refresh_start_fields(keep=True))
        ttk.Label(
            frame,
            text="The output directory lists the staged engines. A model path or folder can pick the matching core and fill CUDA arch from BUILD.json.",
            wraplength=780,
        ).grid(row=3, column=0, columnspan=2, sticky="w", padx=8)
        ttk.Label(frame, text="Default port").grid(row=4, column=0, sticky="w", padx=8, pady=6)
        default_row = ttk.Frame(frame)
        default_row.grid(row=4, column=1, sticky="ew", padx=8, pady=6)
        self.default_port_var = tk.StringVar(value=str(default_port()))
        ttk.Entry(default_row, textvariable=self.default_port_var, width=10).pack(side="left")
        ttk.Button(default_row, text="Save default port", command=self._save_default_port).pack(side="left", padx=6)
        ttk.Button(default_row, text="Find free port", command=self._find_free_port).pack(side="left")
        ttk.Label(
            frame,
            text="8080 is often already in use. Save another default port, or find a free one for this start.",
            wraplength=780,
        ).grid(row=5, column=0, columnspan=2, sticky="w", padx=8)
        self.start_fields = ttk.Frame(frame)
        self.start_fields.grid(row=6, column=0, columnspan=2, sticky="nsew", padx=8)
        buttons = ttk.Frame(frame)
        buttons.grid(row=7, column=0, columnspan=2, pady=8)
        self.check_button = ttk.Button(buttons, text="Check core settings", command=self._check_start)
        self.check_button.pack(side="left", padx=6)
        self.generate_button = ttk.Button(buttons, text="Generate start bats", command=self._generate_start)
        self.generate_button.pack(side="left", padx=6)
        self.start_status = tk.StringVar(value="Set the output directory. Start scripts are written under that folder's models directory.")
        ttk.Label(frame, textvariable=self.start_status, wraplength=780).grid(
            row=8, column=0, columnspan=2, sticky="w", padx=8
        )
        frame.columnconfigure(1, weight=1)
        self._refresh_start_cores()

    def _refresh_start_cores(self) -> None:
        if not hasattr(self, "start_core_box") or self._refreshing_start:
            return
        self._refreshing_start = True
        try:
            self._refresh_start_cores_now()
        finally:
            self._refreshing_start = False

    def _refresh_start_cores_now(self) -> None:
        kept = self._kept_start_fields()
        choice = choose_start_core(self._scan_dist(), kept.get("model", ""), self.start_core.get())
        cores = choice["cores"]
        self.start_core_box["values"] = cores
        if choice["core"]:
            self.start_core.set(choice["core"])
        if choice.get("note"):
            self.start_status.set(choice["note"])
        self._refresh_start_fields(keep=True, kept=kept, cuda_arch=choice.get("cuda_arch") or "")

    def _refresh_start_fields(self, keep: bool = False, kept: dict[str, str] | None = None, cuda_arch: str = "") -> None:
        kept = kept if kept is not None else (self._kept_start_fields() if keep else {})
        for child in self.start_fields.winfo_children():
            child.destroy()
        self.start_vars = {}
        core = self.start_core.get() or "q4-lite"
        spec = engine(core)
        defaults = start_defaults(core)
        saved_port = default_port()
        defaults["port"] = str(saved_port)
        self.default_port_var.set(str(saved_port))
        if cuda_arch:
            defaults["cuda_arch"] = cuda_arch
        else:
            try:
                dist = self._scan_dist()
                stamp = load_stamp(dist, core) if dist is not None else {}
                if stamp.get("cuda_arch"):
                    defaults["cuda_arch"] = str(stamp["cuda_arch"])
            except (FileNotFoundError, RuntimeError, ValueError):
                pass
        for key, value in kept.items():
            if key in defaults and str(value).strip():
                defaults[key] = value
        if cuda_arch:
            defaults["cuda_arch"] = cuda_arch
        if not port_is_free(saved_port):
            free = next_free_port(saved_port)
            defaults["port"] = str(free)
            self.start_status.set(
                f"Default port {saved_port} is in use. This start is set to free port {free}."
            )
        summary = spec.get("summary") or spec["title"]
        ttk.Label(self.start_fields, text=summary, wraplength=780, justify="left").grid(
            row=0, column=0, columnspan=3, sticky="w", pady=4
        )
        labels = {
            "model": "Model path",
            "label": "Custom label",
            "context": "Context",
            "port": "Port",
            "kv": "KV format",
            "effort": "Effort",
            "mmproj": "mmproj path (optional)",
            "chat_template": "Chat template",
            "vision": "Vision",
            "mtp": "MTP",
            "cuda_arch": "Compiled CUDA arch",
        }
        start_help = {
            "cuda_arch": "Must match the CUDA architecture this core was compiled for.",
            "context": "32k is 32768 tokens. 128k is 131072 tokens. 1K is 1024.",
            "port": "HTTP port for this start. It begins at the saved default port.",
            "kv": "Key/value cache format. int8 is the usual default.",
            "effort": "Qwen4 thinking effort. low is the usual start.",
            "model": "A folder, a single GGUF, or any shard of a split GGUF. Start generation finds the other shards. For Qwen4 it writes the shard that holds the PLE table.",
            "mmproj": "Optional. Leave empty for text-only start. Set the path to enable pictures. A set mmproj also writes START-TEXT bats that keep the same settings and skip mmproj.",
            "vision": "Used only when an mmproj path is set. off, or no mmproj, starts in text-only mode.",
            "mtp": "auto lets the engine decide. on asks for the draft layer. off leaves it out.",
        }
        row = 1
        for key in ("cuda_arch",) + tuple(spec["start_fields"]):
            if key not in labels:
                continue
            ttk.Label(self.start_fields, text=labels[key]).grid(row=row, column=0, sticky="w", pady=3)
            var = tk.StringVar(value=str(defaults.get(key, "")))
            self.start_vars[key] = var
            if key in START_CHOICES:
                widget = ttk.Combobox(self.start_fields, textvariable=var, values=START_CHOICES[key], state="readonly")
                widget.grid(row=row, column=1, sticky="ew", pady=3)
            else:
                widget = ttk.Entry(self.start_fields, textvariable=var)
                widget.grid(row=row, column=1, sticky="ew", pady=3)
                if key in ("model", "mmproj", "chat_template"):
                    ttk.Button(
                        self.start_fields,
                        text="Browse",
                        command=lambda k=key: self._browse(k),
                    ).grid(row=row, column=2, padx=4)
                    if key == "model":
                        widget.bind("<FocusOut>", lambda _e: self._refresh_start_cores())
            row += 1
            if start_help.get(key):
                ttk.Label(self.start_fields, text=start_help[key], wraplength=780, justify="left").grid(
                    row=row, column=0, columnspan=3, sticky="w", pady=(0, 4)
                )
                row += 1
        self.start_fields.columnconfigure(1, weight=1)

    def _browse(self, key: str) -> None:
        path = ""
        if key == "model":
            path = filedialog.askopenfilename() or filedialog.askdirectory()
        else:
            path = filedialog.askopenfilename()
        if path:
            self.start_vars[key].set(path)
            if key == "model":
                self._refresh_start_cores()

    def _save_default_port(self) -> None:
        try:
            port = save_default_port(self.default_port_var.get())
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Default port", str(exc))
            return
        self.default_port_var.set(str(port))
        if "port" in self.start_vars:
            self.start_vars["port"].set(str(port))
        self.start_status.set(f"Default port saved as {port}.")

    def _find_free_port(self) -> None:
        try:
            start = parse_port(self.start_vars.get("port").get() if "port" in self.start_vars else self.default_port_var.get())
            port = next_free_port(start)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Default port", str(exc))
            return
        if "port" in self.start_vars:
            self.start_vars["port"].set(str(port))
        self.start_status.set(f"Free port {port} is set for this start.")

    def _start_profile(self) -> dict:
        profile = start_defaults(self.start_core.get())
        profile.update({key: var.get() for key, var in self.start_vars.items()})
        profile["core"] = self.start_core.get()
        return profile

    def _vision_bat_note(self, profile: dict) -> str:
        written = ensure_start_vision_bat(ready_dist(), profile)
        if written is None:
            return ""
        return f"Wrote {written.name}. Run that bat to compile the picture reader, then check again."

    def _check_start(self) -> None:
        profile = self._start_profile()
        try:
            dist = self._current_dist()
            note = self._vision_bat_note(profile)
        except Exception as exc:  # noqa: BLE001
            log_exception("core check failed", exc)
            messagebox.showerror("Core check", str(exc))
            return
        problems = check_core(dist, profile)
        if problems:
            text = "\n".join(problems)
            if note:
                text = text + "\n" + note
            log("core check:\n" + text)
            self.start_status.set(text)
            messagebox.showwarning("Core check", text)
        else:
            log(f"core check passed for {profile.get('core')} in {dist}")
            self.start_status.set("The compiled core matches this start profile.")
            messagebox.showinfo("Core check", "The compiled core matches this start profile.")

    def _set_start_busy(self, busy: bool) -> None:
        self._start_busy = busy
        state = "disabled" if busy else "normal"
        self.check_button.configure(state=state)
        self.generate_button.configure(state=state)

    def _generate_start(self) -> None:
        if self._start_busy:
            return
        profile = self._start_profile()
        try:
            dist = self._current_dist()
        except Exception as exc:  # noqa: BLE001
            log_exception("start generate failed before worker", exc)
            messagebox.showerror("Start profile", str(exc))
            self.start_status.set(str(exc))
            return
        log(
            "start generate: "
            f"core={profile.get('core')} model={profile.get('model')} "
            f"label={profile.get('label')} mmproj={profile.get('mmproj')} dist={dist}"
        )
        self._set_start_busy(True)
        self.start_status.set(
            "Copying the runtime into the output directory and generating start files. "
            "Tokenizer extract and Qwen4 prepare can take a while. The window stays usable."
        )
        worker = threading.Thread(target=self._generate_start_worker, args=(profile, dist), daemon=True)
        worker.start()

    def _generate_start_worker(self, profile: dict, dist: Path) -> None:
        note = ""
        try:
            note = self._vision_bat_note(profile)
            written = write_start_files(dist, profile)
            save_profile("start", written["label"], profile)
            save_default_port(profile.get("port") or default_port())
        except Exception as exc:  # noqa: BLE001
            text = str(exc)
            if note:
                text = text + "\n" + note
            log_exception("start generate failed", exc)
            self.after(0, lambda t=text: self._generate_start_failed(t))
            return
        start = str(written["start"])
        text_start = str(written["text_start"]) if written.get("text_start") else ""
        log(f"start files ready: {start}" + (f" text={text_start}" if text_start else ""))
        self.after(0, lambda s=start, t=text_start: self._generate_start_done(s, t))

    def _generate_start_failed(self, text: str) -> None:
        self._set_start_busy(False)
        self.start_status.set(text)
        messagebox.showerror("Start profile", text)

    def _generate_start_done(self, start: str, text_start: str = "") -> None:
        self._set_start_busy(False)
        port = default_port()
        self.default_port_var.set(str(port))
        lines = [
            "Start files are ready.",
            "",
            "Run:",
            start,
        ]
        if text_start:
            lines += [
                "",
                "Text-only, no mmproj:",
                text_start,
            ]
        lines += ["", f"HTTP port: {port}"]
        text = "\n".join(lines)
        self.start_status.set(text.replace("\n", " "))
        self.lift()
        self.bell()
        messagebox.showinfo("Start files ready", text)


def main() -> None:
    begin_log("CONFIG window")
    log("profile window starting")
    ProfileApp().mainloop()
    log("profile window closed")


if __name__ == "__main__":
    main()
