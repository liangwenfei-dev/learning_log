from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from PIL import Image
import io
import requests


@login_required
def camera_home(request):
    return render(request,'camera_app/home.html')

from rembg import remove

@login_required
def id_photo(request):
    if request.method == 'POST':
        photo_file = request.FILES.get('photo')
        bg_color = request.POST.get('bg_color', 'white')
        size_type = request.POST.get('size_type', '1inch') # 接收尺寸
        output_type = request.POST.get('output_type', 'pdf') # 接收格式
        
        if not photo_file:
            return render(request, 'camera_app/id_photo.html', {'error': '请上传照片'})
            
        try:
            API_KEY = "rac_live_175fd02e940213ae17fb5e69919e52c4cd6893613c6ad501"
            
            # 发送请求给云端 AI 抠图
            response = requests.post(
                'https://remove.ac/v1.0/removebg',
                files={'image_file': photo_file},
                data={'size': 'auto'},
                headers={'X-Api-Key': API_KEY},
            )
            
            if response.status_code == requests.codes.ok:
                output_img = Image.open(io.BytesIO(response.content))
                
                # 换背景色
                bg_colors = {
                    'white': (255, 255, 255),
                    'blue': (67, 142, 219),
                    'red': (255, 0, 0),
                }
                bg_rgb = bg_colors.get(bg_color, (255, 255, 255))
                background = Image.new("RGB", output_img.size, bg_rgb)
                background.paste(output_img, (0, 0), output_img)
                
                # 👇 动态设置尺寸 (按 300 DPI 计算)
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
                
                # 👇 判断输出格式
                if output_type == 'single_jpg':
                    # 直接返回单张 JPG
                    img_buffer = io.BytesIO()
                    final_img.save(img_buffer, format="JPEG", quality=95)
                    img_buffer.seek(0)
                    
                    response_file = HttpResponse(img_buffer.getvalue(), content_type='image/jpeg')
                    response_file['Content-Disposition'] = 'attachment; filename="电子版证件照.jpg"'
                    return response_file
                
                else: # pdf 排版
                    # 6寸相纸排版 (1200x1800)
                    paper = Image.new("RGB", (1200, 1800), (255, 255, 255))
                    gap = 40 # 间距
                    
                    # 计算能排几行几列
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
                
            else:
                return render(request, 'camera_app/id_photo.html', {'error': f'AI 抠图失败，错误码：{response.status_code}'})

        except Exception as e:
            print(f"====== 处理失败：{e} ======")
            return render(request, 'camera_app/id_photo.html', {'error': f'处理失败：{str(e)}'})

    return render(request, 'camera_app/id_photo.html')