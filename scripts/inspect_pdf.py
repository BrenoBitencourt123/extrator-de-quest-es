"""Script de diagnóstico: inspeciona o text_dict do PDF."""
import fitz
import sys

pdf_path = sys.argv[1] if len(sys.argv) > 1 else "c:/Users/breno/Downloads/Enem 2020/Enem 2020 dia 2.pdf"
page_idx = int(sys.argv[2]) if len(sys.argv) > 2 else 2

doc = fitz.open(pdf_path)
page = doc[page_idx]
blocks = page.get_text("dict")["blocks"]
print(f"Página {page_idx+1}: {len(blocks)} blocos\n")

for i, b in enumerate(blocks):
    if b["type"] != 0:
        continue
    for line in b["lines"]:
        text = "".join(s["text"] for s in line["spans"])
        flags = [s.get("flags", 0) for s in line["spans"]]
        sizes = [round(s.get("size", 0), 1) for s in line["spans"]]
        bold = any(f & 16 for f in flags)
        bbox = line.get("bbox", (0,0,0,0))
        print(f"y={bbox[1]:.0f} | bold={bold} | sz={sizes[:2]} | {repr(text[:100])}")

doc.close()
