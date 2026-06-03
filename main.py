import base64
import io
import os
import uuid



import requests
import mimetypes
import qrcode  # 🚀 新增：用于生成二维码
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from PIL import Image, ImageDraw
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
import dashscope
from dashscope import MultiModalConversation

# ==========================================
# 1. 基础配置
# ==========================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_DIR = os.path.join(BASE_DIR, "outputs")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# 填入你的阿里云 API Key
dashscope.api_key = "sk-fa74268889ba4015b9b64eac21f106b8"
# 确保使用国内域名的多模态 API
dashscope.base_http_api_url = 'https://dashscope.aliyuncs.com/api/v1'

# ==========================================
# 2. 服务初始化
# ==========================================
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")


class PuppetData(BaseModel):
    head_b64: str
    body_b64: str


# ==========================================
# 3. 辅助函数
# ==========================================
def decode_image(b64_string: str) -> Image.Image:
    header, encoded = b64_string.split(",", 1) if "," in b64_string else ("", b64_string)
    return Image.open(io.BytesIO(base64.b64decode(encoded))).convert("RGBA")


def draw_wood_limb(canvas, x, y, radius):
    """绘制带斜线木纹质感的圆形关节（精准匹配前端样式）"""
    draw = ImageDraw.Draw(canvas)
    fill_color = "#e3c598"
    outline_color = "#b89768"
    draw.ellipse([x - radius, y - radius, x + radius, y + radius], fill=fill_color, outline=outline_color, width=2)
    lines = [(-0.5, -0.5, -0.1, 0.7), (-0.1, -0.7, 0.3, 0.7), (0.3, -0.7, 0.7, 0.1)]
    for x1_f, y1_f, x2_f, y2_f in lines:
        pt1 = (x + radius * x1_f, y + radius * y1_f)
        pt2 = (x + radius * x2_f, y + radius * y2_f)
        draw.line([pt1, pt2], fill="#b89768", width=2)


def encode_file(file_path):
    """将本地图片转为模型支持的 Base64 字符串格式"""
    mime_type, _ = mimetypes.guess_type(file_path)
    if not mime_type or not mime_type.startswith("image/"):
        mime_type = "image/jpeg"
    try:
        with open(file_path, "rb") as image_file:
            encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
        return f"data:{mime_type};base64,{encoded_string}"
    except IOError as e:
        raise IOError(f"读取文件时出错: {file_path}, 错误: {str(e)}")


# ==========================================
# 4. API 核心逻辑 (木偶合成 + AI 图生图)
# ==========================================
@app.get("/ar")
async def ar_experience():
    return FileResponse(os.path.join(BASE_DIR, "ar.html"))


@app.post("/api/forge_puppet")
async def forge_puppet(data: PuppetData):
    try:
        head_img = decode_image(data.head_b64)
        body_img = decode_image(data.body_b64)
        short_id = str(uuid.uuid4())[:8]

        # 保存头部和身体切片
        head_cropped = head_img.crop(head_img.getbbox() or (0, 0, head_img.width, head_img.height))
        head_cropped.save(os.path.join(OUTPUT_DIR, f"puppet_head_{short_id}.png"))

        body_cropped = body_img.crop(body_img.getbbox() or (0, 0, body_img.width, body_img.height))
        body_cropped.save(os.path.join(OUTPUT_DIR, f"puppet_body_{short_id}.png"))

        # ---------------------------------------------------------
        # 第一步：合成用户的完整原木偶图
        # ---------------------------------------------------------
        full_puppet = Image.new("RGBA", (800, 1000), (0, 0, 0, 0))
        cx = 400

        head_w = 340
        head_h = max(1, int(head_cropped.height * (head_w / max(1, head_cropped.width))))
        head_resized = head_cropped.resize((head_w, head_h), Image.Resampling.LANCZOS)

        body_w = 150
        body_h = max(1, int(body_cropped.height * (body_w / max(1, body_cropped.width))))
        body_resized = body_cropped.resize((body_w, body_h), Image.Resampling.LANCZOS)

        head_y = 100
        body_y = head_y + head_h - 25

        draw = ImageDraw.Draw(full_puppet)
        draw.line([(cx, head_y + head_h - 40), (cx, body_y + 30)], fill="#2a1e16", width=10)

        arm_joint_l = (cx - body_w // 2 + 10, body_y + 35)
        arm_joint_r = (cx + body_w // 2 - 10, body_y + 35)
        leg_joint_l = (cx - body_w // 4 - 5, body_y + body_h - 15)
        leg_joint_r = (cx + body_w // 4 + 5, body_y + body_h - 15)

        arm_len = 120
        leg_len = 130
        draw.line([arm_joint_l, (arm_joint_l[0], arm_joint_l[1] + arm_len)], fill="#888888", width=5)
        draw.line([arm_joint_r, (arm_joint_r[0], arm_joint_r[1] + arm_len)], fill="#888888", width=5)
        draw.line([leg_joint_l, (leg_joint_l[0], leg_joint_l[1] + leg_len)], fill="#888888", width=5)
        draw.line([leg_joint_r, (leg_joint_r[0], leg_joint_r[1] + leg_len)], fill="#888888", width=5)

        draw_wood_limb(full_puppet, arm_joint_l[0], arm_joint_l[1] + arm_len, 32)
        draw_wood_limb(full_puppet, arm_joint_r[0], arm_joint_r[1] + arm_len, 32)
        draw_wood_limb(full_puppet, leg_joint_l[0], leg_joint_l[1] + leg_len, 38)
        draw_wood_limb(full_puppet, leg_joint_r[0], leg_joint_r[1] + leg_len, 38)

        full_puppet.paste(body_resized, (cx - body_w // 2, body_y), body_resized)
        full_puppet.paste(head_resized, (cx - head_w // 2, head_y), head_resized)

        # 保存带透明底的原图备份
        full_path = os.path.join(OUTPUT_DIR, f"full_puppet_{short_id}.png")
        full_puppet.save(full_path)

        # ---------------------------------------------------------
        # 第二步：调用阿里云 qwen-image-2.0-pro 风格化生图
        # ---------------------------------------------------------
        output_filename = f"puppet_card_{short_id}.png"
        card_path = os.path.join(OUTPUT_DIR, output_filename)

        try:
            # 1. 安全降维与白底预处理 (防止因为RGBA通道被API拦截)
            ref_image_path = os.path.join(OUTPUT_DIR, f"puppet_ref_{short_id}.jpg")
            safe_puppet = full_puppet.copy()
            safe_puppet.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            ref_img_rgb = Image.new("RGB", safe_puppet.size, (255, 255, 255))
            ref_img_rgb.paste(safe_puppet, (0, 0), mask=safe_puppet)
            ref_img_rgb.save(ref_image_path, format="JPEG", quality=95)

            # 2. Base64 编码
            base64_image = encode_file(ref_image_path)

            ai_prompt = "图片风格为 「水墨画」，帮我生成图片：将这个用户随手涂鸦创造出的小木偶重新设计成一个插画（请只提取木偶*头部*和*身体*的色彩与设计，忽略木偶手部与提线（不要在生成的图片里出现木球和提线！），无需严格遵守原图的头部和身体形状，不要把头画成一个几何体，也不要把身体画成一个大长方形！不要让头部和身子完全不搭显得非常怪异）。我不知道他应该是什么，可能是一个人，也可能是一个小动物。请轻度参考原画中的颜色和五官及身体设计，重新设计将其转化为水墨画中的一个人物角色或动物，将简单的几何形状重新诠释为传统服饰。结果只要与原本的图有略微相似即可，千万不要直接照抄。为其增添一些动作，并加入中国风水墨画元素的背景，不要太复杂，有一点点水墨画常有的元素（比如祥云，水流，松柏）即可。让它看起来是一张精心设计过的插图。"

            messages = [
                {
                    "role": "user",
                    "content": [
                        {"image": base64_image},
                        {"text": ai_prompt}
                    ]
                }
            ]

            print(f"🚀 正在为木偶 {short_id} 请求 AI 插画重绘...")

            # 使用官方最新的多模态生图接口，不需要手动写死循环 wait
            response = MultiModalConversation.call(
                model="qwen-image-2.0-pro",
                messages=messages,
                stream=False,
                n=1,
                watermark=False,
                negative_prompt="提线, 木球, 木偶线, 几何体, 长方形",  # 官方外挂，强化你的要求
                prompt_extend=True,
                size="768*1024",
            )

            if response.status_code == 200:
                # 提取云端下发的图片 URL
                ai_image_url = None
                for content in response.output.choices[0].message.content:
                    if 'image' in content:
                        ai_image_url = content['image']
                        break

                if ai_image_url:
                    print("✅ AI 绘画完成！正在下载纪念卡...")
                    img_data = requests.get(ai_image_url).content
                    with open(card_path, 'wb') as handler:
                        handler.write(img_data)
                    ai_status = "success"
                else:
                    raise Exception("任务显示成功，但返回的数据中找不到 image 字段。")
            else:
                err_msg = response.message if hasattr(response, 'message') else str(response)
                raise Exception(f"AI API 返回失败: {response.status_code} - {err_msg}")

        except Exception as ai_e:
            print(f"⚠️ AI 生图出错，自动回退到原生木偶图: {str(ai_e)}")
            # Fallback：如果大模型出错或者因敏感词被拦截，用原木偶兜底，保证流程不中断
            fallback_card = Image.new("RGBA", (800, 1000), (232, 227, 217, 255))
            fallback_card.paste(full_puppet, (0, 0), full_puppet)
            fallback_card.save(card_path)
            ai_status = "failed_fallback"

        print(f"🎉 木偶流程结束！成品路径: {output_filename}")

        import base64

        # 读取刚刚生成的图片，转化为 Base64
        with open(card_path, "rb") as image_file:
            encoded_string = base64.b64encode(image_file.read()).decode('utf-8')
            base64_image_data = f"data:image/png;base64,{encoded_string}"

        # 完美返回给前端，直接包含图片数据本身
        return {
            "status": "success",
            "puppet_id": short_id,
            "image_url": base64_image_data,  # 直接返回数据，前端无需发起二次请求！
            "ai_status": ai_status
        }

    except Exception as e:
        print(f"🔥 后端崩溃: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    import os
    # 获取云平台分配的端口，如果本地运行则默认 8000
    port = int(os.environ.get("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=port)