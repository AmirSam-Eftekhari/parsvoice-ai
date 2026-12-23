"""AST scan of Python files that would run under ``trust_remote_code=True``.

This is a *triage aid* for a human reviewer, not a security guarantee: it lists
imports and calls that deserve a manual look (network, processes, dynamic code,
pickle, file deletion). Absence of findings does not mean the code is safe.
"""
from __future__ import annotations

import ast
from dataclasses import dataclass

RISKY_MODULES = {
    "subprocess": "process execution", "socket": "network", "requests": "network",
    "urllib": "network", "urllib3": "network", "http": "network", "httpx": "network",
    "aiohttp": "network", "ftplib": "network", "smtplib": "network", "telnetlib": "network",
    "pickle": "unsafe deserialisation", "dill": "unsafe deserialisation",
    "marshal": "unsafe deserialisation", "ctypes": "native code", "cffi": "native code",
    "pty": "process execution", "webbrowser": "launches browser",
}
RISKY_CALLS = {
    "eval": "dynamic code", "exec": "dynamic code", "compile": "dynamic code",
    "__import__": "dynamic import", "os.system": "process execution",
    "os.popen": "process execution", "os.remove": "file deletion", "os.unlink": "file deletion",
    "os.rmdir": "file deletion", "shutil.rmtree": "file deletion",
    "importlib.import_module": "dynamic import", "torch.load": "pickle-based load (check weights_only)",
    "pickle.load": "unsafe deserialisation", "pickle.loads": "unsafe deserialisation",
    "yaml.load": "unsafe deserialisation unless SafeLoader",
}


@dataclass(frozen=True)
class Finding:
    file: str
    line: int
    kind: str  # 'import' | 'call' | 'syntax'
    name: str
    reason: str


def _dotted(node: ast.AST) -> str | None:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def scan_python_source(source: str, filename: str = "<string>") -> list[Finding]:
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as e:
        return [Finding(filename, e.lineno or 0, "syntax", "SyntaxError", str(e))]
    out: list[Finding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                top = a.name.split(".")[0]
                if top in RISKY_MODULES:
                    out.append(Finding(filename, node.lineno, "import", a.name, RISKY_MODULES[top]))
        elif isinstance(node, ast.ImportFrom) and node.module:
            top = node.module.split(".")[0]
            if top in RISKY_MODULES:
                out.append(Finding(filename, node.lineno, "import", node.module, RISKY_MODULES[top]))
        elif isinstance(node, ast.Call):
            name = _dotted(node.func)
            if name in RISKY_CALLS:
                out.append(Finding(filename, node.lineno, "call", name, RISKY_CALLS[name]))
    return sorted(out, key=lambda f: (f.file, f.line))


def _kw(node: ast.Call, name: str) -> ast.keyword | None:
    return next((k for k in node.keywords if k.arg == name), None)


def check_load_calls(source: str, filename: str = "<string>") -> list[Finding]:
    """Hard checks (not triage) for unsafe deserialisation settings.

    * ``torch.load`` must pass a literal ``weights_only=True``.
    * ``np.load`` / ``numpy.load`` must not enable ``allow_pickle`` (NumPy's default is False).
    Returns findings of kind ``"unsafe_load"``; an empty list means the rules hold.
    """
    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as e:
        return [Finding(filename, e.lineno or 0, "syntax", "SyntaxError", str(e))]
    out: list[Finding] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _dotted(node.func)
        if name == "torch.load":
            kw = _kw(node, "weights_only")
            if not (kw and isinstance(kw.value, ast.Constant) and kw.value.value is True):
                out.append(Finding(filename, node.lineno, "unsafe_load", name,
                                   "torch.load without literal weights_only=True"))
        elif name in ("np.load", "numpy.load"):
            kw = _kw(node, "allow_pickle")
            if kw and not (isinstance(kw.value, ast.Constant) and kw.value.value is False):
                out.append(Finding(filename, node.lineno, "unsafe_load", name,
                                   "allow_pickle enabled or not a literal False"))
    return sorted(out, key=lambda f: (f.file, f.line))
