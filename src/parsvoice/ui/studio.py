"""Gradio front-end of the local ParsVoice studio (Gradio 5 and 6 compatible).

Layout (desktop, RTL so the first column sits on the right):
  engine bar  ->  [ primary: text, preview, generate, output ] [ secondary: voice reference, settings ]
On narrow screens both columns dissolve and the cards are re-ordered by CSS
(text, voice, settings, preview, sticky generate bar, output).
"""
from __future__ import annotations

import inspect
import json
import os
import random
import tempfile
from pathlib import Path

os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")  # no telemetry; must precede the gradio import

import gradio as gr  # noqa: E402

from ..engines.chatterbox_expressive import ChatterboxExpressiveEngine
from ..engines.v6_config import load_v6_settings
from .audio_input import ReferenceAudioError, prepare_reference_audio
from . import render as R  # noqa: E402
from .logic import (  # noqa: E402
    BOUNDS, DECIMAL_STYLES, DEFAULT_DECIMAL_STYLE, DEFAULT_SEED, DEFAULTS, LOADING_STATUS, SEED_MAX,
    ChunkProgress, EngineRuntime, EngineStatus, SynthesisJob, SynthesisOutcome, UserFacingError, check_decimal_style,
    check_reference, explain_exception, generation_blockers, gpu_summary, iter_synthesis, list_recent_outputs,
    open_outputs_folder, plan_text, plan_v6_text, sampling_from_inputs, seed_from_input,
)
from .style import CSS, HEAD  # noqa: E402

LOCAL_HOSTS = ("127.0.0.1", "localhost")
GEN_LABEL, GEN_BUSY = "تولید گفتار", "در حال تولید…"
LOAD_LABEL, LOAD_BUSY, LOAD_DONE = "بارگذاری موتور", "در حال بارگذاری…", "موتور بارگذاری شده است"
MAX_UPLOAD = "50mb"  # Gradio-level upload cap for the reference recording (new with the redesign)


def supported(obj, **kwargs):
    """Keep only keyword arguments the installed Gradio version accepts (5.x and 6.x differ)."""
    sig = inspect.signature(obj.__init__ if inspect.isclass(obj) else obj)
    if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()):
        return kwargs
    return {k: v for k, v in kwargs.items() if k in sig.parameters}


def _theme():
    # System fonts only: the default Gradio themes pull Google Fonts, which would break "local only".
    return gr.themes.Base(font=("Vazirmatn", "Segoe UI", "Tahoma", "sans-serif"),
                          font_mono=("Cascadia Mono", "Consolas", "monospace"))


class Studio:
    def __init__(self, runtime: EngineRuntime, output_dir: Path, reference_path: Path | None = None):
        self.runtime, self.output_dir = runtime, Path(output_dir)
        self.reference_path = reference_path
        self._gpu: dict | None = None
        self._gpu_checked = False
        self._launch_extra: dict = {}

    # ------------------------------------------------------------------ derived views
    def _status_view(self, status: EngineStatus | None = None):
        status = status or self.runtime.status()
        html = R.status_card(status, self._gpu, self._gpu_checked)
        if status.state == "ready":
            btn = gr.update(value=LOAD_DONE, interactive=False, variant="secondary")
        elif status.state == "loading":
            btn = gr.update(value=LOAD_BUSY, interactive=False, variant="secondary")
        else:
            btn = gr.update(value=LOAD_LABEL, interactive=status.can_load, variant="primary" if status.can_load else "secondary")
        return status, html, btn

    def _gate_view(self, status: EngineStatus, text, decimal, ref_ready: bool):
        try:
            plan = plan_v6_text(text)
        except UserFacingError:
            plan = plan_v6_text("")
        reasons = generation_blockers(status, plan, bool(ref_ready))
        return gr.update(interactive=not reasons, value=GEN_LABEL), R.gate_hint(reasons)

    # ------------------------------------------------------------------ events: status / engine
    def on_load(self, text, decimal, ref_ready):
        status, html, btn = self._status_view()
        gen, gate = self._gate_view(status, text, decimal, ref_ready)
        return html, btn, gen, gate, R.recent_outputs(list_recent_outputs(self.output_dir))

    def on_load_system(self):
        env = self.runtime.system_info()
        self._gpu, self._gpu_checked = gpu_summary(env), True
        _, html, _ = self._status_view()
        return html, R.system_html(env, {"gradio": gr.__version__})

    def refresh(self, text, decimal, ref_ready):
        status, html, btn = self._status_view()
        gen, gate = self._gate_view(status, text, decimal, ref_ready)
        return html, btn, gen, gate

    def load_engine(self, text, decimal, ref_ready):
        _, html, btn = self._status_view(LOADING_STATUS)
        yield html, btn, gr.update(interactive=False), R.gate_hint(["مدل در حال بارگذاری است."]), gr.update()
        status = self.runtime.load()
        _, html, btn = self._status_view(status)
        gen, gate = self._gate_view(status, text, decimal, ref_ready)
        info = status.load_info if status.state == "ready" else {"error": status.detail or status.message}
        yield html, btn, gen, gate, json.dumps(info, ensure_ascii=False, indent=2)

    # ------------------------------------------------------------------ events: form
    def on_text(self, text, decimal, ref_ready):
        try:
            plan = plan_v6_text(text)
        except UserFacingError as exc:
            return R.text_stats(plan_v6_text("")), "", R.error_card(exc), gr.update(), gr.update()
        gen, gate = self._gate_view(self.runtime.status(), text, decimal, ref_ready)
        return R.text_stats(plan), plan.normalized, R.preview_html(plan), gen, gate

    def on_reference(self, audio, ref_text, text, decimal):
        check = check_reference(audio, ref_text)
        gen, gate = self._gate_view(self.runtime.status(), text, decimal, check.ready)
        return R.reference_checklist(check), check.ready, gen, gate

    @staticmethod
    def reset_sampling():
        return DEFAULTS.temperature, DEFAULTS.top_p, DEFAULTS.top_k, DEFAULTS.max_frames

    @staticmethod
    def random_seed():
        return random.SystemRandom().randint(0, SEED_MAX)

    def open_folder(self):
        ok, msg = open_outputs_folder(self.output_dir)
        (gr.Info if ok else gr.Warning)(msg)

    @staticmethod
    def _playback(audio):
        import numpy as np  # noqa: PLC0415
        return (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)  # int16 avoids Gradio's float conversion warning

    # ------------------------------------------------------------------ event: generate
    def generate(self, text, seed, reference_audio=None):
        keep = gr.update()
        busy_btn = gr.update(value=GEN_BUSY, interactive=False)
        idle_btn = gr.update(value=GEN_LABEL, interactive=True)
        temp_reference = None
        try:
            status = self.runtime.status()
            if not status.can_generate:
                raise UserFacingError("موتور آماده نیست", "ابتدا موتور را بارگذاری کنید.", status.detail)
            plan = plan_v6_text(text)
            if (problem := plan.blocking_problem):
                raise UserFacingError("متن قابل تولید نیست", problem)
            if reference_audio:
                temp_reference = tempfile.TemporaryDirectory(prefix="parsvoice-reference-")
                try:
                    reference = prepare_reference_audio(reference_audio, Path(temp_reference.name))
                except ReferenceAudioError as exc:
                    raise UserFacingError("فایل صدای مرجع قابل پردازش نیست", str(exc)) from exc
            else:
                reference = self.reference_path
                if reference is None or not reference.is_file():
                    raise UserFacingError("صدای مرجع لازم است", "برای تولید گفتار، ابتدا فایل صدای مرجع را در بخش آپلود انتخاب کنید.")
                if reference.stat().st_size <= 0 or reference.stat().st_size > 50 * 1024 * 1024:
                    raise UserFacingError("اندازهٔ فایل نامعتبر است", "فایل مرجع باید بین صفر تا ۵۰ مگابایت باشد.")
            job = SynthesisJob(
                plan=plan,
                reference_audio=reference,
                reference_text=None,
                seed=seed_from_input(seed),
                sampling=DEFAULTS,
                decimal_style="v6-v5",
            )
            outcome = None
            for ev in iter_synthesis(self.runtime, job, self.output_dir):
                if isinstance(ev, ChunkProgress):
                    yield R.busy_output(ev.done, ev.total, ev.elapsed), gr.update(visible=False), keep, keep, keep, busy_btn, keep
                elif isinstance(ev, SynthesisOutcome):
                    outcome = ev
            assert outcome is not None
            if temp_reference is not None:
                temp_reference.cleanup()
                temp_reference = None
        except Exception as exc:
            if temp_reference is not None:
                temp_reference.cleanup()
                temp_reference = None
            yield R.error_card(explain_exception(exc)), gr.update(visible=False), keep, keep, keep, idle_btn, keep
            return
        yield (R.success_banner(outcome), gr.update(visible=True), (outcome.sample_rate, self._playback(outcome.audio)),
               R.metrics_tiles(outcome), str(outcome.path.resolve()), idle_btn,
               R.recent_outputs(list_recent_outputs(self.output_dir)))

    # ------------------------------------------------------------------ layout
    def build(self) -> gr.Blocks:
        rt = self.runtime
        # Gradio 6 takes css/head/theme in launch(); Gradio 5 takes them in Blocks().
        style = dict(css=CSS, head=HEAD, theme=_theme())
        in_launch = "css" in inspect.signature(gr.Blocks.launch).parameters
        placed, self._launch_extra = ({}, style) if in_launch else (style, {})
        copy = {"show_copy_button": True, "buttons": ["copy"]}
        status0 = rt.status()

        with gr.Blocks(title="ParsVoice AI | استودیوی گفتار فارسی", analytics_enabled=False, **placed) as demo:
            ref_ready = gr.State(True)  # True when no reference is used, or all three checks pass
            gr.HTML(R.header_html(), **supported(gr.HTML, padding=False))

            with gr.Row(elem_id="engine-bar"):
                status_html = gr.HTML(R.status_card(status0, None, False), **supported(gr.HTML, padding=False))
                with gr.Column(elem_id="engine-actions", scale=0):
                    load_btn = gr.Button(LOAD_LABEL, variant="primary", interactive=status0.can_load)
                    refresh_btn = gr.Button("بررسی مجدد وضعیت", size="sm")

            with gr.Tabs():
                with gr.Tab("استودیو"):
                    with gr.Row(elem_id="pv-main", equal_height=False):
                        with gr.Column(scale=7, elem_id="col-primary"):
                            with gr.Column(elem_classes="pv-card", elem_id="card-text"):
                                gr.HTML(R.section_head("1", "متن فارسی", "متن را بنویسید یا جای‌گذاری کنید؛ نرمال‌سازی فارسی و قطعه‌بندی داخل موتور V6 انجام می‌شود."))
                                text = gr.Textbox(show_label=False, lines=8, max_lines=18, rtl=True, elem_id="pv-text",
                                                  placeholder="متن موردنظر برای تبدیل به گفتار را اینجا بنویسید…")
                                stats_html = gr.HTML(R.text_stats(plan_v6_text("")), **supported(gr.HTML, padding=False))
                            with gr.Column(elem_classes="pv-card", elem_id="card-preview"):
                                gr.HTML(R.section_head("2", "پیش‌نمایش متن", "متن ورودی؛ نرمال‌سازی تلفظی هنگام تولید داخل موتور انجام می‌شود."))
                                normalized = gr.Textbox(label="متن ورودی برای موتور", lines=4, max_lines=10, rtl=True, interactive=False, **supported(gr.Textbox, **copy))
                                preview_html = gr.HTML(R.preview_html(plan_v6_text("")), **supported(gr.HTML, padding=False))
                            with gr.Column(elem_id="gen-bar"):
                                generate_btn = gr.Button(GEN_LABEL, variant="primary", size="lg", elem_id="gen-btn", interactive=False)
                                gate_html = gr.HTML(R.gate_hint(["موتور هنویز آماده نیست."]), **supported(gr.HTML, padding=False))
                            with gr.Column(elem_classes="pv-card", elem_id="card-output"):
                                gr.HTML(R.section_head("3", "خروجی"))
                                out_state = gr.HTML(R.empty_output(), **supported(gr.HTML, padding=False))
                                with gr.Column(visible=False) as result_group:
                                    out_audio = gr.Audio(type="numpy", interactive=False, show_label=False, elem_id="out-audio", autoplay=False)
                                    out_metrics = gr.HTML("", **supported(gr.HTML, padding=False))
                                    with gr.Row():
                                        out_path = gr.Textbox(label="مسیر فایل ذخیره‌شده", interactive=False, elem_classes="ltr", scale=4, **supported(gr.Textbox, **copy))
                                        open_btn = gr.Button("باز کردن پوشهٔ خروجی", scale=1, min_width=170)
                                with gr.Accordion("خروجی‌های اخیر", open=False):
                                    recent_html = gr.HTML(R.recent_outputs(list_recent_outputs(self.output_dir)), **supported(gr.HTML, padding=False))

                        with gr.Column(scale=5, elem_id="col-secondary"):
                            with gr.Column(elem_classes="pv-card", elem_id="card-voice"):
                                gr.HTML(R.section_head("4", "صدای مرجع"))
                                reference_audio = gr.Audio(
                                    sources=["upload"], type="filepath",
                                    label="آپلود صدای مرجع (WAV، MP3، FLAC، OGG و فرمت‌های رایج)",
                                    interactive=True, show_label=True,
                                )
                                gr.HTML(
                                    "<div class='pv-note' dir='rtl'>"
                                    "فرمت‌های رایج صوتی از جمله WAV، MP3، M4A/AAC، FLAC و OGG پشتیبانی می‌شوند و فایل هنگام ورود به WAV استاندارد تبدیل می‌شود. "
                                    "برای شباهت بهتر، در محیط آرام و بدون صدای پس‌زمینه ضبط کن؛ مکث‌های طولانی یا نامنظم و نویز می‌توانند کیفیت و شباهت صدای خروجی را کاهش دهند. "
                                    "اگر فایلی انتخاب نکنی، مرجع داخلی ParsVoice استفاده می‌شود."
                                    "</div>",
                                    **supported(gr.HTML, padding=False)
                                )
                            with gr.Column(elem_classes="pv-card", elem_id="card-settings"):
                                gr.HTML(R.section_head("5", "تنظیمات تولید"))
                                decimal = gr.State("v6-v5")
                                with gr.Row():
                                    seed = gr.Number(value=DEFAULT_SEED, precision=0, minimum=0, maximum=SEED_MAX, label="Seed",
                                                     info="برای نتیجهٔ تکرارپذیر.", scale=3)
                                    seed_btn = gr.Button("Seed تصادفی", size="sm", scale=1, min_width=120)
                                gr.HTML(
                                    "<div class='pv-note' dir='rtl'>"
                                    "<strong>تنظیمات موتور V6 + نرمال‌ساز V5</strong><br>"
                                    "Exaggeration: 0.62 · CFG: 0.50 · Temperature: 0.58<br>"
                                    "Repetition penalty: 1.6 · Min-p: 0.05<br>"
                                    "قطعه‌بندی داخلی: حداکثر ۱۳۵ نویسه"
                                    "</div>",
                                    **supported(gr.HTML, padding=False)
                                )
                with gr.Tab("سیستم و درباره"):
                    with gr.Column(elem_classes="pv-card"):
                        gr.HTML(R.section_head("•", "سیستم"))
                        sys_html = gr.HTML(R.system_html(None), **supported(gr.HTML, padding=False))
                        with gr.Accordion("گزارش فنی بارگذاری موتور", open=False):
                            load_log = gr.Code(label="load_info", language="json", interactive=False, elem_classes="ltr")
                    with gr.Column(elem_classes="pv-card"):
                        gr.HTML(R.about_html(), **supported(gr.HTML, padding=False))
            gr.HTML(R.footer_html(), **supported(gr.HTML, padding=False))

            # ---------------- wiring
            quiet = dict(show_progress="hidden", trigger_mode="always_last")
            gate_out = [generate_btn, gate_html]
            text_in = [text, decimal, ref_ready]
            text.change(self.on_text, text_in, [stats_html, normalized, preview_html, *gate_out], **quiet)
            engine_out = [status_html, load_btn, *gate_out]
            load_btn.click(self.load_engine, text_in, [*engine_out, load_log], concurrency_limit=1, concurrency_id="gpu",
                           trigger_mode="once", show_progress="hidden")
            refresh_btn.click(self.refresh, text_in, engine_out, show_progress="hidden")
            demo.load(self.on_load, text_in, [*engine_out, recent_html], show_progress="hidden")
            demo.load(self.on_load_system, None, [status_html, sys_html], show_progress="hidden")
            seed_btn.click(self.random_seed, None, seed, show_progress="hidden")
            open_btn.click(self.open_folder, None, None, show_progress="hidden")
            generate_btn.click(
                self.generate, [text, seed, reference_audio],
                [out_state, result_group, out_audio, out_metrics, out_path, generate_btn, recent_html],
                concurrency_limit=1, concurrency_id="gpu", trigger_mode="once", show_progress="hidden")
            demo.queue(max_size=16, default_concurrency_limit=1)
        return demo

    def launch(self, demo: gr.Blocks, host: str = "127.0.0.1", port: int = 7860, inbrowser: bool = True):
        """Local-only launch. Sharing is hard-off; host is restricted to loopback."""
        if host not in LOCAL_HOSTS:
            raise ValueError(f"refusing to bind to {host!r}: this app is local-only")
        kwargs = supported(demo.launch, server_name=host, server_port=port, share=False, inbrowser=inbrowser,
                           show_api=False, footer_links=[], max_file_size=MAX_UPLOAD, **self._launch_extra)
        kwargs["share"] = False
        return demo.launch(**kwargs)


def build_studio(root: Path, runtime: EngineRuntime | None = None, output_dir: Path | None = None) -> tuple[Studio, gr.Blocks]:
    root = Path(root)
    if runtime is None:
        ready_gate = lambda _path: EngineStatus(
            "ready_to_load", "موتور V6 آمادهٔ بارگذاری است",
            "موتور Chatterbox فارسی با نرمال‌ساز V5 در محیط مستقل بارگذاری خواهد شد."
        )
        runtime = EngineRuntime(
            root,
            engine_factory=lambda: ChatterboxExpressiveEngine(root),
            status_gate=ready_gate,
        )
    settings = load_v6_settings(root)
    reference_path = ChatterboxExpressiveEngine.REFERENCE or settings["reference"]
    studio = Studio(runtime, output_dir or root / "outputs", reference_path=reference_path)
    return studio, studio.build()
