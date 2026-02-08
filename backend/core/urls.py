from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.http import JsonResponse

def api_root(request):
    return JsonResponse({
        'message': 'TASP Monitoring System API',
        'endpoints': {
            'admin': '/admin/',
            'api_auth': '/api/auth/',
            'api_works': '/api/works/',
            'api_media': '/api/media/',
            'api_payments': '/api/payments/',
            'api_reports': '/api/reports/',
        }
    })

urlpatterns = [
    path('', api_root, name='api_root'),
    path('admin/', admin.site.urls),
    path('api/auth/', include('users.urls')),
    path('api/works/', include('works.urls')),
    path('api/media/', include('media.urls')),
    path('api/payments/', include('payments.urls')),
    path('api/reports/', include('reports.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)