
from django.conf import settings
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView

from core.armazenamento import servir_arquivo_assinado
from core.saude import saude, saude_completa

handler500 = 'core.observability.handler500'


urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path('saude/', saude, name='saude'),
    path('saude/completa/', saude_completa, name='saude_completa'),
    # Links assinados de download no modo local (sem bucket). Com bucket, o link é do próprio S3.
    path('arquivos/<str:token>/', servir_arquivo_assinado, name='arquivo_assinado'),
    path('auth/', include('user_auth.urls')),
    path('', include('core.urls')),
]

if settings.API_DOCS_PUBLICAS:
    urlpatterns += [
        path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
        path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
        path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
    ]
