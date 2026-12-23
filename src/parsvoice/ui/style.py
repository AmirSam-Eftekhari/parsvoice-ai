"""Design system: CSS + <head> snippet. Fully offline (system fonts only, no CDN, no Google Fonts)."""
from __future__ import annotations

HEAD = """<meta name="color-scheme" content="dark">
<script>
(function () {
  var d = document.documentElement;
  d.lang = 'fa'; d.dir = 'rtl';
  function dark() { if (document.body) document.body.classList.add('dark'); }
  dark();
  document.addEventListener('DOMContentLoaded', dark);
  new MutationObserver(dark).observe(d, {childList: true});
})();
</script>"""

CSS = r"""
:root, .dark, .gradio-container {
  --pv-bg:#0b0d14; --pv-surface:#11141e; --pv-raised:#171b29; --pv-line:#242a3b; --pv-line-2:#323a55;
  --pv-text:#e8ebf5; --pv-muted:#98a1ba; --pv-faint:#6b7491;
  --pv-violet:#8b7cf6; --pv-cyan:#4fd1e8; --pv-ok:#4ade9c; --pv-warn:#f0b35a; --pv-err:#f07178;
  --pv-grad:linear-gradient(100deg,#7c6cf0 0%,#4fb6e8 100%);
  --pv-font:"Vazirmatn","Vazir","IRANSansX","Segoe UI",Tahoma,"Noto Sans Arabic",system-ui,sans-serif;
  --pv-mono:"Cascadia Mono","JetBrains Mono",Consolas,"SFMono-Regular",monospace;
  /* map our palette onto Gradio's theme variables (names are stable across Gradio 5 and 6) */
  --body-background-fill:var(--pv-bg); --background-fill-primary:var(--pv-surface); --background-fill-secondary:var(--pv-raised);
  --block-background-fill:transparent; --panel-background-fill:var(--pv-surface);
  --body-text-color:var(--pv-text); --body-text-color-subdued:var(--pv-muted);
  --block-label-text-color:var(--pv-muted); --block-title-text-color:var(--pv-text); --block-info-text-color:var(--pv-faint);
  --border-color-primary:var(--pv-line); --block-border-color:transparent; --input-border-color:var(--pv-line-2);
  --input-background-fill:#0e111a; --input-background-fill-focus:#0e111a; --input-border-color-focus:var(--pv-violet);
  --input-placeholder-color:var(--pv-faint); --color-accent:var(--pv-violet); --slider-color:var(--pv-violet);
  --button-primary-background-fill:var(--pv-grad); --button-primary-background-fill-hover:linear-gradient(100deg,#8b7cf6 0%,#5cc3ee 100%);
  --button-primary-text-color:#0a0c14; --button-primary-border-color:transparent;
  --button-secondary-background-fill:var(--pv-raised); --button-secondary-background-fill-hover:#1e2335;
  --button-secondary-text-color:var(--pv-text); --button-secondary-border-color:var(--pv-line-2);
  --shadow-drop:none; --shadow-drop-lg:none; --block-shadow:none;
  --radius-lg:10px; --radius-md:8px; --radius-sm:6px;
}
html, body, gradio-app, .gradio-container, .gradio-container .main, .gradio-container .wrap { background:var(--pv-bg) !important; }
body, .gradio-container, .gradio-container * { font-family:var(--pv-font); }
.gradio-container { max-width:1240px !important; margin:0 auto; padding:0 20px 32px !important; color:var(--pv-text); direction:rtl; }
.gradio-container footer, .gradio-container .built-with { display:none !important; }
.gradio-container .block, .gradio-container .form { box-shadow:none !important; }
.pv-ltr, .ltr textarea, .ltr input, .pv-tech pre, .pv-table .pv-ltr { direction:ltr; unicode-bidi:isolate; }
.ltr textarea { font-family:var(--pv-mono) !important; font-size:12.5px !important; text-align:left; }
/* gr.HTML wrappers carry dir=ltr in Gradio 6; our fragments are Persian-first (technical islands set dir=ltr themselves) */
.gradio-container .html-container, .gradio-container .prose { direction:rtl !important; text-align:start; }
code, pre { font-family:var(--pv-mono); }

/* ---------- header ---------- */
.pv-header { display:flex; align-items:center; justify-content:space-between; gap:16px; flex-wrap:wrap; padding:22px 4px 18px; }
.pv-brand { display:flex; align-items:center; gap:14px; }
.pv-mark { width:44px; height:44px; flex:none; }
.pv-wordmark { font-size:26px; font-weight:700; letter-spacing:-.4px; line-height:1.1; color:#f3f5fc; }
.pv-wordmark span { margin-inline-start:6px; color:var(--pv-violet); }
.pv-tagline { color:var(--pv-muted); font-size:13.5px; margin-top:4px; }
.pv-badges { display:flex; gap:8px; flex-wrap:wrap; }
.pv-badge, .pv-chip { display:inline-flex; align-items:center; gap:6px; border:1px solid var(--pv-line-2); color:var(--pv-muted);
  border-radius:999px; padding:3px 11px; font-size:12px; white-space:nowrap; }
.pv-badge-warn { border-color:#5c4a24; color:var(--pv-warn); }
.pv-chip { padding:1px 9px; font-size:11.5px; color:var(--pv-cyan); border-color:#25505c; margin-inline-start:auto; }

/* ---------- cards & sections ---------- */
.pv-card { background:var(--pv-surface) !important; border:1px solid var(--pv-line) !important; border-radius:14px !important;
  padding:20px !important; gap:14px !important; }
.pv-card > .block, .pv-card .block { background:transparent !important; border:0 !important; padding:0 !important; }
.pv-card .form { background:transparent !important; border:0 !important; }
.pv-card .block { width:100% !important; min-width:0 !important; }
.pv-sec h2 { margin:0; font-size:16px; font-weight:650; color:var(--pv-text); }
.pv-sec-row { display:flex; align-items:center; gap:10px; }
.pv-step { width:24px; height:24px; border-radius:7px; display:inline-flex; align-items:center; justify-content:center;
  font-size:12.5px; font-weight:700; color:#0a0c14; background:var(--pv-grad); flex:none; }
.pv-hint { margin:8px 0 0; color:var(--pv-muted); font-size:13px; line-height:1.9; }
.pv-sub { color:var(--pv-muted); font-size:12.5px; margin-bottom:8px; }
.pv-empty { color:var(--pv-faint); font-size:13px; padding:14px; text-align:center; border:1px dashed var(--pv-line-2); border-radius:10px; }
.pv-prose { color:var(--pv-muted); font-size:14px; line-height:2; }
.pv-prose h3 { color:var(--pv-text); font-size:15px; margin:18px 0 6px; }
.pv-prose ul { padding-inline-start:20px; margin:0; }

/* ---------- inputs ---------- */
.gradio-container label > span, .gradio-container .block-title, .gradio-container .block-info { font-size:13px !important; }
.gradio-container textarea, .gradio-container input[type=text], .gradio-container input[type=number] {
  border-radius:10px !important; transition:border-color .15s, box-shadow .15s; }
.gradio-container textarea { line-height:2 !important; font-size:15px !important; }
.gradio-container textarea:focus, .gradio-container input:focus-visible {
  border-color:var(--pv-violet) !important; box-shadow:0 0 0 3px rgba(139,124,246,.18) !important; outline:none !important; }
#pv-text textarea { font-size:16.5px !important; min-height:190px; }
.gradio-container button { border-radius:10px !important; transition:background .15s, border-color .15s, opacity .15s, transform .1s; }
.gradio-container button:focus-visible { outline:2px solid var(--pv-cyan) !important; outline-offset:2px; }
.gradio-container button:active:not(:disabled) { transform:translateY(1px); }
.gradio-container button.primary { font-weight:700 !important; color:#0a0c14 !important; }
.gradio-container button:disabled, .gradio-container button[disabled] { opacity:.45 !important; cursor:not-allowed !important; filter:saturate(.6); }
#gen-btn { min-height:52px; font-size:16px !important; }
.gradio-container .accordion, .gradio-container .label-wrap { border-color:var(--pv-line) !important; }
.gradio-container .tab-nav button, .gradio-container [role=tab] { font-size:14px; }
.gradio-container .tabs, .gradio-container .tab-wrapper { border-color:var(--pv-line) !important; }
.gradio-container .tab-container button.selected, .gradio-container [role=tab][aria-selected=true] { color:var(--pv-text) !important; }
#ref-audio, #ref-audio > div, #ref-audio .audio-container, #ref-audio [data-testid=audio] { width:100% !important; max-width:none !important; }
#ref-audio .upload-container { border:1px dashed var(--pv-line-2) !important; border-radius:12px !important; background:#0e111a !important; min-height:130px; }
#ref-audio .upload-container .wrap { background:transparent !important; width:auto !important; }
/* media timelines & numeric controls stay LTR even in an RTL page */
.gradio-container audio, .gradio-container [data-testid=waveform-slot], .gradio-container .waveform-container,
.gradio-container .controls, .gradio-container input[type=number] { direction:ltr; }
.gradio-container input[type=number] { text-align:left; }

/* ---------- engine bar ---------- */
#engine-bar { align-items:stretch; gap:12px; }
.pv-status { display:flex; gap:20px; align-items:flex-start; justify-content:space-between; flex-wrap:wrap; padding:16px 18px;
  border:1px solid var(--pv-line); border-radius:14px; background:var(--pv-surface); }
.pv-status-main { flex:1 1 320px; min-width:0; }
.pv-status-title { display:flex; align-items:center; gap:10px; font-weight:650; font-size:15px; }
.pv-status p { margin:6px 0 0; color:var(--pv-muted); font-size:13.5px; line-height:1.9; }
.pv-meta { margin-top:8px; color:var(--pv-faint); font-size:12.5px; }
.pv-dot { width:9px; height:9px; border-radius:50%; background:var(--pv-faint); flex:none; }
.pv-s-ready { border-color:#1f5a44; } .pv-s-ready .pv-dot { background:var(--pv-ok); box-shadow:0 0 10px rgba(74,222,156,.5); }
.pv-s-ready_to_load .pv-dot { background:var(--pv-cyan); }
.pv-s-loading { border-color:#3a3f7a; } .pv-s-loading .pv-dot { background:var(--pv-violet); animation:pv-pulse 1.2s ease-in-out infinite; }
.pv-s-blocked, .pv-s-unpinned, .pv-s-config_error { border-color:#5c4a24; } .pv-s-blocked .pv-dot, .pv-s-unpinned .pv-dot, .pv-s-config_error .pv-dot { background:var(--pv-warn); }
.pv-s-load_failed { border-color:#6a2c33; } .pv-s-load_failed .pv-dot { background:var(--pv-err); }
.pv-steps { list-style:none; margin:0; padding:0; display:flex; gap:6px; flex-wrap:wrap; align-items:center; }
.pv-st { display:flex; align-items:center; gap:7px; font-size:12.5px; color:var(--pv-faint); padding:4px 10px 4px 12px; border:1px solid var(--pv-line); border-radius:999px; }
.pv-st-dot { width:16px; height:16px; border-radius:50%; border:1.5px solid var(--pv-line-2); display:inline-flex; align-items:center; justify-content:center; }
.pv-st-dot svg { width:11px; height:11px; }
.pv-st-ok { color:var(--pv-ok); border-color:#1f5a44; } .pv-st-ok .pv-st-dot { border-color:var(--pv-ok); }
.pv-st-error { color:var(--pv-err); border-color:#6a2c33; } .pv-st-error .pv-st-dot { border-color:var(--pv-err); }
.pv-st-active { color:var(--pv-cyan); border-color:#25505c; } .pv-st-active .pv-st-dot { border-color:var(--pv-cyan); }
.pv-st-busy { color:var(--pv-violet); border-color:#3a3f7a; } .pv-st-busy .pv-st-dot { border-color:var(--pv-violet); border-top-color:transparent; animation:pv-rot .9s linear infinite; }
#engine-actions { min-width:190px !important; max-width:230px; gap:8px; justify-content:center; }
.pv-tech { margin-top:8px; font-size:12.5px; } .pv-tech summary { cursor:pointer; color:var(--pv-muted); }
.pv-tech pre { margin:6px 0 0; padding:10px 12px; background:#0b0e16; border:1px solid var(--pv-line); border-radius:8px; white-space:pre-wrap; word-break:break-word; color:#c9d0e6; text-align:left; }

/* ---------- text stats / preview ---------- */
.pv-stats-row { display:flex; justify-content:space-between; gap:12px; flex-wrap:wrap; font-size:12.5px; color:var(--pv-muted); }
.pv-stats b { color:var(--pv-text); }
.pv-meter { height:3px; border-radius:3px; background:var(--pv-line); margin-top:8px; overflow:hidden; }
.pv-meter i { display:block; height:100%; background:var(--pv-grad); border-radius:3px; transition:width .25s ease; }
.pv-over b { color:var(--pv-err); } .pv-over .pv-meter i { background:var(--pv-err); }
.pv-chunks ol { list-style:none; margin:0; padding:0; display:flex; flex-direction:column; gap:6px; max-height:260px; overflow:auto; }
.pv-chunks li { display:flex; gap:10px; align-items:baseline; padding:8px 10px; background:#0e111a; border:1px solid var(--pv-line); border-radius:8px; font-size:13.5px; line-height:1.9; }
.pv-chunk-n { color:var(--pv-violet); font-weight:700; min-width:20px; }
.pv-chunk-t { flex:1; min-width:0; overflow-wrap:anywhere; }
.pv-chunk-len { color:var(--pv-faint); font-size:11.5px; white-space:nowrap; }
.pv-note { padding:10px 12px; border-radius:10px; font-size:13px; line-height:1.9; margin-bottom:10px; border:1px solid var(--pv-line); background:#0e111a; color:var(--pv-muted); }
.pv-note ul { margin:4px 0 0; padding-inline-start:18px; }
.pv-note-warn { border-color:#5c4a24; background:#17130b; color:#e5cfa3; }
.pv-note-err { border-color:#6a2c33; background:#190e11; color:#f3b6ba; }
.pv-note-info { border-color:#25505c; background:#0b161a; color:#a8dbe6; }

/* ---------- voice reference ---------- */
.pv-callout { padding:12px 14px; border:1px solid #25505c; background:#0b161a; color:#b8dde6; border-radius:10px; font-size:13px; line-height:2; }
.pv-callout b { color:#e3f6fb; }
.pv-checks { display:flex; flex-direction:column; gap:8px; }
.pv-chk { display:flex; gap:10px; align-items:flex-start; font-size:13px; line-height:1.9; color:var(--pv-muted); }
.pv-ic { width:20px; height:20px; flex:none; display:inline-flex; align-items:center; justify-content:center; border-radius:50%; margin-top:2px; }
.pv-ic svg { width:14px; height:14px; }
.pv-chk-ok .pv-ic { color:var(--pv-ok); background:rgba(74,222,156,.12); }
.pv-chk-error .pv-ic { color:var(--pv-err); background:rgba(240,113,120,.12); } .pv-chk-error { color:#f3b6ba; }
.pv-chk-idle .pv-ic { color:var(--pv-faint); }

/* ---------- generate bar / gate ---------- */
#gen-bar { gap:10px; }
.pv-gate { font-size:12.5px; color:var(--pv-warn); line-height:1.8; } .pv-gate-ok { color:var(--pv-faint); }

/* ---------- output ---------- */
#card-output { border-color:#2d3560 !important; background:linear-gradient(180deg,#141830 0%,var(--pv-surface) 55%) !important; }
.pv-out-empty { text-align:center; color:var(--pv-faint); padding:18px 0 8px; }
.pv-out-empty svg { width:150px; height:50px; color:var(--pv-line-2); } .pv-out-empty p { margin:6px 0 0; font-size:13.5px; }
.pv-busy-row { display:flex; align-items:center; gap:10px; font-size:14px; flex-wrap:wrap; } .pv-busy-t { color:var(--pv-muted); font-size:12.5px; margin-inline-start:auto; }
.pv-meter-busy { height:4px; }
.pv-spin { width:16px; height:16px; border-radius:50%; border:2px solid var(--pv-line-2); border-top-color:var(--pv-violet); animation:pv-rot .8s linear infinite; }
.pv-done { display:flex; align-items:center; gap:10px; font-size:15px; } .pv-done .pv-ic { color:var(--pv-ok); background:rgba(74,222,156,.12); }
.pv-disclosure { margin:8px 0 0; color:var(--pv-muted); font-size:12.5px; }
.pv-error { border:1px solid #6a2c33; background:#190e11; border-radius:12px; padding:14px 16px; }
.pv-error-t { display:flex; gap:8px; align-items:center; color:#f6c0c4; } .pv-error-t svg { width:16px; height:16px; color:var(--pv-err); }
.pv-error p { margin:6px 0 0; color:#e8b9bd; font-size:13.5px; line-height:1.9; }
#out-audio { border:1px solid var(--pv-line-2) !important; border-radius:12px !important; background:#0e111a !important; padding:8px !important; }
.pv-tiles { display:grid; grid-template-columns:repeat(auto-fill,minmax(150px,1fr)); gap:10px; }
.pv-tile { background:#0e111a; border:1px solid var(--pv-line); border-radius:10px; padding:10px 12px; }
.pv-tile-l { color:var(--pv-faint); font-size:12px; } .pv-tile-v { font-size:17px; font-weight:650; margin-top:4px; }
.pv-tile-v small { font-size:11.5px; color:var(--pv-muted); font-weight:400; margin-inline-start:5px; }
.pv-table-wrap { overflow-x:auto; } .pv-table { width:100%; border-collapse:collapse; font-size:13px; }
.pv-table th, .pv-table td { padding:8px 10px; text-align:start; border-bottom:1px solid var(--pv-line); white-space:nowrap; }
.pv-table thead th { color:var(--pv-faint); font-weight:500; } .pv-kv th { color:var(--pv-muted); font-weight:500; width:38%; }
.pv-footer { text-align:center; color:var(--pv-faint); font-size:12px; line-height:2; padding:26px 0 4px; }

@keyframes pv-rot { to { transform:rotate(360deg); } }
@keyframes pv-pulse { 50% { opacity:.35; } }
@media (prefers-reduced-motion: reduce) { .gradio-container * { animation:none !important; transition:none !important; } }

/* ---------- responsive ---------- */
@media (max-width: 1024px) { .gradio-container { padding:0 14px 24px !important; } #engine-actions { max-width:none; } }
@media (max-width: 860px) {
  /* mobile is re-ordered, not squeezed: text -> voice -> settings -> preview -> generate -> output */
  #pv-main { flex-direction:column !important; gap:14px !important; }
  #col-primary, #col-secondary { display:contents !important; }
  #card-text { order:1; } #card-voice { order:2; } #card-settings { order:3; } #card-preview { order:4; }
  #gen-bar { order:5; position:sticky; bottom:0; z-index:30; background:rgba(11,13,20,.96); border-top:1px solid var(--pv-line);
    margin:0 -14px; padding:12px 14px calc(12px + env(safe-area-inset-bottom)) !important; border-radius:0 !important; }
  #card-output { order:6; }
  #engine-bar { flex-direction:column !important; } #engine-actions { flex-direction:row !important; flex-wrap:wrap; min-width:0 !important; width:100% !important; max-width:none !important; } #engine-actions > * { flex:1 1 140px; }
  .pv-header { padding-top:16px; } .pv-wordmark { font-size:22px; } .pv-steps { margin-top:6px; }
  .pv-tiles { grid-template-columns:repeat(2,1fr); } #pv-text textarea { min-height:150px; }
  .pv-card { padding:16px !important; }
}
@media (max-width: 420px) { .pv-badge { font-size:11px; padding:2px 9px; } .pv-tile-v { font-size:15px; } }
"""
