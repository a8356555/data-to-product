"""照片 -> 文字，辨識結果原樣存進 data/raw/ocr.json，之後怎麼抽欄位都不用重新辨識。
.venv/bin/python pipeline/photos.py [張數=50]   需要 rapidocr（見 README）"""
import hashlib, io, json, random, sys, time, urllib.request
from pathlib import Path

from fast import save

ROOT = Path(__file__).resolve().parent.parent
RAW, OUT, SMALL = ROOT / "data/raw/latest.json", ROOT / "data/raw/ocr.json", ROOT / "data/raw/photos"
SEED = 20261225  # 固定抽樣，換張數時前面抽到的不變
ENGINE = "rapidocr 3.10.1 / PP-OCRv6 small"
PREFIX = "https://www.fda.gov.tw/"


def sample(rows, n):
    urls = sorted({r["附圖"].strip() for r in rows if r["附圖"].strip().startswith(PREFIX)})
    random.Random(SEED).shuffle(urls)
    return urls[:n]


def main():
    import numpy as np
    from PIL import Image, ImageOps
    from rapidocr import RapidOCR
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    done = json.loads(OUT.read_text()) if OUT.exists() else {}
    SMALL.mkdir(parents=True, exist_ok=True)
    engine = RapidOCR(params={"Global.log_level": "error"})
    for url in sample(json.loads(RAW.read_bytes().decode("utf-8-sig")), n):
        if url in done and "error" not in done[url]:
            continue
        try:
            body = urllib.request.urlopen(url, timeout=120).read(60_000_000)
            im = ImageOps.exif_transpose(Image.open(io.BytesIO(body))).convert("RGB")
            size = im.size
            im.thumbnail((2000, 2000))
            t = time.time()
            r = engine(np.array(im)[:, :, ::-1])
            name = hashlib.sha256(body).hexdigest()
            im.save(SMALL / f"{name[:16]}.jpg", quality=85)
            done[url] = {"sha256": name, "bytes": len(body), "size": size, "engine": ENGINE, "seconds": round(time.time() - t, 2),
                         "lines": [{"text": a, "score": round(float(b), 3), "box": np.asarray(c).round().astype(int).tolist()}
                                   for a, b, c in zip(r.txts or [], r.scores or [], r.boxes if r.boxes is not None else [])]}
        except Exception as e:  # 一張壞掉不影響其他張；記下原因，下次重試
            done[url] = {"error": f"{type(e).__name__}: {e}"[:200]}
        save(OUT, json.dumps(done, ensure_ascii=False))
        time.sleep(0.5)  # 對來源網站客氣一點
    print(json.dumps({"photos": len(done), "errors": sum("error" in v for v in done.values())}))


if __name__ == "__main__":
    main()
