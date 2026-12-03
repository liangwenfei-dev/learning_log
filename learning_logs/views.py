from django.db.models import Q
import fitz 
from django.core.paginator import Paginator
from django.shortcuts import render,redirect,get_object_or_404
from .forms import TopicForm,EntryForm
from .models import Topic,Entry
from django.contrib.auth.decorators import login_required
from django.urls import reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import UpdateView,DeleteView,ListView,CreateView,DetailView
from django.http import JsonResponse
from django.db.models import Count
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.template.loader import get_template
from xhtml2pdf import pisa
import io
from PIL import Image,ImageFile
ImageFile.LOAD_TRUNCATED_IMAGES = True
ImageFile.MAX_IMAGE_PIXELS = 300_000_000
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from django.core.files.base import ContentFile
from reportlab.lib.utils import ImageReader
class IndexView(LoginRequiredMixin,ListView):
    model = Topic
    template_name = 'learning_logs/index.html'
    context_object_name = 'topics'
    paginate_by = 6

    def get_queryset(self):
        search_query = self.request.GET.get('q','').strip()
        queryset = Topic.objects.filter(owner=self.request.user,is_deleted=False).order_by('-date_added')
        if search_query:
            queryset = queryset.filter(
                Q(text__icontains=search_query) |
                Q(entry__text__icontains=search_query,entry__is_deleted=False)).distinct()

        return queryset
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['search_query'] = self.request.GET.get('q','').strip()
        return context
    
    
class TopicDetailView(LoginRequiredMixin,DetailView):
    model = Topic
    template_name = 'learning_logs/topic.html'
    context_object_name = 'topic'

    def get_queryset(self):
        return Topic.objects.filter(owner=self.request.user,is_deleted=False)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['entries'] = self.object.entry_set.filter(is_deleted=False,).order_by('-date_added')
        return context 
class NewTopicView(LoginRequiredMixin, CreateView):
    model = Topic
    form_class = TopicForm
    template_name = 'learning_logs/new_topic.html'
    success_url = reverse_lazy('learning_logs:index')

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)
    
class NewEntryView(LoginRequiredMixin, CreateView):
    model = Entry
    form_class = EntryForm
    template_name = 'learning_logs/new_entry.html'

    def dispatch(self, request, *args, **kwargs):
        self.topic = get_object_or_404(Topic, id=kwargs['topic_id'], owner=request.user)
        return super().dispatch(request, *args, **kwargs)

    def post(self, request, *args, **kwargs):
        self.object = None  # 👈 就是这句！让系统知道还没创建对象
        form = self.form_class(request.POST, request.FILES)
        
        if form.is_valid():
            entry = form.save(commit=False)
            entry.topic = self.topic
            entry.save()
            return redirect(self.get_success_url())
        else:
            print("表单错误原因：", form.errors)
            # 如果表单错误，安全地返回错误信息给前端
            return self.render_to_response(self.get_context_data(form=form))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['topic'] = self.topic
        return context

    def get_success_url(self):
        return reverse_lazy('learning_logs:topic', kwargs={'pk': self.topic.id})
class EditTopicView(LoginRequiredMixin,UpdateView):
    model = Topic
    form_class = TopicForm
    template_name = 'learning_logs/edit_topic.html'
    success_url = reverse_lazy('learning_logs:index')

    def get_queryset(self):
        return Topic.objects.filter(owner=self.request.user)
class EditEntryView(LoginRequiredMixin, UpdateView):
    model = Entry
    form_class = EntryForm
    template_name = 'learning_logs/edit_entry.html'

    def get_queryset(self):
        return Entry.objects.filter(topic__owner=self.request.user)

    def get_success_url(self):
        return reverse_lazy('learning_logs:topic', kwargs={'pk': self.object.topic_id})

    # 👇 加上这个方法，强制让编辑视图接收文件
    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if self.request.method in ('POST', 'PUT'):
            kwargs.update({'files': self.request.FILES})
        return kwargs
        
class DeleteTopicView(LoginRequiredMixin,DeleteView):
    model = Topic
    success_url = reverse_lazy('learning_logs:index')
    template_name = 'learning_logs/delete_topic.html'

    def get_queryset(self):
        return Topic.objects.filter(owner=self.request.user)
    def form_valid(self,form):
        topic = self.get_object()
        topic.is_deleted = True
        topic.entry_set.filter(is_deleted=False).update(is_deleted=True)
        topic.save()
        return redirect(self.success_url)
    
class DeleteEntryView(LoginRequiredMixin,DeleteView):
    model = Entry
    template_name = 'learning_logs/delete_entry.html'

    def get_queryset(self):
        return Entry.objects.filter(topic__owner=self.request.user)

    def form_valid(self,form):
        self.object = self.get_object()
        self.object.is_deleted = True
        self.object.save()
        return redirect(self.get_success_url())

    def get_success_url(self):
        return reverse_lazy('learning_logs:topic', kwargs={'pk': self.object.topic_id})
class TrashListView(LoginRequiredMixin,ListView):
    model = Topic
    template_name = 'learning_logs/trash.html'
    context_object_name = 'topics'

    def get_queryset(self):
        return Topic.objects.filter(owner=self.request.user,is_deleted=True).order_by('-date_added')
@login_required
def search_suggestions(request):
    query = request.GET.get('q','')
    if query:
        topics = Topic.objects.filter(owner=request.user,is_deleted=False,text__icontains=query)[:5]
        data = [{'id': t.id,'text': t.text} for t in topics ]
        return JsonResponse(data, safe=False)
    return JsonResponse([],safe=False)
@login_required
def restore_topic(request,topic_id):
    topic = get_object_or_404(Topic,id=topic_id,owner=request.user,is_deleted=True)
    topic.is_deleted = False
    topic.entry_set.update(is_deleted=False)
    topic.save()

    return redirect('learning_logs:trash')
@login_required
def dashboard(request):
    return render(request,'learning_logs/dashboard.html')
@login_required
def chart_data(request):
    data = Entry.objects.filter(topic__owner=request.user, is_deleted=False, topic__is_deleted=False) \
        .annotate(month=TruncMonth('date_added')) \
        .values('month') \
        .annotate(count=Count('id')) \
        .order_by('month')

    labels = []
    counts = []
    for item in data:
        if item['month']:
            # 👇 注意这里的括号！先格式化，再 append
            labels.append(item['month'].strftime('%Y年%m月'))
            counts.append(item['count'])

    return JsonResponse({'labels': labels, 'counts': counts})
from accounts.models import Profile # 👈 顶部导入

@login_required
def profile(request):
    # 获取或者创建当前用户的资料
    user_profile, created = Profile.objects.get_or_create(user=request.user)
    
    # 统计数据
    topic_count = Topic.objects.filter(owner=request.user, is_deleted=False).count()
    entry_count = Entry.objects.filter(topic__owner=request.user, is_deleted=False).count()
    
    context = {
        'topic_count': topic_count,
        'entry_count': entry_count,
        'profile': user_profile,  # 👈 传给模板
    }
    return render(request, 'learning_logs/profile.html', context)
@login_required
def empty_trash(request):
    if request.method == 'POST':
        Topic.objects.filter(owner=request.user,is_deleted=True).delete()
        

        
    return redirect('learning_logs:trash')
def custom_404(request, exception):
    return render(request, '404.html', status=404)
# 👇 放到文件最顶部（和其他 import 放在一起）
from accounts.models import Profile
from accounts.forms import ProfileForm

# 👇 放到文件最底部
@login_required
def edit_profile(request):
    # 获取当前用户的 Profile 对象（如果不存在则自动创建）
    user_profile, created = Profile.objects.get_or_create(user=request.user)
    
    if request.method == 'POST':
        # 一定要加 request.FILES，否则图片传不上去
        form = ProfileForm(request.POST, request.FILES, instance=user_profile)
        if form.is_valid():
            form.save()
            # 保存后跳回个人主页（这里的 'profile' 是你之前展示统计数据的那个路由）
            return redirect('learning_logs:profile') 
    else:
        form = ProfileForm(instance=user_profile)
        
    context = {
        'form': form,
        'profile': user_profile,  # 把 profile 传给模板，上面才能显示头像
    }
    # 注意这里的模板路径，必须和你的 HTML 文件位置对应
    return render(request, 'accounts/profile.html', context)
@login_required
def export_topic_pdf(request,topic_id):
    topic = get_object_or_404(Topic,id=topic_id,owner=request.user,is_deleted=False)
    entries = topic.entry_set.filter(is_deleted=False).order_by('date_added')
    context = {
        'topic': topic,
        'entries': entries,
    }
    template_path = 'learning_logs/pdf_template.html'
    template = get_template(template_path)
    html = template.render(context)
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment;filename="{topic.text}_笔记.pdf"'
    pisa_status = pisa.CreatePDF(io.BytesIO(html.encode('UTF-8')),dest=response,encoding='utf-8')
    if pisa_status.err:
        return HttpResponse('生成PDF 失败<pre>' + html + '</pre>')
    return response


@login_required
def split_image_to_pdf(request):
    # 1. 如果是 GET 请求，直接返回页面
    if request.method == 'GET':
        return render(request, 'learning_logs/split_pdf.html')

    # 2. 如果是 POST 请求
    if request.method == 'POST':
        image_file = request.FILES.get('image')
        if not image_file:
            return render(request, 'learning_logs/split_pdf.html', {'error': '请上传一张图片'})
        
        try:
            # 打开图片并获取宽高
            img = Image.open(image_file)
            img_width, img_height = img.size
            
            # 计算 A4 比例并切分
            a4_ratio = 1.414
            slice_height = int(img_width * a4_ratio)
            num_slices = (img_height + slice_height - 1) // slice_height
            
            # 准备生成 PDF
            pdf_buffer = io.BytesIO()
            c = canvas.Canvas(pdf_buffer, pagesize=A4)
            a4_w, a4_h = A4
            
            for i in range(num_slices):
                top = i * slice_height
                bottom = min((i + 1) * slice_height, img_height)
                
                # 切割图片
                box = (0, top, img_width, bottom)
                slice_img = img.crop(box)
                
                # 当前切片的宽高
                slice_w = img_width
                slice_h = bottom - top
                
                # 保存切片为临时 PNG
                img_temp = io.BytesIO()
                # 如果原图不是 RGB（比如有透明通道的 PNG），转换成 RGB 才能存为 JPEG
                if slice_img.mode in ("RGBA", "P"):
                    slice_img = slice_img.convert("RGB")
                slice_img.save(img_temp, format='JPEG', quality=90)
                img_temp.seek(0)
                
                # 👇 核心修改：计算等比例缩放，防止变形
                # 计算当前切片如果按 A4 宽度缩放，高度是多少
                scaled_height = a4_w * (slice_h / slice_w)
                
                # 如果缩放后的高度超过了 A4 纸的高度，说明要按高度来适配
                if scaled_height > a4_h:
                    scaled_height = a4_h
                    scaled_width = a4_h * (slice_w / slice_h)
                else:
                    scaled_width = a4_w
                
                # 计算居中留白的坐标
                x = (a4_w - scaled_width) / 2
                y = a4_h - scaled_height  # 从顶部往下画
                
                # 画到 PDF 上，使用计算好的缩放宽高
                c.drawImage(ImageReader(img_temp), x, y, width=scaled_width, height=scaled_height)
                c.showPage()
            
            # 保存 PDF 并返回
            c.save()
            pdf_buffer.seek(0)
            
            response = HttpResponse(pdf_buffer.getvalue(), content_type='application/pdf')
            response['Content-Disposition'] = 'attachment; filename="打印版_A4.pdf"'
            return response
            
        except Exception as e:
            # 如果处理图片报错，把错误信息打印出来，并返回页面提示
            print(f"====== 处理图片发生错误: {e} ======")
            return render(request, 'learning_logs/split_pdf.html', {'error': f'处理失败：{str(e)}'})

    # 3. 如果既不是 GET 也不是 POST（比如 PUT），返回个 405 错误
    return HttpResponse("不支持的请求方法", status=405)
@login_required
def toolbox(request):
    return render(request, 'learning_logs/toolbox.html')
@login_required
def split_pdf_file(request):
    if request.method == 'GET':
        # 为了简单，咱们直接在这个视图里返回和图片一样的模板，或者单独建一个模板
        return render(request, 'learning_logs/split_pdf_file.html')

    if request.method == 'POST':
        pdf_file = request.FILES.get('pdf_file')
        if not pdf_file:
            return render(request, 'learning_logs/split_pdf_file.html', {'error': '请上传一个 PDF 文件'})
        
        try:
            # 1. 把上传的文件读入内存
            pdf_bytes = pdf_file.read()
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
            
            # 2. 创建一个新的空白 PDF 用于存放切割后的页面
            out_doc = fitz.open()
            
            # 3. 遍历原 PDF 的每一页
            for page_num in range(len(doc)):
                page = doc.load_page(page_num)
                rect = page.rect
                width, height = rect.width, rect.height
                
                # 判断是不是 A3 比例（横向较宽）
                if width > height:
                    # A3 横版，对半切
                    # 左半边
                    left_rect = fitz.Rect(0, 0, width / 2, height)
                    page_left = out_doc.new_page(width=width/2, height=height)
                    page_left.show_pdf_page(page_left.rect, doc, page_num, clip=left_rect)
                    
                    # 右半边
                    right_rect = fitz.Rect(width / 2, 0, width, height)
                    page_right = out_doc.new_page(width=width/2, height=height)
                    page_right.show_pdf_page(page_right.rect, doc, page_num, clip=right_rect)
                else:
                    # 如果不是 A3，直接原样复制过去
                    out_doc.insert_pdf(doc, from_page=page_num, to_page=page_num)
            
            # 4. 保存为新的 PDF 字节流
            out_bytes = out_doc.write()
            
            # 5. 返回下载
            response = HttpResponse(out_bytes, content_type='application/pdf')
            response['Content-Disposition'] = 'attachment; filename="切分后的A4试卷.pdf"'
            return response
            
        except Exception as e:
            print(f"====== PDF 切割发生错误: {e} ======")
            return render(request, 'learning_logs/split_pdf_file.html', {'error': f'处理失败：{str(e)}'})
            
    return HttpResponse("不支持的请求方法", status=405)