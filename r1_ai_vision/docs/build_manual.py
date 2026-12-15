#!/usr/bin/env python3
"""Build docs/R1_AI_Vision_Master_Guide.pdf from the real project files.

    python docs/build_manual.py

Every code listing is read from disk at build time, so rebuild this PDF after
changing any source file. Requires reportlab (already pulled in by the venv).
"""

from __future__ import annotations

import datetime
import html
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageBreak,
    PageTemplate,
    Paragraph,
    Preformatted,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import HRFlowable
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent / "R1_AI_Vision_Master_Guide.pdf"
STAMP = datetime.date.today().strftime("%d %B %Y")

NAVY = colors.HexColor("#12315a")
BLUE = colors.HexColor("#1b5e9e")
GREY = colors.HexColor("#5a6572")
LIGHT = colors.HexColor("#f2f5f8")
GRID = colors.HexColor("#c8d2dc")
WARM = colors.HexColor("#fff6e5")
GREEN = colors.HexColor("#eaf5ea")

CONTENT_WIDTH = 174 * mm

STYLES = {
    "Title": ParagraphStyle(
        "Title", fontName="Helvetica-Bold", fontSize=30, leading=36,
        textColor=NAVY, alignment=TA_LEFT, spaceAfter=6,
    ),
    "Subtitle": ParagraphStyle(
        "Subtitle", fontName="Helvetica", fontSize=14, leading=20,
        textColor=GREY, spaceAfter=4,
    ),
    "H1": ParagraphStyle(
        "H1", fontName="Helvetica-Bold", fontSize=19, leading=23,
        textColor=NAVY, spaceBefore=16, spaceAfter=7,
    ),
    "H1x": ParagraphStyle(
        "H1x", fontName="Helvetica-Bold", fontSize=19, leading=23,
        textColor=NAVY, spaceBefore=0, spaceAfter=7,
    ),
    "H2": ParagraphStyle(
        "H2", fontName="Helvetica-Bold", fontSize=12.5, leading=16,
        textColor=BLUE, spaceBefore=12, spaceAfter=4,
    ),
    "H3": ParagraphStyle(
        "H3", fontName="Helvetica-Bold", fontSize=10.5, leading=14,
        textColor=NAVY, spaceBefore=8, spaceAfter=3,
    ),
    "Body": ParagraphStyle(
        "Body", fontName="Helvetica", fontSize=9.8, leading=14.2,
        textColor=colors.HexColor("#20262c"), spaceAfter=6,
    ),
    "Small": ParagraphStyle(
        "Small", fontName="Helvetica", fontSize=8.6, leading=12,
        textColor=GREY, spaceAfter=4,
    ),
    "Bullet": ParagraphStyle(
        "Bullet", fontName="Helvetica", fontSize=9.8, leading=13.6,
        leftIndent=12, bulletIndent=2, spaceAfter=2.5,
    ),
    "Caption": ParagraphStyle(
        "Caption", fontName="Helvetica-Oblique", fontSize=8.4, leading=11,
        textColor=GREY, spaceBefore=2, spaceAfter=3,
    ),
    "Code": ParagraphStyle(
        "Code", fontName="Courier", fontSize=7.35, leading=8.75,
        textColor=colors.HexColor("#101820"), spaceAfter=6,
    ),
    "Cell": ParagraphStyle(
        "Cell", fontName="Helvetica", fontSize=8.4, leading=11.2,
        textColor=colors.HexColor("#20262c"),
    ),
    "CellHead": ParagraphStyle(
        "CellHead", fontName="Helvetica-Bold", fontSize=8.4, leading=11.2,
        textColor=colors.white,
    ),
    "CellMono": ParagraphStyle(
        "CellMono", fontName="Courier", fontSize=7.3, leading=9.8,
        textColor=colors.HexColor("#101820"),
    ),
    "TOC1": ParagraphStyle(
        "TOC1", fontName="Helvetica-Bold", fontSize=10.2, leading=16,
        textColor=NAVY, spaceBefore=3,
    ),
    "TOC2": ParagraphStyle(
        "TOC2", fontName="Helvetica", fontSize=8.8, leading=12.4,
        leftIndent=16, firstLineIndent=-8, textColor=GREY,
    ),
}


def esc(text: str) -> str:
    return html.escape(str(text), quote=False)


def mono(text: str, size: float = 8.2) -> str:
    return f'<font face="Courier" size="{size}">{esc(text)}</font>'


def p(text: str, style: str = "Body") -> Paragraph:
    return Paragraph(text, STYLES[style])


def bullets(items: list[str]) -> list[Paragraph]:
    return [Paragraph(esc(item), STYLES["Bullet"], bulletText="\u2022") for item in items]


def h1(text: str) -> Paragraph:
    return Paragraph(esc(text), STYLES["H1"])


def h2(text: str) -> Paragraph:
    return Paragraph(esc(text), STYLES["H2"])


def h3(text: str) -> Paragraph:
    return Paragraph(esc(text), STYLES["H3"])


def note(text: str, kind: str = "Note", fill=WARM) -> Table:
    box = Table(
        [[Paragraph(f"<b>{esc(kind)}:</b> {text}", STYLES["Body"])]],
        colWidths=[CONTENT_WIDTH],
    )
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), fill),
        ("BOX", (0, 0), (-1, -1), 0.6, GRID),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return box


def wrap_code(text: str, width: int = 100) -> str:
    """Wrap long source lines so every line fits the PDF frame."""
    out: list[str] = []
    for line in text.replace("\t", "    ").splitlines():
        while len(line) > width:
            cut = line.rfind(" ", 0, width)
            if cut < width // 2:
                cut = width
            out.append(line[:cut].rstrip())
            line = "    " + line[cut:].lstrip()
        out.append(line)
    return "\n".join(out)


def code(text: str, caption: str | None = None) -> list:
    parts: list = []
    if caption:
        parts.append(Paragraph(esc(caption), STYLES["Caption"]))
    parts.append(Preformatted(wrap_code(text), STYLES["Code"]))
    return parts


def code_file(relpath: str, caption: str | None = None) -> list:
    path = ROOT / relpath
    text = path.read_text(encoding="utf-8")
    lines = len(text.splitlines())
    label = caption or f"{relpath}  ({lines} lines)"
    return code(text, label)


def make_table(
    headers: list[str],
    rows: list[list],
    widths_mm: list[float],
    mono_cols: tuple[int, ...] = (),
) -> Table:
    data: list[list] = [[Paragraph(f"<b>{esc(h)}</b>", STYLES["CellHead"]) for h in headers]]
    for row in rows:
        cells = []
        for i, value in enumerate(row):
            style = STYLES["CellMono"] if i in mono_cols else STYLES["Cell"]
            cells.append(value if isinstance(value, Paragraph) else Paragraph(esc(value), style))
        data.append(cells)

    table = Table(data, colWidths=[w * mm for w in widths_mm], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.45, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("LEFTPADDING", (0, 0), (-1, -1), 4.5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4.5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return table


class Manual(BaseDocTemplate):
    def __init__(self, filename: str, **kwargs) -> None:
        super().__init__(filename, **kwargs)
        frame = Frame(
            self.leftMargin, self.bottomMargin, self.width, self.height, id="body"
        )
        self.addPageTemplates([
            PageTemplate(id="page", frames=[frame], onPage=self._decorate)
        ])
        self.toc = TableOfContents()
        self.toc.levelStyles = [STYLES["TOC1"], STYLES["TOC2"]]
        self.toc.dotsMinLevel = 0

    def _decorate(self, canvas, doc) -> None:
        canvas.saveState()
        if doc.page > 1:
            width, height = A4
            canvas.setStrokeColor(GRID)
            canvas.setLineWidth(0.5)
            canvas.line(doc.leftMargin, height - 13 * mm, width - doc.rightMargin, height - 13 * mm)
            canvas.setFont("Helvetica", 7.6)
            canvas.setFillColor(GREY)
            canvas.drawString(doc.leftMargin, height - 10.5 * mm, "R1 AI Vision - Ubuntu Master Guide")
            canvas.drawRightString(width - doc.rightMargin, height - 10.5 * mm, "Unitree R1 / binocular")
            canvas.line(doc.leftMargin, 13 * mm, width - doc.rightMargin, 13 * mm)
            canvas.drawString(doc.leftMargin, 8.5 * mm, "R1 AI Vision 1.1")
            canvas.drawRightString(width - doc.rightMargin, 8.5 * mm, f"Page {doc.page}")
        canvas.restoreState()

    def afterFlowable(self, flowable) -> None:
        if isinstance(flowable, Paragraph):
            text = flowable.getPlainText()
            if flowable.style.name == "H1":
                self.notify("TOCEntry", (0, text, self.page))
            elif flowable.style.name == "H2":
                self.notify("TOCEntry", (1, text, self.page))


def cover(story: list) -> None:
    story.append(Spacer(1, 38 * mm))
    story.append(p("R1 AI Vision", "Title"))
    story.append(p("Master build guide for Ubuntu and the Unitree R1", "Subtitle"))
    story.append(Spacer(1, 5 * mm))
    story.append(HRFlowable(width="100%", thickness=1.4, color=BLUE))
    story.append(Spacer(1, 7 * mm))
    story.append(p(
        "A complete, self-contained blueprint: every source file, every command, "
        "the binocular camera setup, the depth panel, and the Windows-to-Ubuntu "
        "migration path for the R1. Recreate the project by hand from this document, "
        "or copy the listed files and run it.",
        "Body",
    ))
    story.append(Spacer(1, 8 * mm))

    facts = [
        ["Document", "R1 AI Vision - Master Guide"],
        ["Version", "1.1 - binocular / stereo edition"],
        ["Built", STAMP],
        ["Target OS", "Ubuntu 22.04 / 24.04 (also Windows 10/11)"],
        ["Python", "3.10 - 3.12 (3.11 recommended)"],
        ["Cameras", "1 or 2 USB/UVC cameras, side-by-side stereo, RTSP/MJPEG, R1 WebRTC"],
        ["Robot", "Unitree R1 head camera (WebRTC SDK or LAN bridge)"],
        ["Contents", "Guide, full source listings, commands, tests, troubleshooting"],
    ]
    table = Table(
        [[Paragraph(f"<b>{esc(a)}</b>", STYLES["Cell"]),
          Paragraph(esc(b), STYLES["Cell"])] for a, b in facts],
        colWidths=[38 * mm, 136 * mm],
    )
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -2), 0.35, GRID),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(table)
    story.append(Spacer(1, 12 * mm))
    story.append(note(
        "Never commit, screenshot or share UNITREE_AES_KEY. It is read from the "
        "environment only. The document and code in this guide contain no key.",
        kind="Safety",
        fill=GREEN,
    ))
    story.append(Spacer(1, 18 * mm))
    story.append(p("Read section 4 first on a fresh Ubuntu machine, then section 12 "
                   "as the rebuild checklist. Section 13 contains every file in full.", "Small"))


def section_overview(story: list) -> None:
    story.append(h1("1. What this project does"))
    story.append(p(
        "R1 AI Vision reads a camera, finds objects with YOLO and classifies their "
        "colour in HSV space, then draws boxes, labels and an FPS counter. The same "
        "pipeline runs on a laptop webcam, a recorded clip, a LAN stream, the Unitree "
        "R1 head camera, and a binocular rig. On Ubuntu the binocular rig can show "
        "left, right and a live disparity (depth) panel.",
    ))
    story.append(Preformatted(wrap_code(
        "  camera source(s)              detection                    output\n"
        "  ---------------               ---------                    ------\n"
        "  webcam / device  --\\\n"
        "  stereo pair       >-- StereoCamera -- VisionPipeline -- annotated frame\n"
        "  video / stream   --/       (optional)     YOLO + HSV        + console / JSON\n"
        "  R1 WebRTC / split stereo                                   + MP4 recording"
    ), STYLES["Code"]))
    story.append(h2("Features"))
    story.extend(bullets([
        "Monocular and binocular sources behind one read() contract.",
        "Side-by-side preview: left | right | colourised depth map.",
        "YOLO object detection with an optional import; colour-only mode still works.",
        "HSV colour voting across frames so a single bad frame cannot flip a label.",
        "Ubuntu V4L2 device paths, camera index probing and video-group permissions.",
        "R1 WebRTC camera, plus RTSP/MJPEG streams for the Ubuntu bridge.",
        "Offline self-test, colour benchmark, JSON lines, headless mode, MP4 recording.",
    ]))

    story.append(h2("Document map"))
    story.append(make_table(
        ["Section", "Use it for"],
        [
            ["1. Overview", "Purpose, architecture and feature list"],
            ["2. Requirements", "Hardware, OS and Python versions"],
            ["3. File structure", "Every file and what it owns"],
            ["4. Ubuntu setup", "A fresh machine to a passing self-test"],
            ["5. Running", "Copy-paste commands for every source"],
            ["6. Binocular setup", "Two cameras, split stereo, depth tuning"],
            ["7. Unitree R1", "WebRTC, environment variables, LAN bridge"],
            ["8. Reference", "All CLI flags and environment variables"],
            ["9. How it works", "Camera contract, colour maths, stereo depth"],
            ["10. Tests", "Self-test, benchmark, expected numbers"],
            ["11. Troubleshooting", "Camera, colour, depth and robot problems"],
            ["12. Rebuild checklist", "Manual recreation on Ubuntu"],
            ["13. Source code", "Complete listings, file by file"],
        ],
        [42, 132],
    ))


def section_requirements(story: list) -> None:
    story.append(h1("2. Requirements"))
    story.append(make_table(
        ["Item", "Minimum", "Notes"],
        [
            ["Operating system", "Ubuntu 22.04 LTS", "24.04 also works; Windows 10/11 supported"],
            ["Python", "3.10", "3.11 or 3.12 recommended"],
            ["RAM", "8 GB", "16 GB if Ultralytics/PyTorch runs on CPU"],
            ["Camera", "1 UVC webcam", "2 identical cameras for binocular depth"],
            ["Disk", "2 GB free", "PyTorch adds roughly 2 GB on first install"],
            ["Robot (optional)", "Unitree R1", "WebRTC SDK or a LAN MJPEG/RTSP bridge"],
            ["GPU (optional)", "NVIDIA + CUDA", "YOLO runs much faster; CPU is fine for demos"],
        ],
        [38, 40, 96],
    ))
    story.append(Spacer(1, 3 * mm))
    story.append(note(
        "Binocular depth works best with two identical, rigidly mounted cameras at "
        "the same resolution and frame rate. Mixed models still run, but the depth "
        "panel will be noisy. Colour detection does not need stereo at all.",
        kind="Stereo tip",
        fill=LIGHT,
    ))


def section_structure(story: list) -> None:
    story.append(h1("3. File structure"))
    tree = """r1_ai_vision/
|-- app.py                  main realtime app (CLI)
|-- camera_test.py          minimal live-feed check
|-- selftest.py             offline tests, no camera needed
|-- accuracy_test.py        synthetic colour benchmark
|-- requirements.txt        opencv-python + numpy (ultralytics optional)
|-- run_live.cmd            Windows one-click launcher
|-- run_live.sh             Ubuntu single-camera launcher
|-- run_stereo.sh           Ubuntu binocular launcher (left | right | depth)
|-- setup_ubuntu.sh         Ubuntu one-time installer
|-- .gitattributes          keeps shell scripts LF and .cmd CRLF
|-- .gitignore
|-- vision/
|   |-- __init__.py         public exports
|   |-- cameras.py          webcam/video/stream/robot/stereo/synthetic + factory
|   |-- colors.py           HSV ranges, masks, dominant colour
|   |-- detector.py         YOLO wrapper (optional import) + ROI crop
|   `-- pipeline.py         frame -> detections -> annotated frame
`-- docs/
    |-- R1_AI_Vision_Master_Guide.pdf   this document
    `-- build_manual.py                regenerates this PDF from source
"""
    story.append(Preformatted(tree, STYLES["Code"]))
    story.append(make_table(
        ["File", "Responsibility"],
        [
            ["app.py", "Argument parsing, camera lifecycle, preview window, recording, JSON logging, stereo panel layout."],
            ["vision/cameras.py", "All frame sources, device probing, webcam cache, stereo pair/split, SGBM depth, factory."],
            ["vision/colors.py", "HSV ranges, masks, coverage and saturation/value-weighted evidence."],
            ["vision/detector.py", "Ultralytics wrapper with optional import, warm-up, Detection dataclass, ROI crop."],
            ["vision/pipeline.py", "FPS smoothing, per-object colour sampling, temporal colour vote, drawing."],
            ["selftest.py", "Offline checks for colour, smoothing, camera specs, stereo, pipeline and YOLO."],
            ["accuracy_test.py", "Synthetic benchmark comparing old/weighted/centre colour classification."],
            ["camera_test.py", "Small standalone live window to confirm a camera works."],
            ["run_stereo.sh", "Uses LEFT/RIGHT/DEPTH environment variables and runs the binocular view."],
            ["setup_ubuntu.sh", "Installs apt packages, creates the venv, installs Python deps, adds the video group."],
        ],
        [42, 132],
        mono_cols=(0,),
    ))


def section_ubuntu(story: list) -> None:
    story.append(h1("4. Ubuntu setup from a fresh machine"))
    story.append(p(
        "These steps were written for a clean Ubuntu 22.04/24.04 install. Run them "
        "as your normal user (the one that will use the cameras), not as root. The "
        "project can live anywhere; the examples use ~/r1_ai_vision.",
    ))

    story.append(h2("4.1 Install the system packages"))
    story.extend(code("""sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip v4l-utils \\
  libgl1 libglib2.0-0 ffmpeg""", "Terminal - apt packages"))
    story.append(p(
        "v4l-utils provides v4l2-ctl for camera discovery. libgl1 and libglib2.0-0 "
        "let OpenCV open a window. ffmpeg is used for the optional LAN bridge.",
    ))

    story.append(h2("4.2 Copy the project"))
    story.extend(code("""# Option A: from a git remote
git clone <your-repo-url> ~/r1_ai_vision
cd ~/r1_ai_vision

# Option B: from another PC
scp -r r1_ai_vision user@ubuntu-pc:~/
cd ~/r1_ai_vision""", "Terminal - obtain the files"))

    story.append(h2("4.3 Create the virtual environment"))
    story.extend(code("""python3 -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install ultralytics              # object detection (optional but recommended)""",
                      "Terminal - Python environment"))
    story.append(note(
        "Ultralytics pulls PyTorch. On a slow link this can take several minutes. "
        "If you only need colour detection, skip it; the app prints a note and "
        "continues in colour-only mode.",
        kind="Install time",
        fill=LIGHT,
    ))

    story.append(h2("4.4 Camera discovery and permissions"))
    story.extend(code("""v4l2-ctl --list-devices
v4l2-ctl -d /dev/video0 --list-formats-ext
python app.py --list-cameras""", "Terminal - discover cameras"))
    story.append(p(
        "On many laptops /dev/video0 is the camera and /dev/video1 is a metadata "
        "node; a second camera can be /dev/video2 or /dev/video4. The app's "
        "--list-cameras probes indices 0-4 and marks which ones deliver a real image. "
        "For explicit device nodes use --left device:/dev/video0 --right device:/dev/video4.",
    ))
    story.extend(code("""sudo usermod -aG video "$USER"
# log out and back in (or run: newgrp video) for the group change to apply""",
                      "Terminal - camera permissions"))

    story.append(h2("4.5 Verify without hardware"))
    story.extend(code("""python selftest.py""", "Terminal - offline self-test"))
    story.append(p(
        "Expected ending: All checks passed. This exercises colour classification, "
        "camera spec parsing, the synthetic pipeline, the stereo split and depth "
        "map, and YOLO if it is installed. Section 10 lists the full expected output.",
    ))

    story.append(h2("4.6 First live run"))
    story.extend(code("""./run_live.sh
# or explicitly:
python app.py --source webcam --topmost""", "Terminal - first live preview"))
    story.append(p(
        "Press q or Esc in the preview window to stop. If the window is hidden "
        "behind other apps, use Alt-Tab; --topmost keeps it in front.",
    ))


def section_running(story: list) -> None:
    story.append(h1("5. Running the app"))
    story.append(p(
        "All commands assume you are in the project root. The shell launchers use "
        "venv/bin/python automatically when the virtual environment exists; plain "
        "python or python3 commands need the venv active (source venv/bin/activate). "
        "The scripts only wrap the same app.py, so any extra flag can be appended.",
    ))
    story.append(make_table(
        ["Task", "Command"],
        [
            ["Mono webcam (Linux)", "./run_live.sh"],
            ["Mono webcam (Windows)", "run_live.cmd"],
            ["Colour only, fast", "python app.py --no-yolo"],
            ["Second camera", "SOURCE=webcam:2 ./run_live.sh"],
            ["Explicit device node", "python app.py --source device:/dev/video2"],
            ["Recorded clip", "python app.py --source video:clip.mp4"],
            ["No hardware (synthetic)", "python app.py --source test"],
            ["Binocular + depth", "./run_stereo.sh"],
            ["Binocular, explicit", "python app.py --source stereo --left device:/dev/video0 --right device:/dev/video4 --depth"],
            ["Side-by-side R1 stream", "python app.py --source stereo-split:robot --depth"],
            ["R1 camera", "python app.py --source robot"],
            ["LAN stream", "python app.py --source stream:http://PC2:8080/left"],
            ["Save annotated MP4", "python app.py --record out.mp4"],
            ["JSON lines", "python app.py --json"],
            ["Headless, 100 frames", "python app.py --headless --frames 100"],
            ["List camera indices", "python app.py --list-cameras"],
            ["Pinned bigger window", "python app.py --topmost --window-size 1280x720"],
        ],
        [48, 126],
        mono_cols=(1,),
    ))
    story.append(Spacer(1, 3 * mm))
    story.append(p(
        "Console output is printed once per --log-interval seconds. With YOLO and "
        "colour the lines look like the block below; with no detections the app "
        "reports the dominant colour of the whole frame instead.",
    ))
    story.extend(code("""--- frame 87 | 24.1 FPS
    Object: bottle      | Colour: Red      | Confidence: 0.94
    Object: cup         | Colour: Blue     | Confidence: 0.89""",
                      "Console - sample result lines"))
    story.append(p(
        "The preview shows boxes coloured to match the detected object colour, the "
        "label, and the smoothed FPS. In stereo mode the left panel is annotated, "
        "the middle panel is the right camera, and --depth adds a third panel.",
    ))


def section_stereo(story: list) -> None:
    story.append(h1("6. Binocular camera setup"))
    story.append(p(
        "The stereo layer is deliberately thin: a StereoCamera wraps either two "
        "independent sources or one source that already contains a side-by-side "
        "image. Everything downstream still receives a normal BGR frame.",
    ))
    story.append(Preformatted(wrap_code(
        "  left source  --\\\n"
        "                  >-- StereoCamera.read_pair() --> (left, right)\n"
        "  right source --/                                 |\n"
        "                                                   +--> depth_map() --> SGBM\n"
        "                                                   +--> read() --> left | right"
    ), STYLES["Code"]))

    story.append(h2("6.1 Two-camera mode"))
    story.extend(code("""# Defaults: left webcam:0, right webcam:2
./run_stereo.sh

# Same thing, spelled out:
python app.py --source stereo --left webcam:0 --right webcam:2 --depth

# Linux device nodes (recommended when indices are ambiguous):
LEFT=device:/dev/video0 RIGHT=device:/dev/video4 ./run_stereo.sh

# Network cameras:
python app.py --source stereo \\
  --left stream:http://PC2:8080/left \\
  --right stream:http://PC2:8080/right --depth""", "Commands - two independent cameras"))
    story.append(p(
        "The left frame drives object detection and colour logging. The right frame "
        "is display-only. This keeps the CPU cost close to monocular mode and means "
        "a slightly different right camera cannot confuse the detector.",
    ))

    story.append(h2("6.2 Side-by-side (split) mode"))
    story.append(p(
        "If the camera or bridge already delivers one image with the left eye on the "
        "left half and the right eye on the right half, use stereo-split. The frame "
        "is split exactly down the middle.",
    ))
    story.extend(code("""python app.py --source stereo-split:test --depth
python app.py --source stereo-split:robot --depth
python app.py --source stereo-split:stream:http://PC2:8080/video --depth""",
                      "Commands - one wide stereo frame"))
    story.append(note(
        "stereo:robot is shorthand for the same split behaviour. Use stereo-split: "
        "when you want it to be explicit in logs and shell history.",
        kind="Shorthand",
        fill=LIGHT,
    ))

    story.append(h2("6.3 The depth panel"))
    story.extend(bullets([
        "OpenCV StereoSGBM computes disparity from the left/right grayscale pair.",
        "The result is normalised and colour-mapped: blue/green is far, red is near.",
        "--num-disparities controls the search range. It is rounded to a multiple of 16 and capped below the image width.",
        "Start with 64 for 640x480 and 128 for 1280x720 when the scene is deep.",
        "Depth is computed only when the window or a recording needs it, so --headless --frames runs stay fast.",
        "Use --window-size auto (or a wide size such as 1800x500) to see all three panels comfortably.",
    ]))
    story.extend(code("""python app.py --source stereo:0,2 --depth --num-disparities 128
DEPTH=0 ./run_stereo.sh                 # side-by-side only, no depth panel""",
                      "Commands - depth tuning"))

    story.append(h2("6.4 Calibration and accuracy"))
    story.append(p(
        "The current build computes raw disparity, which is enough for a relative "
        "near/far demo. For metric depth (metres), calibrate the pair with OpenCV's "
        "stereoCalibrate, rectify both images, then feed the rectified frames to "
        "SGBM. The cleaner architecture is to add a tiny calibration wrapper around "
        "StereoCamera.read_pair() that applies cv2.remap with the saved maps.",
    ))
    story.append(note(
        "Practical checklist: rigid mount, identical resolution and FPS, no digital "
        "zoom, plenty of light, textured scene. Flat white walls produce no usable "
        "disparity. Keep the cameras level and separated by 6-12 cm for a small rig.",
        kind="Depth quality",
        fill=LIGHT,
    ))


def section_r1(story: list) -> None:
    story.append(h1("7. Unitree R1 camera"))
    story.append(h2("7.1 WebRTC path"))
    story.append(p(
        "The R1 head camera is reached through the community WebRTC SDK. The import "
        "is lazy: a PC without the SDK still runs the webcam path. Connection "
        "details come from the environment; never hard-code the AES key.",
    ))
    story.extend(code("""pip install "unitree-webrtc-sdk[video]"

export UNITREE_ROBOT_IP="192.168.123.161"     # your real R1 IP
export UNITREE_AES_KEY="your_32_char_key"     # keep this out of git
export UNITREE_ROBOT="R1"

python app.py --source robot
python app.py --source stereo-split:robot --depth""",
                      "Terminal - R1 over WebRTC"))
    story.append(note(
        "If the WebRTC SDK fails on Ubuntu (native PyAV/WebRTC wheels vary by "
        "distribution), use the LAN bridge below. The app can also fall back "
        "automatically: set R1_STREAM_URL and keep --source robot.",
        kind="If WebRTC fails",
        fill=WARM,
    ))

    story.append(h2("7.2 Ubuntu LAN bridge"))
    story.append(p(
        "Run one ffmpeg per eye on the machine that has the cameras (PC2), then "
        "point Windows or another Ubuntu box at the two URLs. Each ffmpeg process "
        "serves one client, which is exactly what the stereo app needs.",
    ))
    story.extend(code("""# On PC2, with the left and right cameras at /dev/video0 and /dev/video4:
ffmpeg -f v4l2 -i /dev/video0 -c:v mjpeg -q:v 5 -listen 1 http://0.0.0.0:8080/left
ffmpeg -f v4l2 -i /dev/video4 -c:v mjpeg -q:v 5 -listen 1 http://0.0.0.0:8080/right""",
                      "Terminal - MJPEG bridge, two processes"))
    story.extend(code("""python app.py --source stereo \\
  --left stream:http://PC2:8080/left \\
  --right stream:http://PC2:8080/right --depth""",
                      "Terminal - consume the bridge"))
    story.append(p(
        "For a single side-by-side R1 stream, expose one URL and use "
        "stereo-split:stream:http://PC2:8080/video. For RTSP, put the URL after "
        "stream: and the same code path is used.",
    ))

    story.append(h2("7.3 Network checklist"))
    story.extend(bullets([
        "PC and R1 / PC2 on the same subnet; ping the robot IP first.",
        "Robot camera service running and not already paired to another client.",
        "UNITREE_ROBOT_IP and UNITREE_AES_KEY exported in the same shell as the app.",
        "Firewall allows the stream port (8080 for the MJPEG bridge, 8554 for RTSP).",
        "On Windows, allow Python through the private-network firewall prompt.",
    ]))


def section_reference(story: list) -> None:
    story.append(h1("8. Command and environment reference"))
    story.append(h2("8.1 CLI flags"))
    story.append(make_table(
        ["Flag", "Default", "Meaning"],
        [
            ["--source", "webcam", "webcam | webcam:N | device:path | stereo | stereo:A,B | stereo-split:X | video:file | stream:url | robot | test"],
            ["--left", "webcam:0", "Left camera for --source stereo"],
            ["--right", "webcam:1", "Right camera for --source stereo"],
            ["--depth", "off", "Add the SGBM depth panel (stereo sources only)"],
            ["--num-disparities", "64", "Disparity search levels; rounded to a multiple of 16"],
            ["--model", "yolo11n.pt", "YOLO weights file or path"],
            ["--no-yolo", "off", "Colour detection only"],
            ["--conf", "0.4", "YOLO confidence floor"],
            ["--imgsz", "640", "YOLO inference size"],
            ["--min-color", "0.12", "Minimum colour coverage inside a box (0-1)"],
            ["--width", "1280", "Requested capture width"],
            ["--height", "720", "Requested capture height"],
            ["--frames", "0", "Stop after N frames (0 = unlimited)"],
            ["--headless", "off", "No preview window"],
            ["--topmost", "off", "Keep the preview window above other apps"],
            ["--window-size", "960x540", "Preview size, or auto"],
            ["--record", "none", "Save the annotated view to an MP4"],
            ["--json", "off", "Print one JSON object per log interval"],
            ["--log-interval", "1.0", "Seconds between console result lines"],
            ["--list-cameras", "off", "Probe indices 0-4 and exit"],
        ],
        [34, 24, 116],
        mono_cols=(0,),
    ))

    story.append(h2("8.2 Environment variables"))
    story.append(make_table(
        ["Variable", "Used for"],
        [
            ["UNITREE_ROBOT_IP", "R1 address for the WebRTC SDK"],
            ["UNITREE_AES_KEY", "R1 authentication key; environment only, never commit"],
            ["UNITREE_ROBOT", "Robot model name (default R1)"],
            ["R1_STREAM_URL", "Fallback URL if the WebRTC SDK is unavailable"],
            ["R1VISION_WEBCAM_BACKEND", "Windows: MSMF; Linux: ANY (default V4L2)"],
            ["LEFT / RIGHT", "Camera specs read by run_stereo.sh"],
            ["DEPTH", "Set to 0 to disable the depth panel in run_stereo.sh"],
            ["SOURCE", "Camera spec read by run_live.sh"],
            ["XDG_CACHE_HOME", "Where the chosen webcam index is cached on Linux"],
        ],
        [46, 128],
        mono_cols=(0,),
    ))


def section_how(story: list) -> None:
    story.append(h1("9. How the code works"))
    story.append(h2("9.1 The camera contract"))
    story.append(p(
        "Every source implements open(), read(), release(), describe() and the "
        "context-manager protocol. read() returns a BGR numpy array or None when no "
        "frame is ready. StereoCamera adds read_pair() and depth_map(); the app "
        "checks for read_pair() to decide whether to build the multi-panel view. "
        "This is why the webcam, file, stream, robot and stereo paths need no "
        "changes in the detector or pipeline.",
    ))

    story.append(h2("9.2 Colour classification"))
    story.append(p(
        "Frames are converted to HSV once. Coverage is the plain share of pixels "
        "inside each colour's HSV range. Evidence is the sum of saturation x value "
        "weights per hue bin, normalised by image area. The winner comes from "
        "evidence, but the reported coverage must still clear --min-color, so a "
        "white wall stays Unknown while a dim red mug stays Red.",
    ))
    story.append(make_table(
        ["Colour", "Hue range (OpenCV 0-179)", "Notes"],
        [
            ["Red", "0-10 and 170-180", "Wraps around the hue circle"],
            ["Orange", "11-24", ""],
            ["Yellow", "25-34", ""],
            ["Green", "35-85", ""],
            ["Blue", "90-130", ""],
            ["Purple", "131-165", ""],
        ],
        [24, 56, 94],
    ))
    story.append(p(
        "Objects are cropped to the centre 70 percent of the YOLO box for the first "
        "colour sample, then retried on the whole box if the answer is Unknown. A "
        "deque of the last 8 votes per tracked box applies a majority vote, matched "
        "between frames by label and IoU, so a single blurred frame cannot flip a "
        "label.",
    ))

    story.append(h2("9.3 Object detection"))
    story.append(p(
        "ObjectDetector imports Ultralytics lazily. If the import or the weight load "
        "fails, it records an error, reports it once, and the pipeline continues in "
        "colour-only mode. The model is warmed up at startup so the first demo frame "
        "is not the one that downloads or compiles weights.",
    ))

    story.append(h2("9.4 Stereo and depth"))
    story.append(p(
        "StereoCamera either reads two sources or splits one frame down the middle. "
        "The app detects on the left view, resizes the right view to the left height "
        "for hstack, and optionally appends the depth map. The SGBM matcher is "
        "created lazily and cached for the chosen disparity count. Depth is a "
        "relative near/far map unless the pair has been calibrated and rectified.",
    ))


def section_tests(story: list) -> None:
    story.append(h1("10. Tests and expected output"))
    story.append(h2("10.1 Offline self-test"))
    story.extend(code("""python selftest.py""", "Command"))
    story.append(p(
        "Expected ending, on a machine with Ultralytics installed:",
    ))
    story.extend(code("""[PASS] stereo returns two frames
[PASS] left + right are 480x640 - (480, 640, 3)
[PASS] depth map matches frame - (480, 640, 3)
[PASS] side-by-side split
[PASS] split halves are 480x320 - (480, 320, 3) / (480, 320, 3)
[PASS] model loaded and ran - 2 detections on test frames

All checks passed.""", "Expected - tail of selftest.py"))
    story.append(p(
        "Without Ultralytics the YOLO block prints [SKIP] and the rest still passes. "
        "Without any camera the self-test still runs: it uses the synthetic source.",
    ))

    story.append(h2("10.2 Colour benchmark"))
    story.extend(code("""python accuracy_test.py""", "Command"))
    story.append(make_table(
        ["Setup", "Coloured correct", "Neutral Unknown", "Wrong colour"],
        [
            ["old", "621 / 720", "150 / 300", "96"],
            ["+weights", "598 / 720", "150 / 300", "119"],
            ["+centre (current)", "619 / 720", "300 / 300", "93"],
        ],
        [34, 40, 40, 40],
    ))
    story.append(p(
        "The current path keeps all neutral samples Unknown, which is what stops a "
        "white wall from being labelled a colour. Small run-to-run differences are "
        "normal if the HSV ranges or crops change; the script uses a fixed seed.",
    ))

    story.append(h2("10.3 Stereo smoke test without hardware"))
    story.extend(code("""python app.py --source stereo:test,test --depth --headless --frames 20 --no-yolo
python app.py --source stereo-split:test --depth --headless --frames 20 --no-yolo""",
                      "Commands - synthetic binocular"))
    story.append(p(
        "Both must finish with Done. 20 frames processed. The first also writes a "
        "three-panel video if you add --record stereo.mp4; expect 3840x720 for two "
        "1280x720 synthetic views plus a depth panel.",
    ))


def section_troubleshooting(story: list) -> None:
    story.append(h1("11. Troubleshooting"))
    story.append(make_table(
        ["Problem", "What to check"],
        [
            ["Could not open webcam 0", "Close Teams/Zoom/Camera app; check Settings > Privacy > Camera on Windows; try --source webcam:1."],
            ["Black first frames", "Normal while auto-exposure settles; the app skips 5 warm-up frames."],
            ["Ultralytics is not installed", "pip install ultralytics, or keep --no-yolo."],
            ["Model download stalls", "Pre-download yolo11n.pt into the project folder and pass --model yolo11n.pt."],
            ["Permission denied on /dev/video*", "sudo usermod -aG video $USER, log out and back in, or run newgrp video."],
            ["Second camera missing", "v4l2-ctl --list-devices; use --left/--right with explicit device:/dev/videoN paths."],
            ["Camera opens but no frames", "It may be a metadata node; try the next index. Check with camera_test.py."],
            ["Depth panel is noise", "Rigid side-by-side mount, same resolution/FPS, textured scene, try --num-disparities 128."],
            ["Depth panel is black", "Cameras may be identical frames (zero disparity) or uncalibrated; point at a textured scene."],
            ["Unitree WebRTC SDK is not installed", "pip install \"unitree-webrtc-sdk[video]\", or use the LAN bridge."],
            ["Robot auth or connection error", "Check UNITREE_ROBOT_IP, UNITREE_AES_KEY, subnet and robot camera service."],
            ["Low FPS", "--imgsz 416, --no-yolo, close the depth panel, or run YOLO on a CUDA build of PyTorch."],
            ["Colours wrong indoors", "Raise --min-color, add light, or tighten the HSV ranges in vision/colors.py."],
            ["Nothing detected", "YOLO only knows its 80 pretrained classes; custom objects need training."],
            ["Window hidden behind apps", "Alt-Tab to R1 AI Vision, or use --topmost."],
            ["JSON is one line per second", "That is --log-interval 1.0; lower it for more frequent lines."],
        ],
        [44, 130],
    ))


def section_rebuild(story: list) -> None:
    story.append(h1("12. Manual rebuild checklist"))
    story.append(p(
        "Follow this on a fresh Ubuntu machine if you are recreating the project by "
        "hand from this document rather than copying a repository. Section 13 has "
        "the full text of every file.",
    ))
    steps = [
        ("Create the layout", "mkdir -p ~/r1_ai_vision/vision ~/r1_ai_vision/docs"),
        ("Create the six Python files", "app.py, vision/__init__.py, vision/cameras.py, vision/colors.py, vision/detector.py, vision/pipeline.py"),
        ("Create the three test/utility scripts", "selftest.py, accuracy_test.py, camera_test.py"),
        ("Create the shell launchers", "setup_ubuntu.sh, run_live.sh, run_stereo.sh"),
        ("Create the config files", "requirements.txt, .gitignore, .gitattributes, README.md"),
        ("Make the scripts executable", "chmod +x setup_ubuntu.sh run_live.sh run_stereo.sh"),
        ("Run the installer", "bash setup_ubuntu.sh, then source venv/bin/activate"),
        ("Verify offline", "python selftest.py must end with All checks passed."),
        ("Check the cameras", "v4l2-ctl --list-devices and python app.py --list-cameras"),
        ("Run monocular", "./run_live.sh"),
        ("Run binocular", "./run_stereo.sh, or set LEFT and RIGHT explicitly"),
        ("Connect the R1", "export the three UNITREE variables; python app.py --source robot"),
        ("Optional rebuild of this PDF", "pip install reportlab; python docs/build_manual.py"),
    ]
    rows = [[f"{i}. {title}", detail] for i, (title, detail) in enumerate(steps, 1)]
    story.append(make_table(["Step", "Action"], rows, [52, 122]))
    story.append(Spacer(1, 3 * mm))
    story.append(note(
        "Always run from the project root so Python can import the vision package. "
        "If you copy only app.py, it will fail with ModuleNotFoundError: vision.",
        kind="Important",
        fill=WARM,
    ))


def section_source(story: list) -> None:
    story.append(h1("13. Complete source code"))
    story.append(p(
        "Every listing below is read from the project at PDF build time. Paths are "
        "relative to r1_ai_vision/. Line counts are shown in each caption. Long "
        "lines are wrapped for print; the on-disk files keep their original lines.",
    ))
    files = [
        ("app.py", "Main application: CLI, camera lifecycle, stereo layout, recording, JSON."),
        ("vision/__init__.py", "Public exports for the vision package."),
        ("vision/cameras.py", "All camera backends, stereo pair/split, SGBM depth, factory, probing."),
        ("vision/colors.py", "HSV ranges and colour scoring."),
        ("vision/detector.py", "Optional Ultralytics wrapper and ROI crop."),
        ("vision/pipeline.py", "Frame processing, temporal colour vote and drawing."),
        ("selftest.py", "Offline verification."),
        ("accuracy_test.py", "Synthetic colour benchmark."),
        ("camera_test.py", "Standalone camera check."),
        ("requirements.txt", "Python dependencies."),
        ("setup_ubuntu.sh", "Ubuntu installer."),
        ("run_live.sh", "Ubuntu monocular launcher."),
        ("run_stereo.sh", "Ubuntu binocular launcher."),
        ("run_live.cmd", "Windows launcher."),
        (".gitattributes", "Line-ending policy."),
        (".gitignore", "Ignored runtime artefacts."),
        ("README.md", "Short project README."),
        ("docs/build_manual.py", "This PDF generator (optional on the target machine)."),
    ]
    for relpath, description in files:
        story.append(PageBreak())
        story.append(h2(relpath))
        story.append(p(esc(description), "Small"))
        story.extend(code_file(relpath))


def build() -> None:
    doc = Manual(
        str(OUT),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title="R1 AI Vision - Ubuntu Master Guide",
        author="R1 AI Vision project",
        subject="Binocular camera build guide for Ubuntu and the Unitree R1",
        creator="docs/build_manual.py",
    )

    story: list = []
    cover(story)
    story.append(PageBreak())
    story.append(p("Contents", "H1x"))
    story.append(Spacer(1, 2 * mm))
    story.append(doc.toc)
    story.append(PageBreak())

    for section in (
        section_overview,
        section_requirements,
        section_structure,
        section_ubuntu,
        section_running,
        section_stereo,
        section_r1,
        section_reference,
        section_how,
        section_tests,
        section_troubleshooting,
        section_rebuild,
        section_source,
    ):
        section(story)

    doc.multiBuild(story)
    size_kb = OUT.stat().st_size / 1024
    print(f"Wrote {OUT} ({size_kb:.0f} KB)")


if __name__ == "__main__":
    build()
