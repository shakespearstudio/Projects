"""办公空间 AI 设计师服务。

流程：
1. 使用 `gemini-2.5-pro` 作为"世界顶尖办公空间设计师 + 需求分析师"，
   同时输入「原始平面图（含柱网/门洞/窗户）」+「客户 PDF 设计需求」，
   产出一段结构化、专业且尊重原始建筑限制的生成指令；
2. 使用 Nano Banana 2（`gemini-3-pro-image-preview`）作为图像生成模型，
   以原始平面图为参考图 + 上一步生成的指令文本，生成高清平面设计图。
"""

from __future__ import annotations

import base64
import logging
import mimetypes
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from google import genai
from google.genai import types as genai_types

from ..config import get_settings
from .pdf_utils import extract_pdf_text

logger = logging.getLogger(__name__)

DESIGNER_SYSTEM_PROMPT = """你是一位享誉全球的办公空间首席设计师，
同时精通《办公建筑设计标准》GB 50033、LEED / WELL 标准，
也深刻理解 Gensler、MVRDV、IDEO 等顶级事务所的空间叙事手法。

你擅长：
- 精确解读客户设计需求（工位数量、会议规模、动线、品牌气质、预算档次、特殊功能房间等）；
- 在**绝对尊重原始平面图**的结构限制（柱网、承重墙、门洞、窗户位置、楼梯/核心筒）
  的前提下，给出最合理的功能分区（前台/开放工位/会议室/电话亭/茶水间/休闲吧/经理室/
  服务器机房/储藏/卫生间）；
- 充分利用自然采光、风道与视线，兼顾美观与功能。

你永远遵守以下铁律：
1. 绝不移动、删除或新增柱子、承重墙、外墙、门洞、窗洞；
2. 所有家具尺寸符合人体工学与规范（主通道 ≥ 1.5m，次通道 ≥ 1.2m，工位 1.4m×0.7m 起）；
3. 输出时必须以"平面设计图"视角呈现（俯视正投影），不要透视/立面。
"""


@dataclass
class DesignResult:
    designer_prompt: str
    extracted_requirements: str
    image_bytes: bytes
    image_mime_type: str
    model_used: str


def _guess_mime(path: Path, fallback: str = "image/png") -> str:
    mime, _ = mimetypes.guess_type(str(path))
    return mime or fallback


class DesignerAI:
    def __init__(self) -> None:
        self.settings = get_settings()
        if not self.settings.gemini_api_key:
            raise RuntimeError(
                "未配置 GEMINI_API_KEY，请在 1Panel 环境变量或 .env 中填写您的 Google Gemini API Key。"
            )
        self.client = genai.Client(api_key=self.settings.gemini_api_key)

    # ---------- 第 1 步：解析需求 + 生成设计指令 ----------
    def build_designer_prompt(
        self,
        floorplan_path: Path,
        brief_pdf_path: Path,
        title: str,
        style_preference: str,
        extra_description: str,
    ) -> tuple[str, str]:
        """返回 (extracted_requirements, designer_prompt)。"""

        pdf_text = extract_pdf_text(brief_pdf_path)

        user_instruction = f"""请以世界顶尖办公空间设计师身份，完成以下两件事：

【项目名称】{title or "未命名办公空间"}
【客户风格倾向】{style_preference or "（未指定，请基于需求专业判断）"}
【客户补充说明】
{extra_description or "（无）"}

【客户提交的 PDF 设计需求（文本抽取）】
{pdf_text or "（PDF 未抽取到文本，请主要依据原始平面图与上方信息判断）"}

请输出两段内容，严格遵循下列格式：

===需求摘要===
用条目列出：功能房间清单及数量、工位数量、会议室数量与规模、风格气质、
特殊要求（如电话亭、母婴室、机房、储藏、前台气质）、预算档次（若可推断）。

===生成指令===
写一段 300~500 字的英文 image generation prompt，
用于驱动 Nano Banana 2 基于附带的原始平面图生成**高清俯视平面设计图**。
英文 prompt 必须：
- 明确声明 "Respect the existing floor plan exactly: do NOT move or remove any
  columns, load-bearing walls, exterior walls, door openings, or windows shown
  in the reference image";
- 详细描述功能分区布置、家具符号、材质色调、注释标签（中英双语房间名）；
- 指定输出为 top-down architectural floor plan, flat 2D orthographic,
  crisp lines, labeled zones, 4k high resolution, light neutral palette,
  subtle furniture shadows, professional architectural rendering style。
"""

        parts: list[genai_types.Part] = [genai_types.Part.from_text(text=user_instruction)]
        parts.append(
            genai_types.Part.from_bytes(
                data=floorplan_path.read_bytes(),
                mime_type=_guess_mime(floorplan_path),
            )
        )
        # PDF 也一并给文本模型作为补充（若模型支持）
        try:
            parts.append(
                genai_types.Part.from_bytes(
                    data=brief_pdf_path.read_bytes(),
                    mime_type="application/pdf",
                )
            )
        except Exception:
            pass

        response = self.client.models.generate_content(
            model=self.settings.gemini_text_model,
            contents=[genai_types.Content(role="user", parts=parts)],
            config=genai_types.GenerateContentConfig(
                system_instruction=DESIGNER_SYSTEM_PROMPT,
                temperature=0.6,
            ),
        )

        text = (response.text or "").strip()
        if not text:
            raise RuntimeError("Gemini 文本模型未返回任何内容")

        extracted, designer_prompt = _split_sections(text)
        return extracted, designer_prompt

    # ---------- 第 2 步：生成高清平面设计图 ----------
    def generate_floorplan_image(
        self,
        floorplan_path: Path,
        designer_prompt: str,
    ) -> tuple[bytes, str]:
        """调用 Nano Banana 2 生成平面设计图，返回 (image_bytes, mime_type)。"""

        guard = (
            "You MUST produce a top-down 2D architectural floor plan that strictly "
            "preserves the original column grid, load-bearing walls, exterior walls, "
            "door openings and window positions from the provided reference plan. "
            "Do not invent new structural elements.\n\n"
        )
        final_prompt = guard + designer_prompt

        parts = [
            genai_types.Part.from_text(text=final_prompt),
            genai_types.Part.from_bytes(
                data=floorplan_path.read_bytes(),
                mime_type=_guess_mime(floorplan_path),
            ),
        ]

        response = self.client.models.generate_content(
            model=self.settings.gemini_image_model,
            contents=[genai_types.Content(role="user", parts=parts)],
            config=genai_types.GenerateContentConfig(
                response_modalities=["IMAGE", "TEXT"],
                temperature=0.8,
            ),
        )

        image_bytes, mime = _extract_first_image(response)
        if not image_bytes:
            raise RuntimeError("Nano Banana 2 未返回图像数据，请检查 API Key 配额或重试。")
        return image_bytes, mime

    # ---------- 一站式 ----------
    def run(
        self,
        floorplan_path: Path,
        brief_pdf_path: Path,
        title: str,
        style_preference: str,
        extra_description: str,
    ) -> DesignResult:
        extracted, designer_prompt = self.build_designer_prompt(
            floorplan_path=floorplan_path,
            brief_pdf_path=brief_pdf_path,
            title=title,
            style_preference=style_preference,
            extra_description=extra_description,
        )
        image_bytes, mime = self.generate_floorplan_image(floorplan_path, designer_prompt)
        return DesignResult(
            designer_prompt=designer_prompt,
            extracted_requirements=extracted,
            image_bytes=image_bytes,
            image_mime_type=mime,
            model_used=self.settings.gemini_image_model,
        )


# ----------------- helpers -----------------

def _split_sections(text: str) -> tuple[str, str]:
    """把模型返回文本切分成 需求摘要 / 生成指令 两段。容错处理。"""
    extracted = ""
    prompt = ""
    if "===需求摘要===" in text and "===生成指令===" in text:
        _, rest = text.split("===需求摘要===", 1)
        extracted_part, prompt_part = rest.split("===生成指令===", 1)
        extracted = extracted_part.strip()
        prompt = prompt_part.strip()
    else:
        # 模型没按格式，退化处理：全文当 prompt，摘要为空
        prompt = text
    if not prompt:
        prompt = text
    return extracted, prompt


def _extract_first_image(response) -> tuple[Optional[bytes], str]:
    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        content = getattr(cand, "content", None)
        if not content:
            continue
        for part in getattr(content, "parts", []) or []:
            inline = getattr(part, "inline_data", None)
            if inline and getattr(inline, "data", None):
                data = inline.data
                if isinstance(data, str):
                    try:
                        data = base64.b64decode(data)
                    except Exception:
                        continue
                mime = getattr(inline, "mime_type", None) or "image/png"
                return data, mime
    return None, "image/png"
