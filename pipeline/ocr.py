"""文字辨識只有這一個入口：圖 -> [{text 文字, score 信心, box 位置}]。需要 rapidocr。"""

from typing import Any


def reader(rotate=True):
    """rotate=False：版面一定是正的時候用；自動轉向反而會把 99.0 倒過來讀成 0.66。"""
    import numpy as np
    from rapidocr import RapidOCR

    engine = RapidOCR(params={"Global.log_level": "error", "Global.use_cls": rotate})

    def read(image) -> list[dict[str, Any]]:
        r: Any = engine(np.array(image)[:, :, ::-1])
        if r.txts is None:
            return []
        return [{"text": a, "score": round(float(b), 3), "box": np.asarray(c).round().astype(int).tolist()} for a, b, c in zip(r.txts, r.scores, r.boxes, strict=True)]

    return read
