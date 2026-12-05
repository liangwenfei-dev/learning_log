from django.urls import path
from . import views

app_name = 'camera_app'
urlpatterns = [
    path('id_photo/', views.id_photo, name='id_photo'),
    path('', views.camera_home, name='home'),
    path('polaroid/', views.polaroid, name='polaroid'),
    path('grid9/', views.grid9, name='grid9'),
    path('sketch/', views.sketch, name='sketch'),
    path('gif_maker/',views.gif_maker,name='gif_maker'),
]