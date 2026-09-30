from pathlib import Path
import re,time
root=Path('/home/admin/media-saver/cache')
for folder in root.iterdir():
    if folder.is_dir() and re.fullmatch('[a-f0-9]{32}',folder.name) and time.time()-folder.stat().st_mtime>3600:
        for f in folder.iterdir():
            if f.is_file():f.unlink()
        folder.rmdir()
