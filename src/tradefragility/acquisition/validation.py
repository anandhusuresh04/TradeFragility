import csv
import hashlib
import shutil
import zipfile
from pathlib import Path, PurePosixPath
from .config import AcquisitionError

def sha256(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest() if hasattr(hashlib,'file_digest') else _digest(f)

def _digest(f):
    h = hashlib.sha256()
    for block in iter(lambda: f.read(1024*1024), b''): h.update(block)
    return h.hexdigest()

def require_space(path, needed, reserve):
    free = shutil.disk_usage(path).free
    if free < needed + reserve:
        raise AcquisitionError(f'Insufficient disk space: free={free}, need={needed+reserve} bytes')
    return free

def extract_selected(archive, dest, members, reserve):
    """Extract exact approved basenames, never trust archive paths."""
    dest = Path(dest)
    with zipfile.ZipFile(archive) as z:
        selected = {}
        for info in z.infolist():
            p = PurePosixPath(info.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in info.filename or ':' in info.filename:
                raise AcquisitionError('Unsafe ZIP path')
            if info.is_dir(): continue
            if p.name in members:
                if p.name in selected or (info.external_attr >> 16) & 0o170000 == 0o120000:
                    raise AcquisitionError('Ambiguous or unsafe ZIP member')
                selected[p.name] = info
        if set(selected) != set(members):
            raise AcquisitionError(f'Missing ZIP members: {set(members)-set(selected)}')
        require_space(dest, sum(i.file_size for i in selected.values()), reserve)
        for name, info in selected.items():
            target = dest / name
            with z.open(info) as src, target.open('xb') as out:
                shutil.copyfileobj(src, out, 1024*1024)
            with target.open(encoding='utf-8-sig', newline='') as f:
                reader = csv.reader(f)
                header = next(reader, [])
                if not set(members[name]).issubset(header) or next(reader, None) is None:
                    raise AcquisitionError(f'Unexpected or empty CSV: {name}')
    return list(selected)
