from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from PIL import Image, ImageOps, ImageDraw, ImageFont
import io
import requests
import os
import zipfile
from io import BytesIO
import cv2
import numpy as np
import math
import random

@login_required
def camera_home(request):
    return render(request,'camera_app/home.html')

from rembg import remove

@login_required
def id_photo(request):
    if request.method == 'POST':
        photo_file = request.FILES.get('photo')
        bg_color = request.POST.get('bg_color', 'white')
        size_type = request.POST.get('size_type', '1inch')
        output_type = request.POST.get('output_type', 'pdf')
        
        if not photo_file:
            return render(request, 'camera_app/id_photo.html', {'error': '请上传照片'})
            
        try:
            # 默认标记：是否成功使用了 AI 抠图
            use_ai = True
            ai_error_msg = ""
            
            # --- 尝试请求云端 AI ---
            API_KEY = os.getenv("REMOVE_AC_API_KEY")
            print("====== 读到的Key是：", repr(API_KEY))
            
            # 如果没配 Key，直接跳过 AI
            if not API_KEY:
                use_ai = False
                ai_error_msg = "未配置 API Key，已切换为普通裁剪。"
            else:
                try:
                    response = requests.post(
                        'https://remove.ac/v1.0/removebg',
                        files={'image_file': photo_file},
                        data={'size': 'auto'},
                        headers={'X-Api-Key': API_KEY},
                        timeout=10 # 加个超时，超过10秒连不上就算了，别死等
                    )
                    
                    if response.status_code == 200:
                        # 接收云端抠好的透明背景图
                        output_img = Image.open(io.BytesIO(response.content))
                    else:
                        # AI 接口报错（502、额度用完等）
                        use_ai = False
                        ai_error_msg = f"AI 接口繁忙(错误码:{response.status_code})，已自动切换为普通裁剪。"
                        # 如果 AI 失败，重新读取原图作为底图
                        photo_file.seek(0)
                        output_img = Image.open(photo_file)
                        if output_img.mode in ("RGBA", "P"):
                            output_img = output_img.convert("RGB")
                            
                except Exception as e:
                    # 网络断掉、超时等严重错误
                    use_ai = False
                    ai_error_msg = "网络连接失败，已自动切换为普通裁剪。"
                    photo_file.seek(0)
                    output_img = Image.open(photo_file)
                    if output_img.mode in ("RGBA", "P"):
                        output_img = output_img.convert("RGB")

            # --- 下面是通用的：换底色、裁剪、缩放、输出 ---
            bg_colors = {
                'white': (255, 255, 255),
                'blue': (67, 142, 219),
                'red': (255, 0, 0),
            }
            bg_rgb = bg_colors.get(bg_color, (255, 255, 255))
            
            # 如果用了 AI，底层是透明的，需要垫背景板
            if use_ai:
                background = Image.new("RGB", output_img.size, bg_rgb)
                background.paste(output_img, (0, 0), output_img)
            else:
                # 如果没用 AI（降级模式），就是原图硬裁，没法完美换背景
                background = output_img.copy()

            # 动态设置尺寸 (按 300 DPI 计算)
            sizes = {
                '1inch': (295, 413),
                '2inch': (413, 579),
                'small_2inch': (390, 567)
            }
            target_w, target_h = sizes.get(size_type, (295, 413))
            target_ratio = target_w / target_h
            
            # 居中裁剪
            img_w, img_h = background.size
            current_ratio = img_w / img_h
            
            if current_ratio > target_ratio:
                new_w = int(img_h * target_ratio)
                left = (img_w - new_w) // 2
                background = background.crop((left, 0, left + new_w, img_h))
            else:
                new_h = int(img_w / target_ratio)
                top = (img_h - new_h) // 2
                background = background.crop((0, top, img_w, top + new_h))
                
            # 缩放到目标尺寸
            final_img = background.resize((target_w, target_h), Image.Resampling.LANCZOS)
            
            # 判断输出格式
            if output_type == 'single_jpg':
                img_buffer = io.BytesIO()
                final_img.save(img_buffer, format="JPEG", quality=95)
                img_buffer.seek(0)
                response_file = HttpResponse(img_buffer.getvalue(), content_type='image/jpeg')
                response_file['Content-Disposition'] = 'attachment; filename="电子版证件照.jpg"'
                return response_file
            else:
                # 6寸相纸排版 (1200x1800)
                paper = Image.new("RGB", (1200, 1800), (255, 255, 255))
                gap = 40
                cols = 1200 // (target_w + gap)
                rows = 1800 // (target_h + gap)
                start_x = (1200 - (target_w * cols + gap * (cols - 1))) // 2
                start_y = (1800 - (target_h * rows + gap * (rows - 1))) // 2
                
                for r in range(rows):
                    for c in range(cols):
                        x = start_x + c * (target_w + gap)
                        y = start_y + r * (target_h + gap)
                        paper.paste(final_img, (x, y))
                        
                pdf_buffer = io.BytesIO()
                paper.save(pdf_buffer, format="PDF", resolution=300)
                pdf_buffer.seek(0)
                response_file = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
                response_file['Content-Disposition'] = 'attachment; filename="打印版证件照.pdf"'
                return response_file

        except Exception as e:
            print(f"====== 处理失败：{e} ======")
            return render(request, 'camera_app/id_photo.html', {'error': f'处理失败：{str(e)}'})

    return render(request, 'camera_app/id_photo.html')

@login_required
def polaroid(request):
    if request.method == 'POST':
        photo_file = request.FILES.get('photo')
        caption = request.POST.get('caption', '')
        
        if not photo_file:
            return render(request, 'camera_app/polaroid.html', {'error': '请上传照片'})
            
        try:
            # 1. 打开图片并转换为 RGB
            img = Image.open(photo_file)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
                
            # 2. 居中裁剪成正方形 (800x800)
            size = min(img.size)
            img = ImageOps.fit(img, (size, size), Image.Resampling.LANCZOS)
            img = img.resize((800, 800), Image.Resampling.LANCZOS)
            
            # 👇👇👇 新增：纯代码模拟复古胶片滤镜 👇👇👇
            # 提取 RGB 通道
            r, g, b = img.split()
            # 红色通道调亮，蓝色通道调暗，模拟胶片泛黄感
            r = r.point(lambda i: i * 1.1)
            b = b.point(lambda i: i * 0.9)
            img = Image.merge('RGB', (r, g, b))
            
            # 3. 画拍立得相框 (总宽 900，总高 1050)
            paper_w = 900
            paper_h = 1050
            paper = Image.new("RGB", (paper_w, paper_h), (250, 250, 250)) # 稍微带点米色，更像相纸
            
            # 贴图
            x_offset = (paper_w - 800) // 2
            y_offset = 50
            paper.paste(img, (x_offset, y_offset))
            
            # 4. 处理文字
            draw = ImageDraw.Draw(paper)
            
            # 加载字体 (如果找不到黑体，就降级)
            try:
                font_main = ImageFont.truetype("C:/Windows/Fonts/simhei.ttf", 50)
                font_sub = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 35) # 英文日期用 Arial
            except:
                font_main = ImageFont.load_default()
                font_sub = ImageFont.load_default()
            
            # 画主标题（用户输入的）
            if caption:
                text_bbox = draw.textbbox((0, 0), caption, font=font_main)
                text_w = text_bbox[2] - text_bbox[0]
                # 文字居中，往稍微靠上的位置画
                draw.text(((paper_w - text_w) // 2, 870), caption, font=font_main, fill=(40, 40, 40))
            
            # 画英文小字和日期（给空白处加点逼格）
            import datetime
            today = datetime.datetime.now().strftime("%b. %d, %Y") # 比如 Dec. 05, 2026
            date_text = f"MEMORIES - {today}"
            
            date_bbox = draw.textbbox((0, 0), date_text, font=font_sub)
            date_w = date_bbox[2] - date_bbox[0]
            draw.text(((paper_w - date_w) // 2, 960), date_text, font=font_sub, fill=(150, 150, 150))
                
            # 5. 返回生成的图片
            img_buffer = io.BytesIO()
            paper.save(img_buffer, format="JPEG", quality=95)
            img_buffer.seek(0)
            
            response = HttpResponse(img_buffer.getvalue(), content_type='image/jpeg')
            response['Content-Disposition'] = 'attachment; filename="复古拍立得.jpg"'
            return response

        except Exception as e:
            print(f"====== 拍立得处理失败：{e} ======")
            return render(request, 'camera_app/polaroid.html', {'error': f'处理失败：{str(e)}'})

    return render(request, 'camera_app/polaroid.html')
@login_required
def grid9(request):
    if request.method == 'POST':
        photo_file = request.FILES.get('photo')
        if not photo_file:
            return render(request, 'camera_app/grid9.html', {'error': '请上传照片'})
            
        try:
            # 1. 打开图片并裁剪成正方形
            img = Image.open(photo_file)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
                
            size = min(img.size)
            img = ImageOps.fit(img, (size, size), Image.Resampling.LANCZOS)
            
            # 2. 缩小一下图片（防止切出来 9 张图太大，1500 像素足够发朋友圈了）
            img = img.resize((1500, 1500), Image.Resampling.LANCZOS)
            
            # 3. 准备打包成 ZIP
            zip_buffer = BytesIO()
            
            with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zip_file:
                # 4. 循环切割 9 次
                for row in range(3):
                    for col in range(3):
                        # 计算每一块的坐标
                        left = col * 500
                        top = row * 500
                        right = left + 500
                        bottom = top + 500
                        
                        # 剪裁
                        slice_img = img.crop((left, top, right, bottom))
                        
                        # 保存这一块到内存
                        img_buffer = io.BytesIO()
                        slice_img.save(img_buffer, format="JPEG", quality=95)
                        img_buffer.seek(0)
                        
                        # 给它编个号（比如 1.jpg, 2.jpg ... 9.jpg）
                        img_name = f"{row * 3 + col + 1}.jpg"
                        zip_file.writestr(img_name, img_buffer.getvalue())
                        
            zip_buffer.seek(0)
            
            # 5. 返回 ZIP 文件
            response = HttpResponse(zip_buffer.getvalue(), content_type='application/zip')
            response['Content-Disposition'] = 'attachment; filename="九宫格.zip"'
            return response

        except Exception as e:
            print(f"====== 九宫格处理失败：{e} ======")
            return render(request, 'camera_app/grid9.html', {'error': f'处理失败：{str(e)}'})

    return render(request, 'camera_app/grid9.html')
@login_required
def sketch(request):
    if request.method == 'POST':
        photo_file = request.FILES.get('photo')
        if not photo_file:
            return render(request, 'camera_app/sketch.html', {'error': '请上传照片'})
            
        try:
            # 1. 把上传的文件转成 OpenCV 能看懂的格式
            file_bytes = np.frombuffer(photo_file.read(), np.uint8)
            img = cv2.imdecode(file_bytes, cv2.IMREAD_COLOR)
            
            # 2. 核心算法：把图像转成灰度图，然后进行“颜色减淡”混合
            # 这个算法就是网上那些素描滤镜的底层原理
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            inverted = cv2.bitwise_not(gray)
            blurred = cv2.GaussianBlur(inverted, (21, 21), 0)
            inverted_blurred = cv2.bitwise_not(blurred)
            
            # 3. 颜色减淡混合，生成素描效果
            sketch_img = cv2.divide(gray, inverted_blurred, scale=256.0)
            
            # 4. 把结果转回普通图片格式返回
            _, buffer = cv2.imencode('.jpg', sketch_img)
            
            response = HttpResponse(buffer.tobytes(), content_type='image/jpeg')
            response['Content-Disposition'] = 'attachment; filename="素描照.jpg"'
            return response

        except Exception as e:
            print(f"====== 素描处理失败：{e} ======")
            return render(request, 'camera_app/sketch.html', {'error': f'处理失败：{str(e)}'})

    return render(request, 'camera_app/sketch.html')
@login_required
def gif_maker(request):
    if request.method == 'POST':
        photo_file = request.FILES.get('photo')
        if not photo_file:
            return render(request, 'camera_app/gif_maker.html', {'error': '请上传照片'})
            
        try:
            # 1. 打开图片并裁剪成 4:3 比例，限制最大宽度防止 GIF 太大
            img = Image.open(photo_file)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
                
            # 限制一下尺寸，GIF 不能太大，否则发微信会卡
            img = ImageOps.fit(img, (800, 600), Image.Resampling.LANCZOS)
            
            frames = []
            num_frames = 20  # 总共生成 20 帧
            
            # 2. 循环生成每一帧
            for i in range(num_frames):
                # 利用正弦函数产生平滑的来回晃动感 (0 到 2π)
                progress = math.sin(i * (2 * math.pi / num_frames))
                
                # 镜头微微放大和偏移
                scale = 1.05 + (progress * 0.03)  # 缩放比例在 1.02 - 1.08 之间变动
                offset_x = int(progress * 10)     # 左右晃动
                offset_y = int(progress * -5)     # 上下晃动
                
                # 重新裁剪并缩放，产生推拉镜头感
                frame_img = img.copy()
                
                # 这里我们为了实现推拉，直接改变 crop 的框
                w, h = frame_img.size
                new_w, new_h = int(w / scale), int(h / scale)
                left = (w - new_w) // 2 + offset_x
                top = (h - new_h) // 2 + offset_y
                
                # 确保不越界
                left = max(0, min(left, w - new_w))
                top = max(0, min(top, h - new_h))
                
                frame_img = frame_img.crop((left, top, left + new_w, top + new_h))
                frame_img = frame_img.resize((800, 600), Image.Resampling.LANCZOS)
                
                # 加一点复古噪点（可选，增加胶片感）
                # draw = ImageDraw.Draw(frame_img)
                # for _ in range(500):
                #     x = random.randint(0, 799)
                #     y = random.randint(0, 599)
                #     draw.point((x, y), fill=(255, 255, 255))
                
                frames.append(frame_img)
                
            # 3. 把帧序列保存为 GIF
            gif_buffer = io.BytesIO()
            # 第一帧保存，并把后面的帧全部加上去
            frames[0].save(
                gif_buffer, 
                format='GIF', 
                save_all=True, 
                append_images=frames[1:], 
                duration=50,  # 每帧停留 50 毫秒
                loop=0        # 无限循环
            )
            gif_buffer.seek(0)
            
            response = HttpResponse(gif_buffer.getvalue(), content_type='image/gif')
            response['Content-Disposition'] = 'attachment; filename="动态相片.gif"'
            return response

        except Exception as e:
            print(f"====== GIF 处理失败：{e} ======")
            return render(request, 'camera_app/gif_maker.html', {'error': f'处理失败：{str(e)}'})

    return render(request, 'camera_app/gif_maker.html')