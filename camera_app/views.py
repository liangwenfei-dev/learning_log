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
        
        if not photo_file:
            return render(request, 'camera_app/id_photo.html', {'error': '请上传照片'})
            
        try:
            # 👇 把下面引号里的内容，换成你刚才在 remove.ac 复制的 API Key
            API_KEY = "rac_live_b2affa679e4b6a71aa3dd93e35a3176b74c609729b411068" 
            
            # 发送请求给云端 AI 抠图
            response = requests.post(
                'https://remove.ac/v1.0/removebg',
                files={'image_file': photo_file},
                data={'size': 'auto'},
                headers={'X-Api-Key': API_KEY},
            )
            
            if response.status_code == requests.codes.ok:
                # 接收云端抠好的透明背景图
                output_img = Image.open(io.BytesIO(response.content))
                
                # 换背景色
                bg_colors = {
                    'white': (255, 255, 255),
                    'blue': (67, 142, 219),   # 标准证件照蓝
                    'red': (255, 0, 0),       # 标准证件照红
                }
                bg_rgb = bg_colors.get(bg_color, (255, 255, 255))
                
                background = Image.new("RGB", output_img.size, bg_rgb)
                background.paste(output_img, (0, 0), output_img)
                
                # 居中裁剪成 1寸照比例 (295x413)
                target_ratio = 295 / 413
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
                    
                # 缩放并排版（2列 x 4行，共 8 张）
                img = background.resize((295, 413), Image.Resampling.LANCZOS)
                paper = Image.new("RGB", (1200, 1800), (255, 255, 255))
                start_x = (1200 - (295 * 2 + 50)) // 2
                start_y = (1800 - (413 * 4 + 50 * 3)) // 2
                
                for row in range(4):
                    for col in range(2):
                        x = start_x + col * (295 + 50)
                        y = start_y + row * (413 + 50)
                        paper.paste(img, (x, y))
                        
                # 导出 PDF
                pdf_buffer = io.BytesIO()
                paper.save(pdf_buffer, format="PDF", resolution=300)
                pdf_buffer.seek(0)
                
                response_pdf = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
                response_pdf['Content-Disposition'] = 'attachment; filename="证件照_排版.pdf"'
                return response_pdf
                
            else:
                # 如果云端抠图失败
                print("====== remove.ac 报错详情：", response.text) # 👈 加上这句
                return render(request, 'camera_app/id_photo.html', {'error': f'AI 抠图失败，错误码：{response.status_code}'})

        except Exception as e:
            print(f"====== 处理失败：{e} ======")
            return render(request, 'camera_app/id_photo.html', {'error': f'处理失败：{str(e)}'})

    return render(request, 'camera_app/id_photo.html')