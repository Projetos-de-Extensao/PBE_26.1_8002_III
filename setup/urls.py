
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView

from core.saude import saude

handler500 = 'core.observability.handler500'


urlpatterns = [
    path('admin/', admin.site.urls),
    path('saude/', saude, name='saude'),
    path('auth/', include('user_auth.urls')),
    path('', include('core.urls')),

    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc')
]
