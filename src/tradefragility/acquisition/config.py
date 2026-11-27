from pathlib import Path
import re
import yaml

class AcquisitionError(RuntimeError):
    """Expected acquisition or validation failure."""

def load_config(root):
    path = Path(root).resolve() / 'configs/sources.yaml'
    try:
        cfg = yaml.safe_load(path.read_text(encoding='utf-8-sig'))
        for key in ('reserve_bytes','max_api_bytes','max_pages'):
            if type(cfg['settings'][key]) is not int or cfg['settings'][key] <= 0:
                raise ValueError(f'invalid {key}')
        for name, s in cfg['sources'].items():
            if not re.fullmatch(r'[a-z0-9_]+', name):
                raise ValueError('invalid source ID')
            if not s['url'].startswith('https://'):
                raise ValueError('HTTPS required')
            if s['kind'] not in ('zip','wdi'):
                raise ValueError('unsupported source kind')
            if not re.fullmatch(r'[A-Za-z0-9_-]+', s['version']):
                raise ValueError('invalid version')
            for k in ('provider','license','documentation'):
                if not s[k]: raise ValueError(f'missing {k}')
            if s['kind'] == 'zip':
                for filename in [s['filename'], *s['members']]:
                    if not re.fullmatch(r'[A-Za-z0-9_.-]+', filename) or filename in ('.','..'):
                        raise ValueError('unsafe filename')
            else:
                a,b = s['years']
                if not (1900 <= a <= b <= 2100): raise ValueError('invalid years')
                if not s['indicators'] or len(set(s['indicators'])) != len(s['indicators']): raise ValueError('invalid indicators')
                if any(not re.fullmatch(r'[A-Z0-9.]+', i) for i in s['indicators']): raise ValueError('invalid indicator code')
        for ids in cfg['profiles'].values():
            if not ids or any(i not in cfg['sources'] for i in ids): raise ValueError('invalid profile')
        return cfg
    except (OSError, ValueError, TypeError, KeyError, AttributeError, yaml.YAMLError) as e:
        raise AcquisitionError(f'Invalid registry {path}: {e}') from e
