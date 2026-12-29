"""Write the synthetic sample PDF. Every name and figure in it is invented."""
from pathlib import Path

PAGES = [
    ["SYNTHETIC DOCUMENT - NOT A REAL CASE",
     "Lantern Orchard Co. and Pebblebrook Freight Ltd.",
     "Section 4. Total liability shall not exceed USD 48,000.",
     "Section 5. Delivery is due no later than 3 May 2026."],
    ["SYNTHETIC DOCUMENT - NOT A REAL CASE",
     "Delivery log: the shipment arrived on 19 May 2026.",
     "The receiving clerk noted two damaged crates."],
    [],  # no text layer: must be reported as not evaluated
]

def build(pages):
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    kids = []
    for lines in pages:
        stream = "".join(f"BT /F1 12 Tf 72 {720 - 20 * i} Td ({t}) Tj ET\n" for i, t in enumerate(lines))
        number = len(objects) + 1
        kids.append(f"{number} 0 R")
        objects.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                       f"/Resources << /Font << /F1 3 0 R >> >> /Contents {number + 1} 0 R >>")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}endstream")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = "%PDF-1.4\n", []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n{body}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    out += "".join(f"{o:010d} 00000 n \n" for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("ascii")

if __name__ == "__main__":
    target = Path(__file__).parent / "samples" / "case.pdf"
    target.write_bytes(build(PAGES))
    print(f"Wrote {target}")
