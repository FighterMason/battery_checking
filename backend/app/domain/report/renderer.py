"""PDF 模板渲染器（需求 §9.2 报告结构；架构 §4.5）。

固定模板 INBOUND_REPORT / TPL-1.1：五个部分 + 国标编码解析段。
照片经压缩排版（原图归档不受影响）。
weasyprint 延迟导入：无 pango 环境（如 Windows 开发机）仅在实际渲染时报
REPORT_GENERATION_FAILED，不影响其他链路。
"""
import base64
from datetime import datetime

from app.core import errors
from app.domain.ocr.packcode import parse_pack_code
from app.infra import image_ops

SHOT_LABELS = {"TOP": "上面", "BOTTOM": "下面", "FRONT": "前面",
               "REAR": "后面", "LEFT": "左面", "RIGHT": "右面",
               "NAMEPLATE": "铭牌"}

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<style>
  @page {{
    size: A4; margin: 16mm 16mm 20mm;
    @bottom-center {{
      content: "第 " counter(page) " / " counter(pages) " 页 · {report_no}";
      font-size: 8.5px; color: #94a3b8;
    }}
  }}
  body {{ font-family: "Noto Sans CJK SC", sans-serif; font-size: 10.5px;
         color: #1e293b; line-height: 1.55; }}

  /* 页眉横幅 */
  .band {{ background: linear-gradient(120deg, #0f2b5b, #1d4ed8 60%, #0ea5e9);
          color: #fff; border-radius: 10px; padding: 16px 20px;
          display: flex; justify-content: space-between; align-items: center; }}
  .band .sys {{ font-size: 10px; letter-spacing: 2px; opacity: .8; }}
  .band h1 {{ font-size: 19px; margin: 2px 0 0; letter-spacing: 1px; }}
  .band .meta {{ text-align: right; font-size: 9.5px; opacity: .92; line-height: 1.7; }}
  .chip {{ display: inline-block; padding: 1px 10px; border-radius: 999px;
          font-size: 10px; background: rgba(255,255,255,.18);
          border: 1px solid rgba(255,255,255,.45); }}

  h2 {{ font-size: 12.5px; color: #0f2b5b; margin: 16px 0 7px;
       padding-left: 9px; border-left: 4px solid #2563eb; }}

  table {{ width: 100%; border-collapse: collapse; }}
  td, th {{ border: 1px solid #dbe2ec; padding: 5px 9px; text-align: left;
           vertical-align: middle; }}
  th {{ background: #f1f5fb; color: #475569; font-weight: 600; width: 15%; }}
  td {{ width: 35%; }}
  .fields td {{ width: auto; }}
  .fields tr:nth-child(even) td {{ background: #f8fafc; }}
  .fields th {{ width: 22%; }}

  /* 国标编码解析条 */
  .code-anatomy {{ margin-top: 8px; border: 1px solid #dbe2ec; border-radius: 8px;
                  overflow: hidden; }}
  .code-anatomy .raw {{ font-family: "Noto Sans Mono", monospace; font-size: 13px;
                       letter-spacing: 1.5px; padding: 7px 12px;
                       background: #0f2b5b; color: #7dd3fc; }}
  .seg {{ display: flex; }}
  .seg div {{ flex: 1; text-align: center; padding: 6px 2px;
             border-left: 1px solid #e2e8f0; }}
  .seg div:first-child {{ border-left: none; }}
  .seg .v {{ font-family: "Noto Sans Mono", monospace; font-size: 11px;
            font-weight: 700; color: #0f2b5b; }}
  .seg .k {{ font-size: 8.5px; color: #94a3b8; margin-top: 1px; }}

  .photos {{ display: flex; flex-wrap: wrap; gap: 8px; }}
  .photo {{ width: 32%; }}
  .photo.wide {{ width: 60%; margin: 0 auto; }}
  .photo img {{ width: 100%; border: 1px solid #dbe2ec; border-radius: 6px; }}
  .photo .cap {{ font-size: 9px; color: #64748b; margin-top: 3px; text-align: center; }}

  .sign {{ display: flex; gap: 12px; margin-top: 8px; }}
  .sign .box {{ flex: 1; border: 1px solid #dbe2ec; border-radius: 8px;
               padding: 10px 14px; min-height: 64px; }}
  .sign .role {{ font-size: 9.5px; color: #94a3b8; letter-spacing: 1px; }}
  .sign .val {{ margin-top: 8px; font-size: 12px; color: #0f172a; }}

  .footer {{ margin-top: 18px; font-size: 9px; color: #94a3b8;
            border-top: 1px solid #e2e8f0; padding-top: 7px; }}
  .na {{ color: #94a3b8; }}
  .corrected {{ color: #d97706; font-size: 9px; }}
</style></head><body>

<div class="band">
  <div>
    <div class="sys">电池包智能识别与入库报告系统</div>
    <h1>电池包入库识别报告</h1>
  </div>
  <div class="meta">
    报告编号 {report_no}<br>
    版本 v{version} · 模板 {template_version}<br>
    <span class="chip">{status}</span>
  </div>
</div>

<h2>一、报告基本信息</h2>
<table>
  <tr><th>系统任务号</th><td>{task_id}</td><th>机器人任务号</th><td>{robot_task_no}</td></tr>
  <tr><th>机器人</th><td>{robot}</td><th>工位</th><td>{station}</td></tr>
  <tr><th>采集时间</th><td>{created_at}</td><th>复核时间</th><td>{reviewed_at}</td></tr>
</table>

<h2>二、电池包身份信息（人工复核确认值）</h2>
<table class="fields">
{field_rows}
</table>
{code_anatomy}

<h2>三、铭牌图像与复核信息</h2>
<div class="photos">{nameplate_photo}</div>
<table style="margin-top:8px">
  <tr><th>外观图像备注</th><td colspan="3">{appearance_note}</td></tr>
  <tr><th>复核意见</th><td colspan="3">{review_comment}</td></tr>
  <tr><th>是否人工校正</th><td colspan="3">{corrected}</td></tr>
</table>

<h2>四、六面照片</h2>
<div class="photos">{face_photos}</div>

<h2>五、签署</h2>
<div class="sign">
  <div class="box"><div class="role">复核</div><div class="val">{reviewer}</div></div>
  <div class="box"><div class="role">签发</div><div class="val">{issuer}</div></div>
  <div class="box"><div class="role">文件查验</div>
    <div class="val">{file_check}</div></div>
</div>
<div class="footer">本报告为电池包身份及外观图像入库记录，不作为质量检验合格证明。
未采集字段以"未采集"标示。报告生成时间 {generated_at}。</div>
</body></html>"""


def _img_tag(b64: str | None, label: str, captured_at: str | None,
             wide: bool = False) -> str:
    cls = "photo wide" if wide else "photo"
    if not b64:
        return f'<div class="{cls}"><span class="na">{label}：未采集</span></div>'
    cap = f"{label}" + (f" · {captured_at}" if captured_at else "")
    return (f'<div class="{cls}"><img src="data:image/jpeg;base64,{b64}"/>'
            f'<div class="cap">{cap}</div></div>')


def _code_anatomy(pack_code: str | None) -> str:
    """GB/T 34014 编码解析条；编码不可解析时返回空串。"""
    parsed = parse_pack_code(pack_code)
    if not parsed:
        return ""
    c = (pack_code or "").strip().upper()
    segs = [
        (c[0:3], "厂商代码"),
        (c[3], parsed["productTypeName"]),
        (c[4], parsed["batteryTypeName"]),
        (c[5:7], "规格代码"),
        (c[7:14], "追溯信息"),
        (parsed["productionDate"] or "无法解析", "生产日期"),
        (parsed["serialNo"], "序列号"),
    ]
    cells = "".join(f'<div><div class="v">{v}</div><div class="k">{k}</div></div>'
                    for v, k in segs)
    return (f'<div class="code-anatomy"><div class="raw">{c}</div>'
            f'<div class="seg">{cells}</div></div>')


def render_pdf(snapshot: dict, *, report_no: str, version: int, status: str,
               load_image, generated_at: datetime, issued_by: str | None = None) -> bytes:
    """渲染报告 PDF。load_image(storage_key) -> bytes 由调用方提供（经存储抽象）。"""
    def photo_b64(image_item) -> str | None:
        if image_item is None:
            return None
        try:
            data = load_image(image_item["storageKey"])
            return base64.b64encode(image_ops.downscale_for_pdf(data)).decode("ascii")
        except Exception:
            return None

    images = {i["shotCode"]: i for i in snapshot["images"]}

    field_rows = []
    pack_code = None
    for f in snapshot["fields"]:
        value = f["confirmedValue"] or '<span class="na">未采集</span>'
        corrected = (' <span class="corrected">(人工校正)</span>'
                     if f["corrected"] else "")
        field_rows.append(
            f'<tr><th>{f["fieldName"]}</th><td>{value}{corrected}</td></tr>')
        if f["fieldCode"] == "packCode":
            pack_code = f["confirmedValue"]

    face_photos = "".join(
        _img_tag(photo_b64(images.get(code)), SHOT_LABELS[code],
                 (images.get(code) or {}).get("capturedAt"))
        for code in ("TOP", "BOTTOM", "FRONT", "REAR", "LEFT", "RIGHT"))
    nameplate = images.get("NAMEPLATE")

    task = snapshot["task"]
    review = snapshot["review"]
    html = _HTML_TEMPLATE.format(
        report_no=report_no, version=version, status=status,
        task_id=task["taskId"], robot_task_no=task["robotTaskNo"] or "—",
        robot=f'{task["robotCode"] or "—"}', station=task["stationCode"],
        template_version=snapshot["templateVersion"],
        created_at=task["createdAt"] or "—", reviewed_at=task["reviewedAt"] or "—",
        field_rows="\n".join(field_rows),
        code_anatomy=_code_anatomy(pack_code),
        nameplate_photo=_img_tag(photo_b64(nameplate), "铭牌",
                                 (nameplate or {}).get("capturedAt"), wide=True),
        appearance_note=review["appearanceNote"] or "—",
        review_comment=review["reviewComment"] or "—",
        corrected="是" if any(f["corrected"] for f in snapshot["fields"]) else "否",
        face_photos=face_photos,
        reviewer=(f'已复核 · {task["reviewedAt"]}' if task["reviewedAt"] else "—"),
        issuer=issued_by or "待签发",
        generated_at=generated_at.isoformat(timespec="seconds"),
        file_check="登录系统按报告编号查验",
    )

    try:
        from weasyprint import HTML
    except Exception as exc:
        raise errors.report_generation_failed(f"PDF 引擎不可用: {exc}")
    try:
        return HTML(string=html).write_pdf()
    except Exception as exc:
        raise errors.report_generation_failed(f"PDF 渲染失败: {exc}")
