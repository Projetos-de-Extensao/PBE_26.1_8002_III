from rest_framework.permissions import BasePermission
from .models import Aluno, Secretaria, Coordenador


class IsAluno(BasePermission):
    """
    Verifica se o usuário autenticado via JWT pertence ao grupo 'Aluno'.
    Como essa validação é chamada a cada request, utilizamos cache na própria
    instância do request (`_cached_is_aluno`) para não sobrecarregar o banco
    quando a mesma permissão for chamada mais de uma vez durante o fluxo.
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        # Cache para evitar queries repetidas no mesmo request
        if not hasattr(request, '_cached_is_aluno'):
            request._cached_is_aluno = hasattr(request.user, 'aluno')
        return request._cached_is_aluno
    
class IsCoordenador(BasePermission):
    """
    Garante que o endpoint só será acessível por Coordenadores (ex: Avaliar Relatórios).
    Também possui mecanismo de cache por request para performance.
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if not hasattr(request, '_cached_is_coordenador'):
            request._cached_is_coordenador = hasattr(request.user, 'coordenador')
        return request._cached_is_coordenador
    
class IsSecretaria(BasePermission):
    """
    Garante que o endpoint só será acessível pela Secretaria (ex: Validar Contratos).
    Utiliza cache no nível de requisição para evitar latência desnecessária.
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        if not hasattr(request, '_cached_is_secretaria'):
            request._cached_is_secretaria = hasattr(request.user, 'secretaria')
        return request._cached_is_secretaria


# ── Acesso ao perfil do usuário autenticado ──────────────────────────────
# Em produção `request.user` é um `Usuario` e o perfil é acessado pelo vínculo
# multi-tabela (`user.secretaria`, `user.aluno`...). Se `request.user` já for a
# própria subclasse, esse atributo colide com o related_name dos FKs de Processo
# ("secretaria", "aluno") e devolveria um RelatedManager. Estas funções resolvem
# os dois casos.

def perfil_secretaria(user):
    return user if isinstance(user, Secretaria) else user.secretaria


def perfil_coordenador(user):
    return user if isinstance(user, Coordenador) else user.coordenador


def perfil_aluno(user):
    return user if isinstance(user, Aluno) else user.aluno
