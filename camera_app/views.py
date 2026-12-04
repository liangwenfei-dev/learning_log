from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from PIL import Image
import io


@login_required
def camera_home(request):
    return render(request,'camera_app/home.html')

from rembg import remove

@login_required
def id_photo(request):
    if request.method == 'POST':
        photo_file = request.FILES.get('photo')
        if not photo_file:
            return render(request, 'camera_app/id_photo.html', {'error': '请上传照片'})
            
        try:
            # 1. 打开图片
            img = Image.open(photo_file)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
                
            # 2. 居中裁剪成 1寸照比例 (宽 295, 高 413)
            target_ratio = 295 / 413
            img_w, img_h = img.size
            current_ratio = img_w / img_h
            
            if current_ratio > target_ratio:
                new_w = int(img_h * target_ratio)
                left = (img_w - new_w) // 2
                img = img.crop((left, 0, left + new_w, img_h))
            else:
                new_h = int(img_w / target_ratio)
                top = (img_h - new_h) // 2
                img = img.crop((0, top, img_w, top + new_h))
                
            # 3. 缩放到标准 1寸照尺寸
            img = img.resize((295, 413), Image.Resampling.LANCZOS)
            
            # 4. 排版到 6寸相纸上 (2列 x 4行，共 8 张)
            paper = Image.new("RGB", (1200, 1800), (255, 255, 255))
            start_x = (1200 - (295 * 2 + 50)) // 2
            start_y = (1800 - (413 * 4 + 50 * 3)) // 2
            
            for row in range(4):
                for col in range(2):
                    x = start_x + col * (295 + 50)
                    y = start_y + row * (413 + 50)
                    paper.paste(img, (x, y))
                    
            # 5. 导出 PDF
            pdf_buffer = io.BytesIO()
            paper.save(pdf_buffer, format="PDF", resolution=300)
            pdf_buffer.seek(0)
            
            response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
            response['Content-Disposition'] = 'attachment; filename="证件照_排版.pdf"'
            return response

        except Exception as e:
            print(f"====== 处理失败：{e} ======")
            return render(request, 'camera_app/id_photo.html', {'error': f'处理失败：{str(e)}'})

    return render(request, 'camera_app/id_photo.html')