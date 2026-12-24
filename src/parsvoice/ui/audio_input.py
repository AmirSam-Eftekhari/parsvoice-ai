"""Safe conversion of uploaded reference audio into the V6 worker's WAV format."""
from __future__ import annotations

import subprocess
from pathlib import Path


class ReferenceAudioError(ValueError):
    """An uploaded reference recording cannot be safely converted."""


def prepare_reference_audio(source: str | Path, destination_dir: str | Path) -> Path:
    source = Path(str(source)).expanduser()
    destination_dir = Path(destination_dir)
    if not source.is_file():
        raise ReferenceAudioError("فایل انتخاب‌شده پیدا نشد.")
    try:
        size = source.stat().st_size
    except OSError as exc:
        raise ReferenceAudioError("امکان خواندن فایل انتخاب‌شده وجود ندارد.") from exc
    if size <= 0:
        raise ReferenceAudioError("فایل صوتی خالی است.")
    if size > 50 * 1024 * 1024:
        raise ReferenceAudioError("حجم فایل مرجع نباید بیشتر از ۵۰ مگابایت باشد.")

    try:
        import imageio_ffmpeg
        import soundfile as sf
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:
        raise ReferenceAudioError("مبدل صوتی در دسترس نیست؛ وابستگی imageio-ffmpeg را نصب کنید.") from exc

    destination_dir.mkdir(parents=True, exist_ok=True)
    output = destination_dir / "reference-normalized.wav"
    command = [
        ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(source), "-t", "31", "-vn", "-ac", "1", "-ar", "24000",
        "-c:a", "pcm_s16le", str(output),
    ]
    try:
        result = subprocess.run(
            command, stdin=subprocess.DEVNULL, capture_output=True, text=True,
            timeout=90, check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        output.unlink(missing_ok=True)
        raise ReferenceAudioError("تبدیل فایل صوتی بیش از حد طول کشید.") from exc
    except OSError as exc:
        output.unlink(missing_ok=True)
        raise ReferenceAudioError("اجرای مبدل صوتی ناموفق بود.") from exc

    if result.returncode != 0 or not output.is_file() or output.stat().st_size <= 44:
        output.unlink(missing_ok=True)
        raise ReferenceAudioError("فرمت فایل پشتیبانی نمی‌شود یا فایل صوتی آسیب‌دیده است.")

    try:
        info = sf.info(str(output))
    except Exception as exc:
        output.unlink(missing_ok=True)
        raise ReferenceAudioError("فایل صوتی تبدیل‌شده معتبر نیست.") from exc

    if info.frames <= 0 or info.duration <= 0:
        output.unlink(missing_ok=True)
        raise ReferenceAudioError("فایل صوتی خالی یا نامعتبر است.")
    if info.duration > 30:
        output.unlink(missing_ok=True)
        raise ReferenceAudioError("مدت صدای مرجع نباید بیشتر از ۳۰ ثانیه باشد.")
    if info.samplerate != 24000 or info.channels != 1 or info.subtype != "PCM_16":
        output.unlink(missing_ok=True)
        raise ReferenceAudioError("استانداردسازی فایل صوتی کامل نشد.")
    return output
