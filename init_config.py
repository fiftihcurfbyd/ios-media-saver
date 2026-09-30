import json,secrets
from pathlib import Path
p=Path(__file__).parent/"config.json"
if p.exists(): raise SystemExit("config.json already exists; preserved")
p.write_text(json.dumps({"key":secrets.token_urlsafe(32),"install":secrets.token_urlsafe(24),"base":"http://8.148.80.98/media-saver"},indent=2))
p.chmod(0o600)
print("Created local config.json")
