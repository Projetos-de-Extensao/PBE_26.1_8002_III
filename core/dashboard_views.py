from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsCoordenador, IsSecretaria
from .services.indicadores import calcular_indicadores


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

        return Response(calcular_indicadores(request.user, meses=meses))
