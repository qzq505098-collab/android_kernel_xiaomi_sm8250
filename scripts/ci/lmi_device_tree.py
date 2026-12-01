"""Verify the device-tree payload produced by the tested lmi DTC toolchain."""
import hashlib
import struct

EXPECTED_DTB = ['c68add955a854964310aabbe304c6a0a709d24ca4e2d10684d87ce61aebe1d76', '209a9deb67541119553ab26510837d9a280c370ab495524da7946383537f42c8', 'dacc85f02c9f9fc467d4e6e9df067b1cc7420532ee7f812a28b5a0a8a2a48826']
EXPECTED_DTBO = "40215118dd8a39ee6f279fb1771e3713711379f60ab03bd7ae2234ba0df294a3"

def verify_lmi_device_trees(dtb, dtbo):
    if hashlib.sha256(dtbo).hexdigest() != EXPECTED_DTBO:
        raise ValueError("lmi DTBO differs from the tested DTC 1.7 payload; review the overlay before device testing")
    offset = 0
    actual = []
    while offset < len(dtb):
        if len(dtb) - offset < 8:
            raise ValueError("Truncated lmi DTB header")
        magic, size = struct.unpack_from(">2I", dtb, offset)
        if magic != 0xd00dfeed or size < 40 or size > len(dtb) - offset:
            raise ValueError("Invalid lmi DTB record")
        actual.append(hashlib.sha256(dtb[offset:offset + size]).hexdigest())
        offset += size
    if sorted(actual) != sorted(EXPECTED_DTB):
        raise ValueError("lmi base DTB differs from tested kona revisions")
