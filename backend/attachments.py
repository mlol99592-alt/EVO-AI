"""Only explicitly selected image revisions may enter local vision requests."""
from __future__ import annotations
import base64,hashlib
from pathlib import Path

def _read_image(path):
    path=Path(path).resolve()
    if path.suffix.lower() not in ('.png','.jpg','.jpeg','.webp'):raise ValueError('Select a PNG, JPEG or WebP image.')
    if path.stat().st_size>10_000_000:raise ValueError('Image attachments are limited to 10 MB.')
    raw=path.read_bytes()
    if not raw.startswith((b'\x89PNG\r\n\x1a\n',b'\xff\xd8',b'RIFF')):raise ValueError('Invalid image content.')
    if len(raw)>10_000_000:raise ValueError('Image attachments are limited to 10 MB.')
    return path,raw

def inspect_image(path):
    path,raw=_read_image(path)
    return {'path':str(path),'name':path.name,'sha256':hashlib.sha256(raw).hexdigest()}

def encode_image(descriptor):
    _,raw=_read_image(descriptor['path'])
    if hashlib.sha256(raw).hexdigest()!=descriptor.get('sha256'):raise ValueError('An attached image changed on disk. Attach the updated image explicitly before sending.')
    return base64.b64encode(raw).decode('ascii')
