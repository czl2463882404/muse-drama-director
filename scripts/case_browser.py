"""将本地案例索引导出为可移动、无外部脚本的 HTML。"""
import json
from pathlib import Path
from casebook import SIGNALS


def export(out, index, methods, labels):
    template=Path(__file__).resolve().parents[1]/"assets"/"casebook"/"browse.html"
    payload=dict(date=index["updated"],rows=index["records"],cards=methods,labels=labels,
                 patterns={key:list(pair) for key,pair in SIGNALS.items()})
    data=json.dumps(payload,ensure_ascii=False,separators=(",",":")).replace("<",r"\u003c").replace(">",r"\u003e").replace("&",r"\u0026")
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open("x",encoding="utf-8") as target:
        target.write(template.read_text(encoding="utf8").replace("%%DATA%%",data))
    return dict(out=str(out),records=len(index["records"]),methods=len(methods))

