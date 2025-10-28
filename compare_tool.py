"""YOLO result comparison tool.

This module provides a Tkinter based desktop application that allows a human
reviewer to compare labelled images that are produced by two versions of a YOLO
model.  The tool focuses on making the manual verification workflow quick and
reliable by synchronising navigation, zoom and pan between the two images and by
capturing the reviewer feedback for every image pair.

The application supports the following key features:

* Directory selection for YOLO v1 and YOLO v2 labelled images.
* Automatic pairing of images that share the same filename.
* Side-by-side comparison with zoom, pan, synchronous zoom and single view
  focus.
* Recording of the reviewer judgement (which version performs better or whether
  they are the same) together with a mandatory reason, missed detections and
  false positives flags.
* Auto save to JSON after every review and export to JSON or CSV to a chosen
  file.
* Resuming previous review sessions by loading historical records on launch.

The script can be launched directly:

```bash
python compare_tool.py
```
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    # Pillow is used to handle image scaling and conversion to Tkinter images.
    from PIL import Image, ImageTk
except ImportError as exc:  # pragma: no cover - import guard
    raise SystemExit(
        "Pillow is required for this tool. Install it with `pip install Pillow`."
    ) from exc

import tkinter as tk
from tkinter import filedialog, messagebox, ttk


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------


@dataclass
class ReviewRecord:
    """Represents a single review decision for an image pair."""

    verdict: str
    reason: str
    missed_detection: bool = False
    false_detection: bool = False


@dataclass
class SessionState:
    """Wraps all persisted information for a review session."""

    v1_dir: Optional[str] = None
    v2_dir: Optional[str] = None
    records: Dict[str, ReviewRecord] = field(default_factory=dict)
    order: List[str] = field(default_factory=list)
    next_index: int = 0

    @classmethod
    def load(cls, path: Path) -> "SessionState":
        if not path.exists():
            return cls()
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            messagebox.showwarning(
                "无法读取历史记录",
                "历史记录文件已损坏，将以新的会话开始。",
            )
            return cls()

        records = {
            name: ReviewRecord(**values) for name, values in payload.get("records", {}).items()
        }

        return cls(
            v1_dir=payload.get("v1_dir"),
            v2_dir=payload.get("v2_dir"),
            records=records,
            order=payload.get("order", []),
            next_index=payload.get("next_index", 0),
        )

    def dump(self) -> Dict[str, object]:
        return {
            "v1_dir": self.v1_dir,
            "v2_dir": self.v2_dir,
            "records": {name: asdict(record) for name, record in self.records.items()},
            "order": self.order,
            "next_index": self.next_index,
        }


# ---------------------------------------------------------------------------
# GUI Application
# ---------------------------------------------------------------------------


class CompareApp(tk.Tk):
    """Main application window for the comparison tool."""

    RESULTS_FILE = Path("compare_results.json")

    def __init__(self) -> None:
        super().__init__()
        self.title("YOLO 检测结果对比工具")
        self.geometry("1400x900")

        self.session = SessionState.load(self.RESULTS_FILE)

        self.v1_dir: Optional[Path] = Path(self.session.v1_dir) if self.session.v1_dir else None
        self.v2_dir: Optional[Path] = Path(self.session.v2_dir) if self.session.v2_dir else None

        self.paired_images: List[Tuple[str, Path, Path]] = []
        self.current_index: int = 0

        # Image cache
        self._v1_original: Optional[Image.Image] = None
        self._v2_original: Optional[Image.Image] = None
        self._v1_photo: Optional[ImageTk.PhotoImage] = None
        self._v2_photo: Optional[ImageTk.PhotoImage] = None
        self.zoom_factor: float = 1.0

        self.display_mode = tk.StringVar(value="both")

        self._build_ui()

        # If session already has directories try to load them immediately.
        if self.v1_dir and self.v2_dir:
            self.load_image_pairs()

    # ------------------------------------------------------------------
    # UI setup
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(2, weight=1)

        control_frame = ttk.Frame(self)
        control_frame.grid(row=0, column=0, sticky="ew", padx=10, pady=10)
        control_frame.columnconfigure(1, weight=1)

        ttk.Label(control_frame, text="YOLO v1 目录:").grid(row=0, column=0, sticky="w")
        self.v1_path_var = tk.StringVar(value=str(self.v1_dir) if self.v1_dir else "")
        ttk.Entry(control_frame, textvariable=self.v1_path_var, width=60).grid(
            row=0, column=1, sticky="ew", padx=(5, 5)
        )
        ttk.Button(control_frame, text="选择", command=self.choose_v1_dir).grid(row=0, column=2)

        ttk.Label(control_frame, text="YOLO v2 目录:").grid(row=1, column=0, sticky="w")
        self.v2_path_var = tk.StringVar(value=str(self.v2_dir) if self.v2_dir else "")
        ttk.Entry(control_frame, textvariable=self.v2_path_var, width=60).grid(
            row=1, column=1, sticky="ew", padx=(5, 5)
        )
        ttk.Button(control_frame, text="选择", command=self.choose_v2_dir).grid(row=1, column=2)

        self.progress_var = tk.StringVar(value="未加载图片")
        ttk.Label(control_frame, textvariable=self.progress_var).grid(
            row=2, column=0, columnspan=3, sticky="w", pady=(10, 0)
        )

        mode_frame = ttk.Frame(self)
        mode_frame.grid(row=1, column=0, sticky="ew", padx=10)
        ttk.Label(mode_frame, text="显示模式:").pack(side=tk.LEFT)
        ttk.Radiobutton(mode_frame, text="双图", variable=self.display_mode, value="both", command=self.refresh_layout).pack(side=tk.LEFT)
        ttk.Radiobutton(mode_frame, text="仅 V1", variable=self.display_mode, value="v1", command=self.refresh_layout).pack(side=tk.LEFT)
        ttk.Radiobutton(mode_frame, text="仅 V2", variable=self.display_mode, value="v2", command=self.refresh_layout).pack(side=tk.LEFT)

        content_frame = ttk.Frame(self)
        content_frame.grid(row=2, column=0, sticky="nsew", padx=10)
        content_frame.columnconfigure(0, weight=1)
        content_frame.columnconfigure(1, weight=1)
        content_frame.rowconfigure(0, weight=1)

        self.v1_panel = self._build_image_panel(content_frame, "YOLO V1", 0)
        self.v2_panel = self._build_image_panel(content_frame, "YOLO V2", 1)

        nav_frame = ttk.Frame(self)
        nav_frame.grid(row=3, column=0, sticky="ew", padx=10, pady=(10, 5))
        ttk.Button(nav_frame, text="上一张", command=self.prev_image).pack(side=tk.LEFT)
        ttk.Button(nav_frame, text="下一张", command=self.next_image).pack(side=tk.LEFT, padx=(5, 0))

        info_frame = ttk.Frame(self)
        info_frame.grid(row=4, column=0, sticky="ew", padx=10)
        self.image_name_var = tk.StringVar()
        ttk.Label(info_frame, textvariable=self.image_name_var).pack(side=tk.LEFT)
        self.zoom_display = tk.StringVar(value="100%")
        ttk.Label(info_frame, textvariable=self.zoom_display).pack(side=tk.RIGHT)

        decision_frame = ttk.LabelFrame(self, text="人工判定")
        decision_frame.grid(row=5, column=0, sticky="ew", padx=10, pady=(10, 5))

        reason_frame = ttk.Frame(decision_frame)
        reason_frame.pack(fill=tk.X, padx=5, pady=5)
        ttk.Label(reason_frame, text="原因 (必填):").pack(side=tk.LEFT)
        self.reason_var = tk.StringVar()
        ttk.Entry(reason_frame, textvariable=self.reason_var).pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(5, 0))

        flags_frame = ttk.Frame(decision_frame)
        flags_frame.pack(fill=tk.X, padx=5, pady=(0, 5))
        self.missed_var = tk.BooleanVar()
        self.false_var = tk.BooleanVar()
        ttk.Checkbutton(flags_frame, text="存在漏检", variable=self.missed_var).pack(side=tk.LEFT)
        ttk.Checkbutton(flags_frame, text="存在误检", variable=self.false_var).pack(side=tk.LEFT, padx=(10, 0))

        button_frame = ttk.Frame(decision_frame)
        button_frame.pack(fill=tk.X, padx=5, pady=(0, 5))
        ttk.Button(button_frame, text="✅ v2 更好", command=lambda: self.save_decision("v2"), width=20).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(button_frame, text="✅ v1 更好", command=lambda: self.save_decision("v1"), width=20).pack(side=tk.LEFT, padx=(0, 5))
        ttk.Button(button_frame, text="⚖️ 相同或接近", command=lambda: self.save_decision("same"), width=20).pack(side=tk.LEFT)

        export_frame = ttk.Frame(self)
        export_frame.grid(row=6, column=0, sticky="ew", padx=10, pady=(0, 10))
        ttk.Button(export_frame, text="导出结果", command=self.export_results).pack(side=tk.RIGHT)

    def _build_image_panel(self, parent: ttk.Frame, title: str, column: int) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(parent, text=title)
        frame.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 10, 0))
        parent.columnconfigure(column, weight=1)

        canvas = tk.Canvas(frame, background="black")
        canvas.pack(fill=tk.BOTH, expand=True)
        canvas.bind("<ButtonPress-1>", self._start_pan)
        canvas.bind("<B1-Motion>", self._pan)
        canvas.bind("<MouseWheel>", self._zoom)
        canvas.bind("<Button-4>", self._zoom)
        canvas.bind("<Button-5>", self._zoom)

        setattr(self, f"canvas_{column}", canvas)
        return frame

    # ------------------------------------------------------------------
    # Directory handling
    # ------------------------------------------------------------------

    def choose_v1_dir(self) -> None:
        selected = filedialog.askdirectory(title="选择 YOLO v1 目录")
        if selected:
            self.v1_dir = Path(selected)
            self.v1_path_var.set(selected)
            self.load_image_pairs()

    def choose_v2_dir(self) -> None:
        selected = filedialog.askdirectory(title="选择 YOLO v2 目录")
        if selected:
            self.v2_dir = Path(selected)
            self.v2_path_var.set(selected)
            self.load_image_pairs()

    def load_image_pairs(self) -> None:
        if not (self.v1_dir and self.v2_dir):
            return

        v1_files = {path.name: path for path in self._iter_images(self.v1_dir)}
        v2_files = {path.name: path for path in self._iter_images(self.v2_dir)}

        paired = []
        for name in sorted(set(v1_files) & set(v2_files)):
            paired.append((name, v1_files[name], v2_files[name]))

        self.paired_images = paired
        if not paired:
            self.progress_var.set("未找到匹配的图片，请检查目录。")
            return

        self.session.v1_dir = str(self.v1_dir)
        self.session.v2_dir = str(self.v2_dir)
        self.session.order = [name for name, _, _ in paired]
        # 清理与当前会话无关的历史记录
        self.session.records = {
            name: record for name, record in self.session.records.items() if name in self.session.order
        }
        self._update_next_index()

        self.current_index = min(self.session.next_index, len(self.paired_images) - 1)
        self.progress_var.set(f"已匹配 {len(self.paired_images)} 张图片")
        self.show_image(self.current_index)

    @staticmethod
    def _iter_images(directory: Path) -> List[Path]:
        exts = {".jpg", ".jpeg", ".png", ".bmp", ".gif", ".tiff"}
        return [path for path in directory.iterdir() if path.suffix.lower() in exts]

    # ------------------------------------------------------------------
    # Image handling
    # ------------------------------------------------------------------

    def show_image(self, index: int) -> None:
        if not self.paired_images:
            return

        index = max(0, min(index, len(self.paired_images) - 1))
        self.current_index = index

        name, v1_path, v2_path = self.paired_images[index]
        self.image_name_var.set(f"当前图片: {name} ({index + 1}/{len(self.paired_images)})")
        self.progress_var.set(f"进度: {index + 1} / {len(self.paired_images)}")

        self._v1_original = Image.open(v1_path)
        self._v2_original = Image.open(v2_path)

        self.zoom_factor = 1.0
        self._render_images()
        self._load_existing_record(name)

    def _render_images(self) -> None:
        if not (self._v1_original and self._v2_original):
            return

        for idx, (original, canvas) in enumerate(
            [
                (self._v1_original, self.canvas_0),
                (self._v2_original, self.canvas_1),
            ]
        ):
            if self.display_mode.get() == "v1" and idx == 1:
                canvas.delete("all")
                continue
            if self.display_mode.get() == "v2" and idx == 0:
                canvas.delete("all")
                continue

            width = int(original.width * self.zoom_factor)
            height = int(original.height * self.zoom_factor)
            if width <= 0 or height <= 0:
                continue
            resized = original.resize((width, height), Image.LANCZOS)
            photo = ImageTk.PhotoImage(resized)

            canvas.delete("all")
            canvas.config(scrollregion=(0, 0, width, height))
            canvas.create_image(0, 0, anchor=tk.NW, image=photo)
            canvas.image = photo  # type: ignore[attr-defined]

            canvas.xview_moveto(0)
            canvas.yview_moveto(0)

            if idx == 0:
                self._v1_photo = photo
            else:
                self._v2_photo = photo

        self.zoom_display.set(f"{int(self.zoom_factor * 100)}%")

    def refresh_layout(self) -> None:
        mode = self.display_mode.get()
        if mode == "both":
            self.v1_panel.grid()
            self.v2_panel.grid()
        elif mode == "v1":
            self.v1_panel.grid()
            self.v2_panel.grid_remove()
        else:
            self.v1_panel.grid_remove()
            self.v2_panel.grid()

        self._render_images()

    def _start_pan(self, event: tk.Event) -> None:
        canvas: tk.Canvas = event.widget  # type: ignore[assignment]
        canvas.scan_mark(event.x, event.y)

    def _pan(self, event: tk.Event) -> None:
        canvas: tk.Canvas = event.widget  # type: ignore[assignment]
        canvas.scan_dragto(event.x, event.y, gain=1)

    def _zoom(self, event: tk.Event) -> None:
        if not self.paired_images:
            return

        delta = 0
        if event.num in (4,):  # type: ignore[attr-defined]
            delta = 1
        elif event.num in (5,):  # type: ignore[attr-defined]
            delta = -1
        elif event.delta > 0:
            delta = 1
        elif event.delta < 0:
            delta = -1

        if delta == 0:
            return

        new_zoom = self.zoom_factor * (1.1 if delta > 0 else 0.9)
        self.zoom_factor = max(0.1, min(new_zoom, 5.0))
        self._render_images()

    # ------------------------------------------------------------------
    # Navigation
    # ------------------------------------------------------------------

    def prev_image(self) -> None:
        if self.current_index > 0:
            self.show_image(self.current_index - 1)

    def next_image(self) -> None:
        if self.current_index < len(self.paired_images) - 1:
            self.show_image(self.current_index + 1)

    # ------------------------------------------------------------------
    # Decisions and persistence
    # ------------------------------------------------------------------

    def _load_existing_record(self, name: str) -> None:
        record = self.session.records.get(name)
        if record:
            self.reason_var.set(record.reason)
            self.missed_var.set(record.missed_detection)
            self.false_var.set(record.false_detection)
        else:
            self.reason_var.set("")
            self.missed_var.set(False)
            self.false_var.set(False)

    def save_decision(self, verdict: str) -> None:
        if not self.paired_images:
            return

        reason = self.reason_var.get().strip()
        if not reason:
            messagebox.showerror("原因必填", "请填写判定原因后再保存。")
            return

        name, _, _ = self.paired_images[self.current_index]
        record = ReviewRecord(
            verdict=verdict,
            reason=reason,
            missed_detection=self.missed_var.get(),
            false_detection=self.false_var.get(),
        )
        self.session.records[name] = record

        self._update_next_index()

        self._save_session()
        self.next_image()

    def _save_session(self) -> None:
        payload = self.session.dump()
        self.RESULTS_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _update_next_index(self) -> None:
        for idx, name in enumerate(self.session.order):
            if name not in self.session.records:
                self.session.next_index = idx
                return
        if self.session.order:
            self.session.next_index = len(self.session.order) - 1
        else:
            self.session.next_index = 0

    def export_results(self) -> None:
        if not self.session.records:
            messagebox.showinfo("暂无数据", "没有可导出的结果。")
            return

        filename = filedialog.asksaveasfilename(
            title="导出结果",
            defaultextension=".json",
            filetypes=[("JSON 文件", "*.json"), ("CSV 文件", "*.csv")],
        )
        if not filename:
            return

        path = Path(filename)
        if path.suffix.lower() == ".csv":
            self._export_csv(path)
        else:
            self._export_json(path)
        messagebox.showinfo("导出完成", f"结果已导出至 {path}")

    def _export_json(self, path: Path) -> None:
        payload = self.session.dump()
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _export_csv(self, path: Path) -> None:
        fieldnames = [
            "image_name",
            "verdict",
            "reason",
            "missed_detection",
            "false_detection",
        ]
        with path.open("w", encoding="utf-8", newline="") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            for image_name in self.session.order:
                record = self.session.records.get(image_name)
                if not record:
                    continue
                writer.writerow(
                    {
                        "image_name": image_name,
                        "verdict": record.verdict,
                        "reason": record.reason,
                        "missed_detection": "是" if record.missed_detection else "否",
                        "false_detection": "是" if record.false_detection else "否",
                    }
                )


def main() -> None:
    app = CompareApp()
    app.mainloop()


if __name__ == "__main__":
    main()

