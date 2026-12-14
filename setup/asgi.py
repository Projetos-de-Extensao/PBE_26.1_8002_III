"""
ASGI config for setup project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/asgi/
"""

import os

from django.core.asgi import get_asgi_application

from setup.infraestrutura import validar_infraestrutura_obrigatoria

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'setup.settings')

validar_infraestrutura_obrigatoria(contexto="ASGI")
application = get_asgi_application()
