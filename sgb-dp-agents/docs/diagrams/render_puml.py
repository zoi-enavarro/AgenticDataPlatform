#!/usr/bin/env python3
import sys
import zlib
import urllib.request
from pathlib import Path

PLANTUML_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"

def encode_6bit(b):
    return PLANTUML_ALPHABET[b & 0x3F]

def encode_plantuml(text: str) -> str:
    # UTF-8 encode
    data = text.encode('utf-8')
    # Compress using zlib (raw deflate without zlib header)
    compressed = zlib.compress(data)[2:-4]
    
    res = []
    i = 0
    n = len(compressed)
    while i < n:
        b1 = compressed[i]
        b2 = compressed[i+1] if i + 1 < n else 0
        b3 = compressed[i+2] if i + 2 < n else 0
        
        c1 = b1 >> 2
        c2 = ((b1 & 0x3) << 4) | (b2 >> 4)
        c3 = ((b2 & 0xF) << 2) | (b3 >> 6)
        c4 = b3 & 0x3F
        
        res.append(encode_6bit(c1))
        res.append(encode_6bit(c2))
        if i + 1 < n:
            res.append(encode_6bit(c3))
        if i + 2 < n:
            res.append(encode_6bit(c4))
            
        i += 3
    return "".join(res)

import ssl

def render_puml(puml_path: Path, output_fmt: str = "png"):
    text = puml_path.read_text(encoding='utf-8')
    encoded = encode_plantuml(text)
    url = f"https://www.plantuml.com/plantuml/{output_fmt}/~1{encoded}"
    out_path = puml_path.with_suffix(f".{output_fmt}")
    
    print(f"Fetching {url} -> {out_path}")
    ctx = ssl._create_unverified_context()
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, context=ctx) as resp, open(out_path, 'wb') as out_file:
        out_file.write(resp.read())
    print(f"✅ Rendered successfully: {out_path}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python render_puml.py <file.puml> [png|svg]")
        sys.exit(1)
    puml_file = Path(sys.argv[1])
    fmt = sys.argv[2] if len(sys.argv) > 2 else "png"
    render_puml(puml_file, fmt)
