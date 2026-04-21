from pathlib import Path

from pypdf import PdfReader


def extract_pdf_text(pdf_path: Path, max_chars: int = 20000) -> str:
    """从 PDF 中提取纯文本。如果 PDF 是扫描件无文本内容，会返回空串，
    调用方应在提示词中明确告知模型"设计需求以附件 PDF 为准，请结合原平面图进行解读"。"""
    try:
        reader = PdfReader(str(pdf_path))
    except Exception as exc:  # pragma: no cover
        return f"[PDF 解析失败: {exc}]"

    pieces: list[str] = []
    for page in reader.pages:
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        if text.strip():
            pieces.append(text.strip())
        if sum(len(p) for p in pieces) >= max_chars:
            break

    merged = "\n\n".join(pieces).strip()
    if len(merged) > max_chars:
        merged = merged[:max_chars] + "\n...[已截断]"
    return merged
