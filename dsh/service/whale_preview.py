"""Bounded plain text preview of one already decrypted iLink attachment."""
from pathlib import Path
import resource
import subprocess
import sys
import zipfile
from xml.etree import ElementTree


def preview(path):
    ext = path.suffix.lower()
    if ext == ".pdf":
        return subprocess.check_output(
            ["/usr/bin/pdftotext", "-f", "1", "-l", "4", str(path), "-"],
            timeout=4, stderr=subprocess.DEVNULL).decode()
    if ext in (".docx", ".pptx", ".xlsx"):
        with zipfile.ZipFile(path) as z:
            parts = [i for i in z.infolist() if i.filename in ("word/document.xml", "xl/sharedStrings.xml")
                     or i.filename.startswith(("ppt/slides/slide", "xl/worksheets/sheet")) and i.filename.endswith(".xml")]
            if sum(i.file_size for i in parts) > 6 * 1024**2:
                return ""
            result = []
            for part in parts:
                data = z.read(part)
                if b"<!DOCTYPE" in data.upper():
                    return ""
                root = ElementTree.fromstring(data)
                result.extend(n.text for n in root.iter() if n.text and n.tag.split("}")[-1] in ("t", "v"))
            return "\n".join(result)
    if ext in (".md", ".txt", ".csv", ".json", ".log", ".srt", ".vtt", ".py", ".tsv"):
        with path.open("rb") as f:
            data = f.read(32000)
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                return data.decode(encoding)
            except UnicodeError:
                pass
    return ""


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_AS, (192 << 20, 192 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (4, 4))
    print(preview(Path(sys.argv[1]))[:6000].replace("\x00", ""))
