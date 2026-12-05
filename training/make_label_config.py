"""
Turn the sign list spreadsheet into labeling-tool config.

1. In the spreadsheet: File > Download > CSV  (columns: Keep, Code, Sign name, Category, Notes)
2. python make_label_config.py "City Sign Inventory - Draft Class List.csv"

Outputs:
  classes.txt           one class name per line (use exactly these in your labeling tool)
  label_studio.xml      paste into Label Studio > Settings > Labeling Interface > Code
"""
import csv, re, sys
from xml.sax.saxutils import quoteattr

def slug(code, name):
    s = f"{code}_{name}"
    s = re.sub(r"[^A-Za-z0-9]+", "_", s).strip("_")
    return s

src = sys.argv[1]
classes = []
with open(src, newline="", encoding="utf-8") as f:
    for row in csv.DictReader(f):
        if str(row.get("Keep", "")).strip().upper() not in ("TRUE", "1", "YES"):
            continue
        classes.append(slug(row["Code"], row["Sign name"]))

# keep order, drop duplicates
seen, out = set(), []
for c in classes:
    if c not in seen:
        seen.add(c); out.append(c)

open("classes.txt", "w").write("\n".join(out) + "\n")
with open("label_studio.xml", "w") as f:
    f.write('<View>\n  <Image name="image" value="$image"/>\n  <RectangleLabels name="label" toName="image">\n')
    for c in out:
        f.write(f"    <Label value={quoteattr(c)}/>\n")
    f.write("  </RectangleLabels>\n</View>\n")
print(f"{len(out)} classes written")
