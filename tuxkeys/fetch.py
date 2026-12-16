"""Downloads, for the two things TuxKeys ever asks the internet: a voice you choose and a new version of itself."""
import hashlib
import urllib.request


class Damaged(Exception):
    pass


def fetch(address, size, kind, wanted, tell=lambda more: None, cancelled=lambda: False):
    """The whole file in memory, or an error: nothing half done reaches the disk."""
    total, sums, parts = 0, hashlib.new(kind), []
    with urllib.request.urlopen(urllib.request.Request(address, headers={"User-Agent": "TuxKeys"}), timeout=30) as reply:
        while True:
            part = reply.read(1 << 16)
            if not part:
                break
            total += len(part)
            if total > size or cancelled():
                raise Damaged
            sums.update(part)
            parts.append(part)
            tell(len(part))
    if wanted and sums.hexdigest() != wanted:
        raise Damaged
    return b"".join(parts)
