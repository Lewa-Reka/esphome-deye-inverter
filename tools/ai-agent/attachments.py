import re
import urllib.error
import urllib.parse
import urllib.request

URL = re.compile(r"https://github\.com/user-attachments/(?:assets/[0-9a-f-]{36}|files/\d+/[\w.%+-]*\w)|https://user-images\.githubusercontent\.com/[\w./%-]+")
HOSTS = re.compile(r"github\.com|[\w-]+\.githubusercontent\.com|github-production-[\w-]+\.s3\.amazonaws\.com")
IMAGES = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpg", b"GIF8": "gif", b"RIFF": "webp"}
MOST, IMAGE_BYTES, TEXT_BYTES = 12, 8_000_000, 20_000_000


def allowed(url):
    parts = urllib.parse.urlsplit(url)
    return parts.scheme == "https" and HOSTS.fullmatch(parts.netloc) is not None


class SameHosts(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, url):
        if not allowed(url):
            raise urllib.error.URLError("redirect to another host")
        return super().redirect_request(request, file, code, message, headers, url)


def download(url):
    with urllib.request.build_opener(SameHosts).open(url, timeout=30) as reply:
        return reply.read(TEXT_BYTES + 1)


def recognise(data):
    for start, kind in IMAGES.items():
        if data.startswith(start) and (kind != "webp" or data[8:12] == b"WEBP"):
            return (kind, data) if len(data) <= IMAGE_BYTES else (None, "too large")
    if len(data) > TEXT_BYTES:
        return None, "too large"
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, "neither a picture nor text"
    if "\0" in text:
        return None, "neither a picture nor text"
    return "txt", "".join(c for c in text if c in "\n\t" or c.isprintable()).encode()


def fetch(messages, folder, get=download):
    wanted = [(number, url) for number, message in enumerate(messages, 1) for url in dict.fromkeys(URL.findall(message["body"]))]
    first = [item for item in wanted if item[0] == 1][:MOST]
    rest = [item for item in wanted if item[0] != 1]
    chosen = first + rest[max(0, len(rest) - (MOST - len(first))):]
    notes = {}
    for index, (number, url) in enumerate(wanted, 1):
        if (number, url) not in chosen:
            notes.setdefault(number, []).append("one more, not opened: too many")
            continue
        try:
            kind, data = recognise(get(url))
        except (OSError, ValueError) as error:
            kind, data = None, f"could not be downloaded ({type(error).__name__})"
        if kind is None:
            notes.setdefault(number, []).append(f"one, not opened: {data}")
            continue
        folder.mkdir(exist_ok=True)
        name = f"{number}-{index}.{kind}"
        (folder / name).write_bytes(data)
        notes.setdefault(number, []).append(f"{folder.name}/{name}")
    return notes
