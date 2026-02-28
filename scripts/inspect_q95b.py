"""Debug mais amplo — ver toda a estrutura de blocos de texto da página 4."""
import sys
sys.path.insert(0, "c:/Users/breno/Desktop/question-extractor")

import fitz

pdf = "c:/Users/breno/Downloads/Enem 2020/Enem 2020 dia 2.pdf"
doc = fitz.open(pdf)
page = doc[3]  # página 4
scale = 200 / 72
w_px = int(page.rect.width * scale)
h_px = int(page.rect.height * scale)
print(f"Página 4: {w_px}x{h_px}px | split_x estimado={w_px//2}")

blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_PRESERVE_SPANS)["blocks"]
print(f"\nTODOS blocos texto (y em px, x em px):\n")
for b in blocks:
    if b["type"] != 0:
        continue
    for line in b["lines"]:
        bbox = line["bbox"]
        y0 = int(bbox[1] * scale)
        x0 = int(bbox[0] * scale)
        text = "".join(s["text"] for s in line["spans"])[:80]
        sizes = [round(s.get("size", 0), 1) for s in line["spans"]]
        bold = any(s.get("flags", 0) & 16 for s in line["spans"])
        col = "L" if x0 < w_px // 2 else "R"
        print(f"  [{col}] y={y0:4d} x={x0:4d} bold={str(bold):<5} sz={str(sizes[:2]):<12} | {repr(text)}")

doc.close()
