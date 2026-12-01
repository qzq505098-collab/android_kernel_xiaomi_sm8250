import hashlib
import struct
import urllib.parse
import urllib.request

def download(asset, path):
    url = urllib.parse.urlparse(asset["url"])
    if url.scheme != "https" or url.netloc != "github.com":
        raise ValueError("Invalid release asset host")
    request = urllib.request.Request(url.geturl(), headers={"User-Agent": "lmi-finasu-build"})
    digest = hashlib.sha256()
    with urllib.request.urlopen(request, timeout=90) as response, path.open("wb") as target:
        while chunk := response.read(1024 * 1024):
            target.write(chunk)
            digest.update(chunk)
    if digest.hexdigest() != asset["sha256"]:
        raise ValueError(f"Release asset SHA-256 mismatch: {path.name}")


def field(data, offset):
    if offset < 0 or offset + 4 > len(data):
        raise ValueError("Truncated APK signing field")
    length = struct.unpack_from("<I", data, offset)[0]
    start = offset + 4
    end = start + length
    if end > len(data):
        raise ValueError("Truncated APK signing field")
    return data[start:end], end


def certificate(apk):
    end = len(apk) - 22
    first = max(0, end - 65535)
    while end >= first:
        if apk[end:end + 4] == b"PK\x05\x06":
            comment = struct.unpack_from("<H", apk, end + 20)[0]
            if end + 22 + comment == len(apk):
                break
        end -= 1
    if end < first:
        raise ValueError("APK ZIP trailer missing")
    central = struct.unpack_from("<I", apk, end + 16)[0]
    if central < 32 or central > end or apk[central - 16:central] != b"APK Sig Block 42":
        raise ValueError("APK signing block missing")
    size = struct.unpack_from("<Q", apk, central - 24)[0]
    start = central - size - 8
    if start < 0 or size < 24 or struct.unpack_from("<Q", apk, start)[0] != size:
        raise ValueError("Malformed APK signing block")

    offset = start + 8
    limit = central - 24
    signing_blocks = []
    while offset < limit:
        if offset + 12 > limit:
            raise ValueError("Truncated APK signature entry")
        length, scheme = struct.unpack_from("<QI", apk, offset)
        stop = offset + 8 + length
        if length < 4 or stop > limit:
            raise ValueError("Malformed APK signature entry")
        if scheme == 0x7109871A:
            signing_blocks.append(apk[offset + 12:stop])
        offset = stop
    if len(signing_blocks) != 1:
        raise ValueError("Expected one APK v2 signing block")

    signers, _ = field(signing_blocks[0], 0)
    signer, used = field(signers, 0)
    if used != len(signers):
        raise ValueError("Expected one APK v2 signer")
    signed_data, _ = field(signer, 0)
    _, cert_offset = field(signed_data, 0)
    certs, _ = field(signed_data, cert_offset)
    cert, _ = field(certs, 0)
    if not cert or cert[0] != 0x30:
        raise ValueError("APK signer certificate missing")
    return cert
