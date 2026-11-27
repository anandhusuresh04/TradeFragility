import json
from pathlib import Path
from datetime import datetime, timezone
from .validation import sha256
from .config import AcquisitionError

def now():
    return datetime.now(timezone.utc).isoformat()

def write_json(path, data):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path)

def file_records(folder):
    return [{'path': p.relative_to(folder).as_posix(), 'bytes': p.stat().st_size, 'sha256': sha256(p)}
            for p in sorted(folder.rglob('*')) if p.is_file() and p.name != 'manifest.json']

def verify_folder(folder):
    try:
        m = json.loads((folder/'manifest.json').read_text(encoding='utf-8'))
        if not m['files'] or m['status'] != 'success' or file_records(folder) != m['files']:
            raise AcquisitionError(f'Integrity mismatch: {folder}')
        return m
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise AcquisitionError(f'Invalid manifest: {folder}: {e}') from e
