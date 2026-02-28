"""Debug da questão 95 — ver todos os text_lines no bloco."""
import sys
sys.path.insert(0, "c:/Users/breno/Desktop/question-extractor")

import fitz

pdf = "c:/Users/breno/Downloads/Enem 2020/Enem 2020 dia 2.pdf"
doc = fitz.open(pdf)
# Página 4 (idx=3)
page = doc[3]
blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_PRESERVE_SPANS)["blocks"]
scale = 200 / 72  # 200 DPI

print("Todos os blocos da página 4 (filtrado y 50..330):\n")
for b in blocks:
    if b["type"] != 0:
        continue
    for line in b["lines"]:
        bbox = line["bbox"]
        y0 = bbox[1] * scale
        y1 = bbox[3] * scale
        x0 = bbox[0] * scale
        if not (50 < y0 < 330):
            continue
        text = "".join(s["text"] for s in line["spans"])
        sizes = [round(s.get("size",0),1) for s in line["spans"]]
        bold = any(s.get("flags",0) & 16 for s in line["spans"])
        print(f"  y=[{y0:.0f},{y1:.0f}] x={x0:.0f} bold={bold} sz={sizes[:2]} | {repr(text[:80])}")

doc.close()
