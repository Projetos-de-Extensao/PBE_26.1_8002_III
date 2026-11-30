from datetime import date

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from django.conf import settings
from django.core.cache import cache

from .cache import versao_indicadores
from .permissions import IsCoordenador, IsSecretaria, perfil_coordenador
from .enums import Unidade
from .services.indicadores import calcular_indicadores, cursos_visiveis


class DashboardIndicadoresAPIView(APIView):
    """
    Indicadores agregados de alunos, processos, contratos e relatórios,
    consumidos pela tela de Dashboards do front-end.

    Regras de acesso (RBAC):
    - Secretaria  → visão geral (todos os alunos).
    - Coordenador → apenas alunos dos cursos da sua área.
    - Aluno       → 403.
    """
    permission_classes = [IsSecretaria | IsCoordenador]

    @extend_schema(
        summary="Indicadores do dashboard",
        description=(
            "Retorna os indicadores agregados exibidos na tela de Dashboards. "
            "O escopo depende do perfil: a Secretaria vê todos os alunos e o "
            "Coordenador vê apenas os alunos da sua área."
        ),
        parameters=[
            OpenApiParameter(
                name='meses',
                description='Quantidade de meses na série de processos abertos (1 a 24, padrão 12).',
                required=False,
                type=int,
            ),
            OpenApiParameter(
                name='curso',
                description='Filtra por curso (id). A Coordenação só pode usar cursos da sua área.',
                required=False,
                type=int,
            ),
            OpenApiParameter(
                name='unidade',
                description='Filtra pela unidade do aluno (barra ou botafogo).',
                required=False,
                type=str,
            ),
        ],
        responses={200: OpenApiTypes.OBJECT},
    )
    def get(self, request, *args, **kwargs):
        meses = request.query_params.get('meses', '12')
        try:
            meses = int(meses)
        except (TypeError, ValueError):
            raise ValidationError({'meses': 'Informe um número inteiro entre 1 e 24.'})
        if not 1 <= meses <= 24:
            raise ValidationError({'meses': 'Informe um número inteiro entre 1 e 24.'})

        curso_id = request.query_params.get('curso') or None
        if curso_id is not None:
            try:
                curso_id = int(curso_id)
            except (TypeError, ValueError):
                raise ValidationError({'curso': 'Informe o id numérico do curso.'})
            if not cursos_visiveis(request.user).filter(pk=curso_id).exists():
                raise ValidationError({'curso': 'Curso inexistente ou fora da sua área.'})

        unidade = request.query_params.get('unidade') or None
        if unidade is not None and unidade not in Unidade.values:
            raise ValidationError({'unidade': f"Use uma destas unidades: {', '.join(Unidade.values)}."})

        # Coordenador vê só a própria área; o cache é separado por escopo e filtros.
        if hasattr(request.user, 'coordenador') and not hasattr(request.user, 'secretaria'):
            escopo = f"area-{perfil_coordenador(request.user).pk}"
        else:
            escopo = "geral"
        chave = (
            f"indicadores:v{versao_indicadores()}:{escopo}:{meses}:"
            f"{curso_id or '-'}:{unidade or '-'}:{date.today().isoformat()}"
        )

        dados = cache.get(chave)
        if dados is None:
            dados = calcular_indicadores(request.user, meses=meses, curso_id=curso_id, unidade=unidade)
            cache.set(chave, dados, timeout=settings.CACHE_TTL_INDICADORES)
        return Response(dados)
