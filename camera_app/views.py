from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from PIL import Image
import io
import requests
import os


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