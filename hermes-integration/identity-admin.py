"""Explicitly bind this Hermes profile's authenticated API owner to an existing personal identity."""
import argparse
import json
import os
from pathlib import Path
import tempfile

from identity_binding import validate
from portable import default_home


def bind(home, platform, sender):
    value = validate({'version': 1, 'api_owner': {'platform': platform, 'sender_id': sender}})
    folder = home.expanduser().resolve() / 'state/xiaonuan-soul'
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    path = folder / 'identity-bindings.json'
    # This is explicit pairing, never an implicit migration or overwrite.
    fd, temporary = tempfile.mkstemp(prefix='.identity-', dir=folder)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write('\n'); stream.flush(); os.fsync(stream.fileno())
        os.link(temporary, path)  # Atomic publication, fails if the destination exists.
        if os.name != 'nt':
            directory = os.open(folder, os.O_RDONLY)
            try: os.fsync(directory)
            finally: os.close(directory)
    finally:
        os.unlink(temporary)
    print('Identity binding:', path)
    print('Applies to ALL authenticated api_server/api private sessions in this Hermes profile.')
    return path


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--home', type=Path, default=default_home())
    parser.add_argument('--owner-platform', required=True)
    parser.add_argument('--owner-id', required=True)
    args = parser.parse_args()
    bind(args.home, args.owner_platform, args.owner_id)
