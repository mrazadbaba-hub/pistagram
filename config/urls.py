from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.views.generic import TemplateView
from django.views.static import serve
urlpatterns = [
    path('admin/', admin.site.urls),
    path('', TemplateView.as_view(template_name='index.html')),
    path('api/', include('core.urls')),
    path('style.css', serve, {'document_root': settings.BASE_DIR / 'static', 'path': 'style.css'}),
    path('app.js', serve, {'document_root': settings.BASE_DIR / 'static', 'path': 'app.js'}),
    path('manifest.json', serve, {'document_root': settings.BASE_DIR / 'static', 'path': 'manifest.json'}),
    path('icon.svg', serve, {'document_root': settings.BASE_DIR / 'static', 'path': 'icon.svg'}),
    path('sw.js', serve, {'document_root': settings.BASE_DIR / 'static', 'path': 'sw.js'}),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
