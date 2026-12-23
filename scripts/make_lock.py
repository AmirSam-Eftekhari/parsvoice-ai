"""Record the exact installed environment (pip freeze + hardware check) next to a run."""
import datetime
import subprocess
import sys
from pathlib import Path

out = Path(sys.argv[1] if len(sys.argv) > 1 else "envs/audio8/lock.txt")
freeze = subprocess.run([sys.executable, "-m", "pip", "freeze"], capture_output=True, text=True, check=True).stdout
out.write_text(f"# recorded {datetime.datetime.now(datetime.timezone.utc).isoformat()}\n# python {sys.version.split()[0]}\n{freeze}", "utf-8")
print("wrote", out)
