"""HTML fragments for the studio. Pure functions: data in, escaped HTML string out.

Conventions
* every dynamic string goes through ``esc``;
* human-facing numbers use Persian digits (``fa``); technical values (paths, seeds, hashes,
  sample rates) stay Latin and are isolated with ``dir="ltr"`` so mixed text never reorders;
* class names are styled in ``style.CSS``.
"""
from __future__ import annotations

import time
from html import escape as esc

from ..safety import disclosure_text
from .logic import (
    MAX_INPUT_CHARS, EngineStatus, OutputFile, ReferenceCheck, SynthesisOutcome, TextPlan, UserFacingError,
)
from ..engines.audio8 import MAX_CHUNK_CHARS

_FA_DIGITS = str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫")


def fa(value) -> str:
    """Persian digits and decimal separator for display."""
    return str(value).translate(_FA_DIGITS)


def num(x: float, nd: int = 2) -> str:
    return fa(f"{x:.{nd}f}")


def ltr(s) -> str:
    return f'<bdi dir="ltr" class="pv-ltr">{esc(str(s))}</bdi>'


_ICON = {
    "ok": '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4.5 10.5l3.5 3.5 7.5-8" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    "error": '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5.5 5.5l9 9M14.5 5.5l-9 9" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>',
    "idle": '<svg viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="3" fill="currentColor"/></svg>',
}


def _details(detail: str | None, label: str = "جزئیات فنی") -> str:
    if not detail:
        return ""
    return f'<details class="pv-tech"><summary>{label}</summary><pre dir="ltr">{esc(detail)}</pre></details>'


# ------------------------------------------------------------------ header / static
def header_html() -> str:
    return """
<header class="pv-header">
  <div class="pv-brand">
    <svg class="pv-mark" viewBox="0 0 40 40" aria-hidden="true">
      <defs><linearGradient id="pvg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8b7cf6"/><stop offset="1" stop-color="#4fd1e8"/></linearGradient></defs>
      <rect width="40" height="40" rx="10" fill="#14172a"/>
      <g fill="url(#pvg)"><rect x="8" y="16" width="3.5" height="8" rx="1.75"/><rect x="14" y="11" width="3.5" height="18" rx="1.75"/>
      <rect x="20" y="7" width="3.5" height="26" rx="1.75"/><rect x="26" y="13" width="3.5" height="14" rx="1.75"/></g>
    </svg>
    <div>
      <div class="pv-wordmark" dir="ltr">ParsVoice<span>AI</span></div>
      <div class="pv-tagline">استودیوی گفتار فارسی · پردازش روی دستگاه شما</div>
    </div>
  </div>
  <div class="pv-badges">
    <span class="pv-badge">فقط محلی · <bdi dir="ltr">127.0.0.1</bdi></span>
    <span class="pv-badge pv-badge-warn">نسخهٔ آزمایشی</span>
  </div>
</header>"""


def section_head(step: str, title: str, hint: str = "", badge: str = "") -> str:
    b = f'<span class="pv-chip">{esc(badge)}</span>' if badge else ""
    h = f'<p class="pv-hint">{hint}</p>' if hint else ""
    return (f'<div class="pv-sec"><div class="pv-sec-row"><span class="pv-step" aria-hidden="true">{fa(step)}</span>'
            f'<h2>{esc(title)}</h2>{b}</div>{h}</div>')


def footer_html() -> str:
    return ('<footer class="pv-footer">ParsVoice AI · ساخت خصوصی و محلی · آزمایشی<br>'
            'مجوز تجاری مدل هنوز روشن نشده است؛ این رابط چنین مجوزی را تأیید نمی‌کند.</footer>')


def about_html() -> str:
    return """
<div class="pv-prose">
  <h3>محدوده و ایمنی</h3>
  <ul>
    <li>رابط فقط روی <bdi dir="ltr">127.0.0.1</bdi> اجرا می‌شود و اشتراک‌گذاری عمومی Gradio خاموش است.</li>
    <li>هیچ صدا یا متنی به سرویس ابری ارسال نمی‌شود؛ مدل با نسخهٔ پین‌شده و فقط از اسنپ‌شات محلی بارگذاری می‌شود.</li>
    <li>تا زمانی که بررسی انسانی کد remote در <bdi dir="ltr">envs/audio8/revisions.json</bdi> ثبت نشده باشد، بارگذاری مدل مسدود می‌ماند؛ این برنامه آن را ثبت نمی‌کند و دور نمی‌زند.</li>
    <li>صدای مرجع فقط با رضایت‌نامهٔ معتبر که با هش SHA-256 همان فایل مطابق است پذیرفته می‌شود.</li>
    <li>فایل‌های خروجی در پوشهٔ <bdi dir="ltr">outputs/</bdi> کنار برنامه ذخیره می‌شوند.</li>
  </ul>
  <h3>وضعیت مجوز</h3>
  <p>مدل Audio8 آزمایشی است و مجوز تجاری آن به‌دلیل ابهام در داده‌های آموزشی مدل پایه هنوز روشن نیست
  (<bdi dir="ltr">docs/LICENSE_AUDIT.md</bdi>). از خروجی در محصول یا نمایش عمومی استفاده نکنید.</p>
  <p class="pv-note">صدای مصنوعی باید هنگام نمایش یا انتشار به‌روشنی به‌عنوان مصنوعی معرفی شود.</p>
</div>"""


# ------------------------------------------------------------------ engine status
_STEPS = ("گیت امنیتی", "بارگذاری مدل", "آمادهٔ تولید")
_STEP_STATES = {  # per engine state: (gate, load, ready)
    "blocked": ("error", "idle", "idle"), "unpinned": ("error", "idle", "idle"), "config_error": ("error", "idle", "idle"),
    "ready_to_load": ("ok", "active", "idle"), "loading": ("ok", "busy", "idle"),
    "load_failed": ("ok", "error", "idle"), "ready": ("ok", "ok", "ok"),
}


def status_card(status: EngineStatus, gpu: dict | None = None, gpu_checked: bool = True) -> str:
    steps = "".join(
        f'<li class="pv-st pv-st-{s}"><span class="pv-st-dot">{_ICON["ok"] if s == "ok" else _ICON["error"] if s == "error" else ""}</span>{esc(label)}</li>'
        for label, s in zip(_STEPS, _STEP_STATES.get(status.state, ("idle",) * 3)))
    if not gpu_checked:
        gpu_line = '<div class="pv-meta">سخت‌افزار: در حال بررسی…</div>'
    elif gpu:
        parts = [ltr(gpu["name"])]
        if "vram_mb" in gpu:
            parts.append(f'{fa(round(gpu["vram_mb"] / 1024, 1))} گیگابایت VRAM')
        elif "vram_text" in gpu:
            parts.append(f'VRAM {ltr(gpu["vram_text"])}')
        if "driver" in gpu:
            parts.append(f'درایور {ltr(gpu["driver"])}')
        if gpu.get("cuda_available") is False:
            parts.append("CUDA در PyTorch فعال نیست")
        gpu_line = f'<div class="pv-meta">GPU: {" · ".join(parts)}</div>'
    else:
        gpu_line = '<div class="pv-meta">GPU: اطلاعاتی از torch یا nvidia-smi گزارش نشد.</div>'
    return (f'<section class="pv-status pv-s-{status.state}" role="status" aria-live="polite">'
            f'<div class="pv-status-main"><div class="pv-status-title"><span class="pv-dot"></span>{esc(status.title)}</div>'
            f'<p>{esc(status.message)}</p>{gpu_line}{_details(status.detail)}</div>'
            f'<ol class="pv-steps" aria-label="مراحل آماده‌سازی">{steps}</ol></section>')


# ------------------------------------------------------------------ text panel
def text_stats(plan: TextPlan) -> str:
    pct = min(100, round(100 * plan.raw_chars / MAX_INPUT_CHARS))
    cls = " pv-over" if plan.over_limit else ""
    chunk = (f"{fa(plan.chunk_count)} قطعه" if plan.chunks else "بدون قطعه")
    return (f'<div class="pv-stats{cls}"><div class="pv-stats-row"><span><b>{fa(plan.raw_chars)}</b> از {fa(MAX_INPUT_CHARS)} نویسه</span>'
            f'<span>{chunk} · هر قطعه حداکثر {fa(MAX_CHUNK_CHARS)} نویسه</span></div>'
            f'<div class="pv-meter" role="presentation"><i style="width:{pct}%"></i></div></div>')


def preview_html(plan: TextPlan) -> str:
    if plan.raw_chars == 0:
        return '<div class="pv-empty">با نوشتن متن، نسخهٔ نرمال‌شده و قطعه‌بندی اینجا نمایش داده می‌شود.</div>'
    out = []
    if plan.over_limit:
        out.append(f'<div class="pv-note pv-note-err">{esc(plan.blocking_problem or "")}</div>')
    elif plan.oversize_chunks:
        out.append(f'<div class="pv-note pv-note-err">{esc(plan.blocking_problem or "")}</div>')
    if plan.warnings:
        items = "".join(f"<li>{esc(w)}</li>" for w in plan.warnings)
        out.append(f'<div class="pv-note pv-note-warn"><b>هشدارهای نرمال‌سازی</b><ul>{items}</ul></div>')
    if plan.ambiguities:
        items = "".join(f'<li><span dir="auto">{esc(a.word)}</span> ← <span dir="auto">{esc("، ".join(a.candidates))}</span></li>'
                        for a in plan.ambiguities)
        out.append(f'<div class="pv-note pv-note-info"><b>واژه‌های نیازمند بررسی تلفظ</b><ul>{items}</ul></div>')
    if plan.chunks:
        rows = "".join(f'<li><span class="pv-chunk-n">{fa(i)}</span><span class="pv-chunk-t" dir="auto">{esc(c)}</span>'
                       f'<span class="pv-chunk-len">{fa(len(c))}</span></li>' for i, c in enumerate(plan.chunks, 1))
        out.append(f'<div class="pv-chunks"><div class="pv-sub">قطعه‌هایی که جداگانه تولید می‌شوند</div><ol>{rows}</ol></div>')
    return "".join(out)


# ------------------------------------------------------------------ reference audio
def reference_intro() -> str:
    return ('<div class="pv-callout"><b>این بخش اختیاری است.</b> بدون فایل مرجع، تولید گفتار بدون شبیه‌سازی صدا انجام می‌شود. '
            'اگر فایل مرجع می‌دهید، این سه مورد لازم است: فایل WAV/FLAC/OGG، متن دقیق آنچه در فایل گفته می‌شود، '
            'و رضایت‌نامهٔ JSON که با هش همان فایل ساخته شده است '
            '(<bdi dir="ltr">scripts/make_consent.py</bdi>). فقط از صدایی استفاده کنید که اجازهٔ مستند دارید.</div>')


def reference_checklist(check: ReferenceCheck) -> str:
    if not check.provided:
        return '<div class="pv-checks pv-checks-idle"><div class="pv-chk pv-chk-idle"><span class="pv-ic">' + _ICON["idle"] + '</span><span>فایل مرجعی انتخاب نشده است؛ صدای مرجع استفاده نمی‌شود.</span></div></div>'
    rows = []
    for label, item in (("فایل صوتی", check.audio), ("متن مرجع", check.transcript), ("رضایت‌نامه", check.consent)):
        rows.append(f'<div class="pv-chk pv-chk-{item.state}"><span class="pv-ic">{_ICON[item.state]}</span>'
                    f'<span><b>{label}:</b> {esc(item.message)}{_details(item.detail)}</span></div>')
    return f'<div class="pv-checks" role="status" aria-live="polite">{"".join(rows)}</div>'


# ------------------------------------------------------------------ output panel
def empty_output() -> str:
    return ('<div class="pv-out-empty"><svg viewBox="0 0 120 40" aria-hidden="true"><g fill="currentColor" opacity=".55">'
            + "".join(f'<rect x="{6 + i * 8}" y="{20 - h}" width="4" height="{2 * h}" rx="2"/>' for i, h in
                      enumerate((3, 6, 10, 7, 13, 9, 5, 11, 15, 8, 12, 6, 9, 14, 7)))
            + '</g></svg><p>خروجی گفتار اینجا نمایش داده می‌شود.</p></div>')


def busy_output(done: int, total: int, elapsed: float) -> str:
    pct = round(100 * done / total) if total else 0
    label = "در حال آماده‌سازی…" if done == 0 else f"قطعهٔ {fa(done)} از {fa(total)} تولید شد"
    return (f'<div class="pv-busy" role="status" aria-live="polite"><div class="pv-busy-row"><span class="pv-spin" aria-hidden="true"></span>'
            f'<b>در حال تولید گفتار</b><span class="pv-busy-t">{label} · {fa(round(elapsed))} ثانیه</span></div>'
            f'<div class="pv-meter pv-meter-busy"><i style="width:{max(pct, 4)}%"></i></div></div>')


def error_card(err: UserFacingError) -> str:
    return (f'<div class="pv-error" role="alert"><div class="pv-error-t">{_ICON["error"]}<b>{esc(err.title)}</b></div>'
            f'<p>{esc(err.message)}</p>{_details(err.detail)}</div>')


def success_banner(o: SynthesisOutcome) -> str:
    notes = []
    if o.unfinished_chunks:
        idx = "، ".join(fa(i) for i in o.unfinished_chunks)
        notes.append(f'<div class="pv-note pv-note-warn"><b>احتمال ناقص بودن:</b> قطعهٔ {idx} پیش از پایان به سقف Max frames رسید. '
                     'برای متن‌های بلندتر مقدار Max frames را در تنظیمات پیشرفته افزایش دهید.</div>')
    if o.warnings:
        items = "".join(f"<li>{esc(w)}</li>" for w in o.warnings)
        notes.append(f'<div class="pv-note pv-note-warn"><b>هشدارهای نرمال‌سازی</b><ul>{items}</ul></div>')
    synth = (disclosure_text("fa") if o.used_reference else
             "این صدا مصنوعی است؛ هنگام نمایش یا انتشار آن را به‌روشنی مصنوعی معرفی کنید.")
    return (f'<div class="pv-done"><span class="pv-ic">{_ICON["ok"]}</span><b>گفتار تولید شد</b></div>'
            f'{"".join(notes)}<p class="pv-disclosure">{esc(synth)}</p>')


def _tile(label: str, value: str, unit: str = "", tip: str = "") -> str:
    t = f' title="{esc(tip)}"' if tip else ""
    u = f'<small>{esc(unit)}</small>' if unit else ""
    return f'<div class="pv-tile"{t}><div class="pv-tile-l">{esc(label)}</div><div class="pv-tile-v">{value}{u}</div></div>'


def metrics_tiles(o: SynthesisOutcome) -> str:
    tiles = [
        _tile("مدت صوت", num(o.audio_seconds), "ثانیه"),
        _tile("زمان کل", num(o.total_seconds), "ثانیه"),
        _tile("زمان تولید مدل", num(o.model_seconds), "ثانیه", "مجموع زمان generate در همهٔ قطعه‌ها"),
    ]
    if o.rtf is not None:
        tiles.append(_tile("ضریب RTF", num(o.rtf), "", "زمان تولید مدل ÷ مدت صوت؛ هرچه کمتر، سریع‌تر"))
    tiles += [_tile("قطعه‌ها", fa(o.chunk_count)), _tile("نرخ نمونه‌برداری", ltr(f"{o.sample_rate} Hz"))]
    if o.peak_vram_mb is not None:
        tiles.append(_tile("اوج VRAM", num(o.peak_vram_mb, 0), "مگابایت", "گزارش CUDA هنگام تولید"))
    tiles.append(_tile("Seed پایه", ltr(o.seed), "", "قطعهٔ n‌ام با Seed پایه + n − ۱ تولید می‌شود"))
    tiles.append(_tile("صدای مرجع", "بله" if o.used_reference else "خیر"))
    return f'<div class="pv-tiles">{"".join(tiles)}</div>'


def recent_outputs(files: list[OutputFile]) -> str:
    if not files:
        return '<div class="pv-empty">هنوز فایلی در پوشهٔ outputs ذخیره نشده است.</div>'
    rows = "".join(
        f'<tr><td>{ltr(f.name)}</td><td>{num(f.seconds) + " ثانیه" if f.seconds is not None else "—"}</td>'
        f'<td>{fa(round(f.size_bytes / 1024))} کیلوبایت</td><td>{ltr(time.strftime("%Y-%m-%d %H:%M", time.localtime(f.modified)))}</td></tr>'
        for f in files)
    return (f'<div class="pv-table-wrap"><table class="pv-table"><thead><tr><th>فایل</th><th>مدت</th><th>حجم</th><th>زمان ذخیره</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></div>')


def gate_hint(reasons: list[str]) -> str:
    if not reasons:
        return '<div class="pv-gate pv-gate-ok">همه‌چیز آمادهٔ تولید است.</div>'
    return f'<div class="pv-gate" role="status">{esc(" ".join(reasons))}</div>'


# ------------------------------------------------------------------ system tab
def system_html(env: dict | None, extra: dict[str, str] | None = None) -> str:
    if env is None:
        return '<div class="pv-empty">در حال جمع‌آوری اطلاعات سیستم…</div>'
    if "error" in env:
        return f'<div class="pv-note pv-note-warn">اطلاعات سیستم در دسترس نیست.{_details(env["error"])}</div>'
    rows: list[tuple[str, str]] = [("Python", ltr(env.get("python", "?"))), ("سیستم‌عامل", ltr(env.get("platform", "?")))]
    tc = env.get("torch_cuda") or {}
    if not tc.get("torch_installed"):
        rows.append(("PyTorch", "نصب نیست"))
    else:
        rows.append(("PyTorch", ltr(tc.get("torch_version", "?"))))
        rows.append(("CUDA", "در دسترس" if tc.get("cuda_available") else "در دسترس نیست"))
        if tc.get("device_name"):
            rows.append(("GPU", ltr(tc["device_name"])))
        if tc.get("total_vram_mb"):
            rows.append(("VRAM", f'{fa(round(tc["total_vram_mb"] / 1024, 1))} گیگابایت'))
        if tc.get("arch"):
            rows.append(("معماری", ltr(tc["arch"]) + ("" if tc.get("arch_supported") else " · در فهرست PyTorch نیست")))
    smi = env.get("nvidia_smi")
    if smi:
        rows.append(("درایور NVIDIA", ltr(smi.get("driver", "?"))))
    for pkg, ver in (env.get("packages") or {}).items():
        if ver and pkg not in ("torch", "parsvoice"):
            rows.append((pkg, ltr(ver)))
    for k, v in (extra or {}).items():
        rows.append((k, ltr(v)))
    body = "".join(f"<tr><th>{esc(k)}</th><td>{v}</td></tr>" for k, v in rows)
    return f'<div class="pv-table-wrap"><table class="pv-table pv-kv"><tbody>{body}</tbody></table></div>'
