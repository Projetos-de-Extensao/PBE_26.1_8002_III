"""
WSGI config for setup project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

from setup.infraestrutura import validar_infraestrutura_obrigatoria

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'setup.settings')

validar_infraestrutura_obrigatoria(contexto="WSGI")
application = get_wsgi_application()
