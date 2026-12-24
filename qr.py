"""Minimal QR Code encoder — pure stdlib, no I/O.

FB-0358 (TV mode): the TV screen shows a QR code of the join URL so
players can scan it with their phones.  The live bot is stdlib-only
and there is no QR library in the repo, and an external QR API/CDN
would leak the room URL and break offline — so the encoder lives
here: byte mode, error-correction level M, versions 1-10 (byte
capacity 14-213, plenty for a join URL), mask chosen by the standard
penalty rules.  Output is a module matrix (list of rows of bools,
True = dark) or an SVG string with a 4-module quiet zone.

The tables below are the QR specification's EC-level-M block table
and alignment-pattern centres for versions 1-10; format/version
information is computed with its BCH code rather than table-copied.
"""

# version -> (ec codewords per block, ((blocks, data cw per block), ...))
_EC_M = {
    1: (10, ((1, 16),)),
    2: (16, ((1, 28),)),
    3: (26, ((1, 44),)),
    4: (18, ((2, 32),)),
    5: (24, ((2, 43),)),
    6: (16, ((4, 27),)),
    7: (18, ((4, 31),)),
    8: (22, ((2, 38), (2, 39))),
    9: (22, ((3, 36), (2, 37))),
    10: (26, ((4, 43), (1, 44))),
}

_ALIGNMENT = {
    1: (), 2: (6, 18), 3: (6, 22), 4: (6, 26), 5: (6, 30),
    6: (6, 34), 7: (6, 22, 38), 8: (6, 24, 42), 9: (6, 26, 46),
    10: (6, 28, 50),
}

_REMAINDER_BITS = {1: 0, 2: 7, 3: 7, 4: 7, 5: 7, 6: 7, 7: 0, 8: 0,
                   9: 0, 10: 0}

MAX_BYTES = 213  # version 10-M byte capacity


def _data_capacity(version):
    """Data codewords available at this version (EC level M)."""
    return sum(n * cw for n, cw in _EC_M[version][1])


def _byte_capacity(version):
    # Mode (4 bits) + length (8 bits up to V9, 16 bits at V10).
    header = 4 + (16 if version >= 10 else 8)
    return (_data_capacity(version) * 8 - header) // 8


# ---------- GF(256) arithmetic for Reed-Solomon ----------
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_generator(degree):
    """Generator polynomial prod_{i=0}^{degree-1} (x - alpha^i),
    coefficients highest-degree first (leading 1 omitted)."""
    poly = [1]
    for i in range(degree):
        poly = _poly_mul(poly, [1, _EXP[i]])
    return poly[1:]


def _poly_mul(p, q):
    out = [0] * (len(p) + len(q) - 1)
    for i, a in enumerate(p):
        for j, b in enumerate(q):
            out[i + j] ^= _gf_mul(a, b)
    return out


def _rs_ec(data, degree):
    """Error-correction codewords for one block."""
    gen = _rs_generator(degree)
    rem = [0] * degree
    for byte in data:
        factor = byte ^ rem.pop(0)
        rem.append(0)
        if factor:
            for i in range(degree):
                rem[i] ^= _gf_mul(gen[i], factor)
    return rem


# ---------- Bitstream ----------
def _data_codewords(payload, version):
    """payload bytes -> padded data codewords for the version."""
    bits = []

    def put(value, length):
        for i in range(length - 1, -1, -1):
            bits.append((value >> i) & 1)

    put(0b0100, 4)  # byte mode
    put(len(payload), 16 if version >= 10 else 8)
    for byte in payload:
        put(byte, 8)
    capacity = _data_capacity(version) * 8
    put(0, min(4, capacity - len(bits)))  # terminator
    while len(bits) % 8:
        bits.append(0)
    out = []
    for i in range(0, len(bits), 8):
        byte = 0
        for bit in bits[i:i + 8]:
            byte = (byte << 1) | bit
        out.append(byte)
    pad = (0xEC, 0x11)
    i = 0
    while len(out) < _data_capacity(version):
        out.append(pad[i % 2])
        i += 1
    return out


def _final_codewords(payload, version):
    """Data codewords split into blocks, EC added, interleaved."""
    ec_len, groups = _EC_M[version]
    data = _data_codewords(payload, version)
    blocks, ec_blocks, pos = [], [], 0
    for count, cw in groups:
        for _ in range(count):
            block = data[pos:pos + cw]
            pos += cw
            blocks.append(block)
            ec_blocks.append(_rs_ec(block, ec_len))
    out = []
    for i in range(max(len(b) for b in blocks)):
        for block in blocks:
            if i < len(block):
                out.append(block[i])
    for i in range(ec_len):
        for block in ec_blocks:
            out.append(block[i])
    return out


# ---------- Matrix ----------
def _format_bits(mask):
    """15-bit format information: EC level M (indicator 00) + mask,
    BCH(15,5) with generator 0x537, XOR mask 0x5412."""
    data = mask  # (0b00 << 3) | mask
    rem = data
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    return ((data << 10) | rem) ^ 0x5412


def _version_bits(version):
    """18-bit version information (versions >= 7), BCH(18,6),
    generator 0x1F25."""
    rem = version
    for _ in range(12):
        rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
    return (version << 12) | rem


_MASKS = (
    lambda r, c: (r + c) % 2 == 0,
    lambda r, c: r % 2 == 0,
    lambda r, c: c % 3 == 0,
    lambda r, c: (r + c) % 3 == 0,
    lambda r, c: (r // 2 + c // 3) % 2 == 0,
    lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
    lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
    lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
)


def _build_matrix(version, codewords, mask):
    size = version * 4 + 17
    mod = [[False] * size for _ in range(size)]
    func = [[False] * size for _ in range(size)]

    def setf(r, c, dark):
        if 0 <= r < size and 0 <= c < size:
            mod[r][c] = dark
            func[r][c] = True

    # Finder patterns + separators (7x7 pattern, 1-module light border).
    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if not (0 <= r < size and 0 <= c < size):
                    continue
                dark = (0 <= dr <= 6 and dc in (0, 6)
                        or 0 <= dc <= 6 and dr in (0, 6)
                        or 2 <= dr <= 4 and 2 <= dc <= 4)
                setf(r, c, dark)
    # Timing patterns.
    for i in range(size):
        if not func[6][i]:
            setf(6, i, i % 2 == 0)
        if not func[i][6]:
            setf(i, 6, i % 2 == 0)
    # Alignment patterns (skip the three overlapping the finders).
    centers = _ALIGNMENT[version]
    for r in centers:
        for c in centers:
            if func[r][c]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    setf(r + dr, c + dc,
                         max(abs(dr), abs(dc)) != 1)
    # Reserve format information + dark module.
    for i in range(9):
        if i != 6:
            setf(8, i, False)
            setf(i, 8, False)
    for i in range(8):
        setf(8, size - 1 - i, False)
        setf(size - 1 - i, 8, False)
    setf(size - 8, 8, True)  # dark module
    # Version information (versions >= 7).
    if version >= 7:
        bits = _version_bits(version)
        for i in range(18):
            dark = bool((bits >> i) & 1)
            setf(i // 3, size - 11 + i % 3, dark)
            setf(size - 11 + i % 3, i // 3, dark)
    # Data bits, zigzag from bottom-right in 2-column bands.
    bits = []
    for byte in codewords:
        for i in range(7, -1, -1):
            bits.append((byte >> i) & 1)
    bits.extend([0] * _REMAINDER_BITS[version])
    pos = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for c in (col, col - 1):
                if func[r][c]:
                    continue
                bit = bits[pos] if pos < len(bits) else 0
                pos += 1
                if _MASKS[mask](r, c):
                    bit ^= 1
                mod[r][c] = bool(bit)
        upward = not upward
        col -= 2
    # Format information (both copies).
    fmt = _format_bits(mask)
    for i in range(15):
        dark = bool((fmt >> i) & 1)
        # Around the top-left finder.
        if i < 6:
            mod[8][i] = dark
        elif i == 6:
            mod[8][7] = dark
        elif i == 7:
            mod[8][8] = dark
        elif i == 8:
            mod[7][8] = dark
        else:
            mod[14 - i][8] = dark
        # Split copies: top row right, left column bottom.
        if i < 8:
            mod[8][size - 1 - i] = dark
        else:
            mod[size - 15 + i][8] = dark
    mod[size - 8][8] = True  # dark module (format copy must not clear)
    return mod


def _penalty(mod):
    """Standard QR mask penalty score (lower is better)."""
    size = len(mod)
    score = 0
    lines = [row[:] for row in mod]
    lines += [[mod[r][c] for r in range(size)] for c in range(size)]
    # Rule 1: runs of >=5 same-colour modules.
    for line in lines:
        run_color, run_len = line[0], 1
        for cell in line[1:]:
            if cell == run_color:
                run_len += 1
            else:
                if run_len >= 5:
                    score += run_len - 2  # 3 + (len - 5)
                run_color, run_len = cell, 1
        if run_len >= 5:
            score += run_len - 2
    # Rule 2: 2x2 blocks of the same colour.
    for r in range(size - 1):
        for c in range(size - 1):
            if mod[r][c] == mod[r][c + 1] == mod[r + 1][c] == mod[r + 1][c + 1]:
                score += 3
    # Rule 3: finder-like 1:1:3:1:1 patterns with 4-module light run.
    pat_a = [True, False, True, True, True, False, True,
             False, False, False, False]
    pat_b = [False, False, False, False, True, False, True,
             True, True, False, True]
    for line in lines:
        for i in range(size - 10):
            window = line[i:i + 11]
            if window == pat_a or window == pat_b:
                score += 40
    # Rule 4: proportion of dark modules.
    dark = sum(sum(row) for row in mod)
    percent = dark * 100 // (size * size)
    score += (abs(percent - 50) // 5) * 10
    return score


def encode(text):
    """text (str) -> (version, matrix).  Raises ValueError if the
    UTF-8 payload exceeds version 10-M byte capacity."""
    payload = text.encode("utf-8")
    version = None
    for v in range(1, 11):
        if len(payload) <= _byte_capacity(v):
            version = v
            break
    if version is None:
        raise ValueError(
            f"payload too long for QR version 10-M ({len(payload)} bytes)")
    codewords = _final_codewords(payload, version)
    best, best_score = None, None
    for mask in range(8):
        matrix = _build_matrix(version, codewords, mask)
        score = _penalty(matrix)
        if best_score is None or score < best_score:
            best, best_score = matrix, score
    return version, best


def svg(text, border=4):
    """QR code as a standalone SVG string (white background, black
    modules, `border`-module quiet zone).  Scales via viewBox."""
    _version, mod = encode(text)
    size = len(mod)
    total = size + border * 2
    path = "".join(
        f"M{c + border} {r + border}h1v1h-1z"
        for r in range(size) for c in range(size) if mod[r][c])
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {total} {total}" '
        f'shape-rendering="crispEdges" role="img" '
        f'aria-label="QR code">'
        f'<rect width="{total}" height="{total}" fill="#ffffff"/>'
        f'<path d="{path}" fill="#000000"/></svg>')
