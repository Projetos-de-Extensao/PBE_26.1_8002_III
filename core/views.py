import os
from django.shortcuts import get_object_or_404
from django.db import IntegrityError
from django.db.models import Prefetch
from django.http import Http404
from rest_framework.response import Response
from rest_framework.pagination import PageNumberPagination
from rest_framework import status, serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from drf_spectacular.utils import extend_schema, OpenApiParameter, inline_serializer
from drf_spectacular.types import OpenApiTypes
from .serializers import *
from .models import Aluno, Processo, Secretaria, Coordenador, Contrato, Relatorio, HistoricoAvaliacaoContrato, Horarios, FeatureFlag
from .permissions import IsSecretaria, IsAluno, IsCoordenador, perfil_aluno, perfil_coordenador, perfil_secretaria
from .services.email_service import EmailNotificationService
from . import auditoria
from .transacoes import enfileirar
from .armazenamento import gerar_link
from .models import RegistroAuditoria
from core.enums import Veredito, StatusContrato, StatusRelatorio, StatusProcesso
from rest_framework.exceptions import PermissionDenied

def is_secretaria(user):
    return hasattr(user, 'secretaria')


def is_coordenador_restrito(user):
    """Coordenador que não é Secretaria: só enxerga alunos da própria área."""
    return hasattr(user, 'coordenador') and not hasattr(user, 'secretaria')


def is_user_staff(user):
    """
    Verifica se o usuário pertence à camada administrativa (Secretaria ou Coordenador).

    O papel é decidido pelo vínculo do próprio usuário (herança multi-tabela),
    nunca pelo e-mail: e-mail não é único e poderia ser usado para se passar por staff.
    """
    if hasattr(user, '_cached_is_staff'):
        return user._cached_is_staff
    is_staff = hasattr(user, 'secretaria') or hasattr(user, 'coordenador')
    user._cached_is_staff = is_staff
    return is_staff


def get_aluno_do_coordenador_ou_403(user, aluno):
    """Garante que um coordenador só atue sobre alunos dos cursos da sua área."""
    if is_coordenador_restrito(user) and aluno.curso.areaId.coordenador_id != perfil_coordenador(user).pk:
        raise PermissionDenied("Você não tem permissão para acessar alunos de outra área/curso.")
    return aluno


def parse_id(valor, campo):
    """Converte um identificador vindo da requisição em int, devolvendo 400 se for inválido."""
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise serializers.ValidationError({campo: "Informe um identificador numérico válido."})


def get_processo_seguro(processo_id, user, prefetch=None, select=None):
    """
    PREVENÇÃO DE VULNERABILIDADE BOLA (Broken Object Level Authorization / IDOR):
    Busca um processo e garante que o usuário possui o nível de acesso correto.
    - Se for aluno: Verifica se ele é o "dono" do Processo. Retorna 403 caso tente 
      acessar dados de outro aluno forçando o ID na URL.
    - Se for staff:
      - Secretaria: livre.
      - Coordenador: apenas alunos do seu curso.
    """
    queryset = Processo.objects.all()
    if select:
        queryset = queryset.select_related(*select)
    if prefetch:
        queryset = queryset.prefetch_related(*prefetch)

    processo = get_object_or_404(queryset, id=parse_id(processo_id, 'processo_id'))
    
    if not is_user_staff(user):
        try:
            aluno = perfil_aluno(user)
            if processo.aluno != aluno:
                raise PermissionDenied("Você não tem permissão para acessar este processo.")
        except Aluno.DoesNotExist:
            raise PermissionDenied("Usuário não autorizado.")
    else:
        is_coordenador = hasattr(user, 'coordenador')
        is_secretaria = hasattr(user, 'secretaria')
        
        # Se for Coordenador (e não Secretaria), restringe acesso apenas a processos de alunos da sua própria área/curso
        if is_coordenador and not is_secretaria:
            if processo.aluno.curso.areaId.coordenador != perfil_coordenador(user):
                raise PermissionDenied("Você não tem permissão para acessar processos de alunos de outra área/curso.")
            
    return processo
class AlunoAPIView(APIView):
    permission_classes = [IsAluno | IsSecretaria | IsCoordenador]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='matricula', description='Filtra por matrícula do aluno', required=False, type=str),
            OpenApiParameter(name='cpf', description='Filtra por CPF', required=False, type=str),
            OpenApiParameter(name='nome', description='Filtra por nome (busca parcial)', required=False, type=str)
        ],
        responses={200: AlunoSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        """
        Lista alunos do sistema.
        - Secretaria: vê todos os alunos.
        - Coordenador: vê apenas os alunos dos cursos da sua área.
        - Aluno: vê apenas o próprio cadastro.
        O uso de `select_related('curso')` e `prefetch_related('aluno')`
        resolve um problema grave de performance conhecido como N+1 Queries.
        """
        data = Aluno.objects.select_related('curso').prefetch_related('aluno').all()

        if not is_user_staff(request.user):
            data = data.filter(pk=request.user.pk)
        elif is_coordenador_restrito(request.user):
            data = data.filter(curso__areaId__coordenador=perfil_coordenador(request.user))

        matricula = request.query_params.get('matricula', None)
        cpf = request.query_params.get('cpf', None)
        nome = request.query_params.get('nome', None)

        if matricula:
            data = data.filter(matricula=matricula)

        if cpf:
            data = data.filter(cpf=cpf)

        if nome:
            termos_da_busca = nome.split()
            for termo in termos_da_busca:
                data = data.filter(nome__icontains=termo)

        paginator = PageNumberPagination()
        paginated_data = paginator.paginate_queryset(data, request)
        serializer = AlunoSerializer(paginated_data, many=True)
        response = paginator.get_paginated_response(serializer.data)
        if response.data['count'] == 0:
            # Mantém o formato paginado (o front sempre lê `results`) e adiciona a orientação.
            response.data['detail'] = "Nenhum aluno encontrado com os dados informados."
            response.data['sugestao'] = "Tente buscar apenas pelo primeiro nome ou limpe os filtros e tente novamente."
        return response

    @extend_schema(
        request=AlunoSerializer,
        responses={201: AlunoSerializer}
    )
    def post(self, request, *args, **kwargs):
        if not is_user_staff(request.user):
            raise PermissionDenied("Apenas a Secretaria ou a Coordenação podem cadastrar alunos.")
        serializer = AlunoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        curso = serializer.validated_data.get('curso')
        if is_coordenador_restrito(request.user) and curso and curso.areaId.coordenador_id != perfil_coordenador(request.user).pk:
            raise PermissionDenied("Você só pode cadastrar alunos em cursos da sua área.")
        serializer.save()
        auditoria.registrar(request, RegistroAuditoria.Acao.ALUNO_CRIADO, serializer.instance)
        return Response({"detail": "Aluno criado com sucesso!"}, status=status.HTTP_201_CREATED)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='matricula_aluno', description='Matrícula do aluno a ser atualizado', required=True, type=str)
        ],
        request=AlunoSerializer,
        responses={200: AlunoSerializer}
    )
    def patch(self, request, *args, **kwargs):
        """
        Atualiza dados cadastrais de um aluno (`PATCH /aluno/?matricula_aluno=...`) usando
        `AlunoAtualizacaoSerializer` para impedir alteração direta de senha ou aceite LGPD, bloquear
        edição de CPF pela Coordenação e restringir coordenadores apenas a alunos e cursos da própria área.

        Recebe:
            request (Request): Query param `matricula_aluno` e corpo JSON parcial com os campos a atualizar.
        Retorna:
            Response: `200` com `{"detail": "updated"}`, `400` para dados/matrícula inválidos ou `404` se
            o aluno não existir ou estiver fora da área do coordenador.
        """
        if not is_user_staff(request.user):
            raise PermissionDenied("Alunos não podem alterar dados.")
        parsed_data = request.data
        matricula = request.query_params.get('matricula_aluno', None)
        if matricula:
            try:
                old_data = Aluno.objects.select_related('curso__areaId').get(matricula=matricula)
            except Aluno.DoesNotExist:
                return Response({"detail": "Aluno não encontrado"}, status=status.HTTP_404_NOT_FOUND)
            get_aluno_do_coordenador_ou_403(request.user, old_data)

            serializer = AlunoAtualizacaoSerializer(
                old_data, data=parsed_data, partial=True,
                pode_alterar_cpf=not is_coordenador_restrito(request.user),
            )
            serializer.is_valid(raise_exception=True)
            novo_curso = serializer.validated_data.get('curso')
            if is_coordenador_restrito(request.user) and novo_curso and novo_curso.areaId.coordenador_id != perfil_coordenador(request.user).pk:
                raise PermissionDenied("Você só pode mover alunos para cursos da sua área.")
            serializer.save()
            auditoria.registrar(request, RegistroAuditoria.Acao.ALUNO_ALTERADO, old_data, campos=sorted(serializer.validated_data.keys()))
            return Response({"detail": "updated"}, status=status.HTTP_200_OK)
        else:
            return Response({"detail": "Matrícula não informada"}, status=status.HTTP_400_BAD_REQUEST)

class ProcessoAPIView(APIView):
    permission_classes = [IsAluno | IsSecretaria | IsCoordenador]

    @extend_schema(
        parameters=[
            OpenApiParameter(name='matricula_aluno', description='Filtra por matrícula do aluno', required=False, type=str),
            OpenApiParameter(name='status', description='Filtra por status do processo', required=False, type=str),
            OpenApiParameter(name='nome_empresa', description='Filtra por nome da empresa', required=False, type=str)
        ],
        responses={200: ProcessoSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        data = Processo.objects.select_related(
            'aluno__curso', 'secretaria', 'coordenacao'
        ).prefetch_related(
            Prefetch('contrato_set', queryset=Contrato.objects.order_by('id').prefetch_related(
                'historicoavaliacaocontrato_set__avaliador')),
            Prefetch('relatorio_set', queryset=Relatorio.objects.order_by('id').prefetch_related(
                'historicoavaliacaorelatorio_set__avaliador')),
        )
        if not is_user_staff(request.user):
            data = data.filter(aluno_id=request.user.pk)
        elif is_coordenador_restrito(request.user):
            data = data.filter(aluno__curso__areaId__coordenador=perfil_coordenador(request.user))

        matricula_aluno = request.query_params.get('matricula_aluno', None)
        status_filtro = request.query_params.get('status', None)
        nome_empresa = request.query_params.get('nome_empresa', None)

        if matricula_aluno is not None:
            data = data.filter(aluno__matricula=matricula_aluno)
        
        if status_filtro is not None:
            if status_filtro == StatusContrato.PENDENTE:
                data = data.filter(contrato__status=StatusContrato.PENDENTE).distinct()
            else:
                data = data.filter(status=status_filtro)
                
        if nome_empresa is not None:
            data = data.filter(nome_empresa__icontains=nome_empresa)

        paginator = PageNumberPagination()
        paginated_data = paginator.paginate_queryset(data, request)
        serializer = ProcessoSerializer(paginated_data, many=True)
        return paginator.get_paginated_response(serializer.data)

    @extend_schema(
        request=ProcessoSerializer,
        responses={201: ProcessoSerializer}
    )
    def post(self, request, *args, **kwargs):
        """
        Inicia um novo processo de estágio (`POST /processo/`), sempre com status `aberto` e vinculado
        ao coordenador da área do curso do aluno. Garante que alunos abram processos apenas para si
        mesmos e que coordenadores não descubram matrículas de outras áreas (mesmo erro de inexistente).

        Recebe:
            request (Request): Corpo JSON com `nome_empresa` e `matricula_aluno` (obrigatória para staff).
        Retorna:
            Response: `201` ao criar o processo, `400` para dados inválidos/fora de escopo, ou `409` em duplicidade.
        """
        parsed_data = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)
        
        # UC-08: iniciar_processo (Regras de Negócio)
        # Aluno sempre abre processo para si mesmo; staff precisa informar a matrícula.
        if not is_user_staff(request.user):
            parsed_data['matricula_aluno'] = request.user.matricula
        elif not parsed_data.get('matricula_aluno'):
            return Response(
                {"detail": "Secretaria/Coordenação deve selecionar a matrícula do aluno."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Coordenação: aluno fora da área tem a mesma resposta de matrícula inexistente,
        # para não revelar quem existe em outras áreas.
        if is_coordenador_restrito(request.user) and not Aluno.objects.filter(
            matricula=parsed_data.get('matricula_aluno'),
            curso__areaId__coordenador=perfil_coordenador(request.user),
        ).exists():
            raise serializers.ValidationError({"matricula_aluno": "Aluno não encontrado."})

        # Todo processo nasce "aberto": o status só avança pelo fluxo de avaliação.
        parsed_data['status'] = StatusProcesso.ABERTO
        serializer = ProcessoSerializer(data=parsed_data)
        serializer.is_valid(raise_exception=True)

        aluno = serializer.validated_data['aluno']
        get_aluno_do_coordenador_ou_403(request.user, aluno)

        # A coordenação responsável é sempre a da área do curso do aluno.
        coordenacao = aluno.curso.areaId.coordenador
        secretaria = serializer.validated_data.get('secretaria')
        if secretaria is None:
            secretaria = perfil_secretaria(request.user) if is_secretaria(request.user) else Secretaria.objects.order_by('id').first()
        if secretaria is None:
            return Response(
                {"detail": "Nenhuma secretaria cadastrada para receber o processo."},
                status=status.HTTP_400_BAD_REQUEST
            )

        grupo = request.user.groups.first()
        cargo = grupo.name if grupo else ""
        first_name = request.user.first_name or ""
        last_name = request.user.last_name or ""
        nome_completo = f"{first_name} {last_name}".strip()
        if not nome_completo:
            nome_completo = getattr(request.user, 'nome', '') or ""
        username = getattr(request.user, 'matricula', '') or getattr(request.user, 'username', '') or ""
        criado_por_string = f"{cargo} {nome_completo} ({username})".strip()[:100]

        try:
            serializer.save(criado_por=criado_por_string, coordenacao=coordenacao, secretaria=secretaria)
            auditoria.registrar(request, RegistroAuditoria.Acao.PROCESSO_CRIADO, serializer.instance)
            return Response({"detail": "Processo criado com sucesso"}, status=status.HTTP_201_CREATED)
        except IntegrityError:
            return Response({"detail": "Esse processo já existe"}, status=status.HTTP_409_CONFLICT)

    @extend_schema(
        parameters=[
            OpenApiParameter(name='processo_id', description='ID do processo a ser atualizado', required=True, type=str)
        ],
        request=ProcessoSerializer,
        responses={200: ProcessoSerializer}
    )
    def patch(self, request, *args, **kwargs):
        """
        Atualiza apenas dados cadastrais permitidos de um processo (`PATCH /processo/?processo_id=...`)
        por meio de `ProcessoAtualizacaoSerializer` (`nome_empresa`), impedindo que status, aluno ou
        responsáveis sejam alterados por fora dos fluxos formais de avaliação.

        Recebe:
            request (Request): Query param `processo_id` e corpo JSON parcial com `nome_empresa`.
        Retorna:
            Response: `200` com `{"detail": "updated"}`, `400` se faltar ID/dados inválidos, ou `404` sem acesso.
        """
        if not is_user_staff(request.user):
            raise PermissionDenied("Alunos não podem alterar dados do processo.")
        parsed_data = request.data
        id = request.query_params.get('processo_id', None)
        if id is not None:
            old_data = get_processo_seguro(id, request.user)
            
            serializer = ProcessoAtualizacaoSerializer(old_data, data=parsed_data, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()
            auditoria.registrar(request, RegistroAuditoria.Acao.PROCESSO_ALTERADO, old_data, campos=sorted(serializer.validated_data.keys()))
            return Response({"detail": "updated"}, status=status.HTTP_200_OK)
        else:
            return Response({"detail": "Id não informado"}, status=status.HTTP_400_BAD_REQUEST)

class ProcessoDetailAPIView(APIView):
    permission_classes = [IsAluno | IsCoordenador | IsSecretaria]

    @extend_schema(
        summary="Detalhes do Processo de Estágio",
        description="Retorna informações detalhadas de um processo de estágio pelo ID, incluindo histórico de avaliações, contratos e relatórios.",
        responses={200: ProcessoDetailSerializer}
    )
    def get(self, request, id, *args, **kwargs):
        processo = get_processo_seguro(
            id, request.user,
            select=['aluno', 'secretaria', 'coordenacao'],
            prefetch=[
                'contrato_set__historicoavaliacaocontrato_set__avaliador',
                'relatorio_set__historicoavaliacaorelatorio_set__avaliador',
            ]
        )
        serializer = ProcessoDetailSerializer(processo)
        return Response(serializer.data)

class UploadContrato(APIView):
    permission_classes = [IsSecretaria | IsAluno]
    serializer_class = ContratoSerializer
    
    @extend_schema(
        summary="Upload de Contrato de Estágio",
        description="Permite que alunos enviem contratos de estágio e notifica a secretaria sobre novos envios.",
        request=ContratoSerializer,
        responses={201: ContratoSerializer}
    )
    def post(self, request, *args, **kwargs):
        processo_id = kwargs.get('id')
        processo = get_processo_seguro(processo_id, request.user)
        
        # Validar se o último contrato está reprovado (ou se não existe nenhum)
        ultimo_contrato = Contrato.objects.filter(processoId=processo).order_by('id').last()
        if ultimo_contrato and ultimo_contrato.status != StatusContrato.REPROVADO:
            return Response(
                {"detail": "Você só pode enviar um novo contrato caso o anterior tenha sido reprovado/recusado."},
                status=status.HTTP_400_BAD_REQUEST
            )
            
        serializer = ContratoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        contrato = serializer.save(processoId=processo)
        auditoria.registrar(request, RegistroAuditoria.Acao.CONTRATO_ENVIADO, contrato)
        
        aluno = contrato.processoId.aluno
        from django.conf import settings
        email_secretaria = getattr(settings, 'SECRETARIA_DEFAULT_EMAIL', 'secretaria@ibmec.edu.br') 

        EmailNotificationService.notificar_novo_envio(
            email_destino=email_secretaria,
            nome_aluno=aluno.nome, 
            nome_documento="Contrato de Estágio"
        )

        # Dispara o processamento com IA em background se a feature flag estiver ativa e não for execução de testes
        import sys
        if 'pytest' not in sys.modules and FeatureFlag.objects.is_active("async_contract_ai"):
            from core.tasks import processarContratoComIa
            enfileirar(processarContratoComIa, contrato.id)
        
        return Response(
            {
                "detail": "Contrato enviado com sucesso e secretaria notificada!",
                "data": serializer.data
            }, 
            status=status.HTTP_201_CREATED
        )

class AvaliarContratoAPIView(APIView):
    permission_classes = [IsSecretaria]

    @extend_schema(
        request=HistoricoAvaliacaoContratoSerializer,
        responses={201: HistoricoAvaliacaoContratoSerializer}
    )
    def post(self, request, *args, **kwargs):
        contrato_id = parse_id(request.data.get('contrato_id'), 'contrato_id')

        # Verificar se já existe avaliação manual realizada (auditoria preserva automáticas)
        has_manual = HistoricoAvaliacaoContrato.objects.filter(contrato_id=contrato_id).exclude(
            observacoes__startswith="Reprovação Automática pelo Sistema:"
        ).exclude(
            observacoes__startswith="Validação Automática pelo Sistema:"
        ).exists()
        if has_manual:
            return Response(
                {"detail": "Este contrato já foi avaliado manualmente por um membro da secretaria e não pode ser reavaliado."},
                status=status.HTTP_400_BAD_REQUEST
            )
            
        # Sempre cria uma nova avaliação, ao invés de sobrescrever
        serializer = HistoricoAvaliacaoContratoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # O avaliador é sempre o usuário autenticado (não pode ser forjado no corpo da requisição).
        avaliacao = serializer.save(avaliador=perfil_secretaria(request.user))
        auditoria.registrar(request, RegistroAuditoria.Acao.CONTRATO_AVALIADO, avaliacao.contrato_id, veredito=avaliacao.veredito)
        contrato = avaliacao.contrato_id

        if avaliacao.veredito == Veredito.APROVADO:
            contrato.status = StatusContrato.APROVADO
            processo = contrato.processoId
            processo.status = StatusProcesso.EM_ANDAMENTO
            processo.save()
        elif avaliacao.veredito == Veredito.REPROVADO:
            contrato.status = StatusContrato.REPROVADO
            processo = contrato.processoId
            processo.status = StatusProcesso.REPROVADO
            processo.save()
        
        contrato.save()
        
        aluno = contrato.processoId.aluno

        EmailNotificationService.notificar_avaliacao(
            email_destino=aluno.email,
            nome_aluno=aluno.nome,
            status=avaliacao.veredito,
            observacoes=avaliacao.observacoes
        )

        return Response(
            {"detail":f"Contrato avaliado como {avaliacao.veredito} e aluno notificado!"},
            status=status.HTTP_201_CREATED
        )

class UploadRelatorio(APIView):
    permission_classes = [IsAluno]

    @extend_schema(
        summary="Upload de Relatório de Estágio",
        description="Permite que alunos enviem relatórios de estágio e notifica a coordenação sobre novos envios.", 
        request=RelatorioSerializer,
        responses={201: RelatorioSerializer}
    )
    def post(self, request, *args, **kwargs):
        processo_id = kwargs.get('id')
        processo = get_processo_seguro(processo_id, request.user)
        
        # Validar se o processo está ativo (Em Andamento) - Issue 148
        if processo.status != StatusProcesso.EM_ANDAMENTO:
            return Response(
                {"detail": "Não é permitido enviar relatórios para processos que não estão ativos/em andamento."},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Validar se o último relatório está reprovado (ou se não existe nenhum)
        ultimo_relatorio = Relatorio.objects.filter(processo_id=processo).order_by('id').last()
        if ultimo_relatorio and ultimo_relatorio.status != StatusRelatorio.REPROVADO:
            return Response(
                {"detail": "Você só pode enviar um novo relatório caso o anterior tenha sido reprovado/recusado."},
                status=status.HTTP_400_BAD_REQUEST
            )

        serializer = RelatorioSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        relatorio = serializer.save(processo_id=processo)
        auditoria.registrar(request, RegistroAuditoria.Acao.RELATORIO_ENVIADO, relatorio)
        
        # DIV-05: Verificar se o relatório está fora do prazo (>30 dias após aprovação do contrato)
        from django.utils import timezone
        contrato_aprovado = processo.contrato_set.filter(status=StatusContrato.APROVADO).order_by('-data_upload').first()
        if contrato_aprovado and contrato_aprovado.data_upload:
            dias_desde_aprovacao = (timezone.now().date() - contrato_aprovado.data_upload).days
            if dias_desde_aprovacao > 30:
                relatorio.fora_do_prazo = True
                relatorio.save(update_fields=['fora_do_prazo'])

        aluno = relatorio.processo_id.aluno
        email_coordenacao = "coordenacao@ibmec.edu.br" 
        
        EmailNotificationService.notificar_novo_envio(
            email_destino=email_coordenacao,
            nome_aluno=aluno.nome, 
            nome_documento="Relatório de Estágio"
        )
        import sys
        if 'pytest' not in sys.modules and FeatureFlag.objects.is_active("async_report_ai"):
            from core.tasks import processarRelatorioComIa
            enfileirar(processarRelatorioComIa, relatorio.id)
            
        return Response({"detail": "Relatório enviado e coordenação notificada."}, status=status.HTTP_201_CREATED)

class AvaliarRelatorioAPIView(APIView):
    permission_classes = [IsCoordenador] 

    @extend_schema(
        summary="Avaliação de Relatório de Estágio",
        description="Permite que coordenadores avaliem relatórios de estágio e notifica os alunos sobre a decisão.",
        request=HistoricoAvaliacaoRelatorioSerializer,
        responses={201: HistoricoAvaliacaoRelatorioSerializer}
    )
    def post(self, request, *args, **kwargs):
        serializer = HistoricoAvaliacaoRelatorioSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        relatorio = serializer.validated_data['relatorio_id']
        # Coordenador só avalia relatórios de alunos da sua área.
        get_processo_seguro(relatorio.processo_id_id, request.user)

        # O avaliador é sempre o usuário autenticado (não pode ser forjado no corpo da requisição).
        avaliacao = serializer.save(avaliador=perfil_coordenador(request.user))
        auditoria.registrar(request, RegistroAuditoria.Acao.RELATORIO_AVALIADO, relatorio, veredito=avaliacao.veredito)

        processo = relatorio.processo_id
        if avaliacao.veredito == Veredito.APROVADO:
            relatorio.status = StatusRelatorio.APROVADO
            processo.status = StatusProcesso.CONCLUIDO
            processo.save()
        elif avaliacao.veredito == Veredito.REPROVADO:
            # O processo continua em andamento para o aluno poder reenviar o relatório corrigido.
            relatorio.status = StatusRelatorio.REPROVADO
        relatorio.save()
        
        aluno = relatorio.processo_id.aluno
        
        EmailNotificationService.notificar_avaliacao(
            email_destino=aluno.email,
            nome_aluno=aluno.nome,
            status=avaliacao.veredito, 
            observacoes=avaliacao.observacoes
        )
        
        return Response({"detail": f"Relatório {avaliacao.veredito} e aluno notificado."}, status=status.HTTP_201_CREATED)
    
class ReprovarContratoAPIView(APIView):
    """
    Endpoint para a Secretaria reprovar um contrato de estágio associado a um processo.
    Altera o status do contrato e do processo para REPROVADO mediante justificativa obrigatória.
    """
    permission_classes = [IsSecretaria]

    @extend_schema(
        request=inline_serializer(
            name='ReprovarContratoSerializer',
            fields={
                'justificativa': serializers.CharField(required=True)
            }
        ),
        responses={200: ProcessoSerializer}
    )
    def patch(self, request, id, *args, **kwargs):
        processo = get_processo_seguro(id, request.user)

        justificativa = request.data.get('justificativa')
        if not justificativa or not str(justificativa).strip():
            return Response(
                {"detail": "Campo 'justificativa' é obrigatório para reprovação."},
                status=status.HTTP_400_BAD_REQUEST
            )

        contrato = processo.contrato_set.last()
        if not contrato:
            return Response(
                {"detail": "Nenhum contrato encontrado para este processo."},
                status=status.HTTP_404_NOT_FOUND
            )

        contrato.status = StatusContrato.REPROVADO
        contrato.save()

        processo.status = StatusProcesso.REPROVADO
        processo.save()

        secretaria = perfil_secretaria(request.user)
        HistoricoAvaliacaoContrato.objects.create(
            observacoes=justificativa,
            veredito=Veredito.REPROVADO,
            avaliador=secretaria,
            contrato_id=contrato
        )
        auditoria.registrar(request, RegistroAuditoria.Acao.CONTRATO_AVALIADO, contrato, veredito=Veredito.REPROVADO)

        EmailNotificationService.notificar_avaliacao(
            email_destino=processo.aluno.email,
            nome_aluno=processo.aluno.nome,
            status=Veredito.REPROVADO,
            observacoes=justificativa
        )

        serializer = ProcessoSerializer(processo)
        return Response(serializer.data, status=status.HTTP_200_OK)

class HorariosAPIView(APIView):
    """
    Endpoint para listar todos os horários de turnos e dias cadastrados no sistema.
    Acessível por qualquer usuário autenticado.
    """
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Lista todos os horários disponíveis",
        responses={200: HorariosSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        horarios = Horarios.objects.all()
        serializer = HorariosSerializer(horarios, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

LinkDownloadSerializer = inline_serializer(
    name='LinkDownload',
    fields={
        'url': serializers.CharField(help_text="Link temporário para baixar ou abrir o PDF"),
        'expira_em': serializers.DateTimeField(),
    },
)
PARAMETRO_MODO = OpenApiParameter(
    name='modo',
    description='"inline" abre no navegador (pré-visualização); padrão: baixar.',
    required=False,
    type=str,
)


def _modo_download(request):
    """
    Determina a partir da query string (`?modo=inline`) se o link assinado deve instruir o navegador
    a exibir o PDF na tela (pré-visualização) ou a baixá-lo como arquivo.

    Recebe:
        request (Request): Requisição DRF de download de contrato ou relatório.
    Retorna:
        str: `"inline"` quando `modo=inline`, ou `"attachment"` por padrão.
    """
    return "inline" if request.query_params.get('modo') == 'inline' else "attachment"


class DownloadContratoAPIView(APIView):
    """
    UC-06: fazer_download.
    Devolve um link temporário (padrão 5 min) para o PDF do contrato. Os bytes saem do
    bucket direto para o navegador: o download não ocupa a API.
    Acesso: o aluno dono do processo ou a Secretaria.
    """
    permission_classes = [IsAluno | IsSecretaria]

    @extend_schema(
        summary="Link para baixar o contrato",
        parameters=[PARAMETRO_MODO],
        responses={200: LinkDownloadSerializer},
    )
    def get(self, request, id, *args, **kwargs):
        """
        Valida se o usuário é a Secretaria ou o próprio aluno dono do processo (bloqueando Coordenação
        e terceiros com `404`), registra a operação na auditoria e devolve um link temporário assinado
        para baixar ou pré-visualizar o PDF do contrato direto do bucket.

        Recebe:
            request (Request): Requisição autenticada (opcionalmente com `?modo=inline`).
            id (int | str): ID do registro `Contrato`.
        Retorna:
            Response (200): JSON `{"url": ..., "expira_em": ...}`. Levanta `Http404` se inexistente ou sem permissão.
        """
        if is_coordenador_restrito(request.user):
            raise Http404
        contrato = get_object_or_404(Contrato.objects.select_related('processoId__aluno'), id=parse_id(id, 'id'))
        if not is_user_staff(request.user) and contrato.processoId.aluno_id != request.user.pk:
            raise Http404
        if not contrato.arquivo:
            raise Http404

        link = gerar_link(
            contrato.arquivo, f"contrato-{contrato.id}.pdf", modo=_modo_download(request), request=request
        )
        auditoria.registrar(request, RegistroAuditoria.Acao.CONTRATO_BAIXADO, contrato)
        return Response(link, status=status.HTTP_200_OK)


class DownloadRelatorioAPIView(APIView):
    """
    Link temporário para o PDF do relatório. Acesso: o aluno dono, a Secretaria
    e a Coordenação da área do curso do aluno.
    """
    permission_classes = [IsAluno | IsSecretaria | IsCoordenador]

    @extend_schema(
        summary="Link para baixar o relatório",
        parameters=[PARAMETRO_MODO],
        responses={200: LinkDownloadSerializer},
    )
    def get(self, request, id, *args, **kwargs):
        """
        Verifica se o usuário tem acesso ao processo do relatório (aluno dono, Secretaria ou Coordenação
        da área), grava auditoria de download e devolve um link temporário assinado para o PDF no bucket.

        Recebe:
            request (Request): Requisição autenticada (opcionalmente com `?modo=inline`).
            id (int | str): ID do registro `Relatorio`.
        Retorna:
            Response (200): JSON `{"url": ..., "expira_em": ...}`. Levanta `Http404` se inexistente ou fora do escopo.
        """
        relatorio = get_object_or_404(
            Relatorio.objects.select_related('processo_id__aluno__curso__areaId'), id=parse_id(id, 'id')
        )
        # Mesma regra de acesso do processo (dono, Secretaria ou Coordenação da área).
        get_processo_seguro(relatorio.processo_id_id, request.user)
        if not relatorio.arquivo:
            raise Http404

        link = gerar_link(
            relatorio.arquivo, f"relatorio-{relatorio.id}.pdf", modo=_modo_download(request), request=request
        )
        auditoria.registrar(request, RegistroAuditoria.Acao.RELATORIO_BAIXADO, relatorio)
        return Response(link, status=status.HTTP_200_OK)


class AtualizarContratoAPIView(APIView):
    """
    Endpoint para a Secretaria atualizar dados de um contrato de estágio já enviado.
    Dispara a validação assíncrona do contrato após a alteração.
    """
    permission_classes = [IsSecretaria]

    @extend_schema(
        request=AtualizarContratoSerializer,
        responses={200: AtualizarContratoSerializer}
    )
    def patch(self, request, id, *args, **kwargs):
        processo = get_processo_seguro(id, request.user)
        contrato = processo.contrato_set.last()
        if not contrato:
            return Response({"detail": "Contrato não encontrado."}, status=status.HTTP_404_NOT_FOUND)

        serializer = AtualizarContratoSerializer(contrato, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        auditoria.registrar(request, RegistroAuditoria.Acao.CONTRATO_ALTERADO, contrato, campos=sorted(request.data.keys()))

        from core.tasks import validarContrato
        enfileirar(validarContrato, contrato.id, processo.aluno.id)

        return Response(serializer.data, status=status.HTTP_200_OK)

class AtualizarRelatorioAPIView(APIView):
    """
    Endpoint para o Coordenador atualizar dados de um relatório de estágio já enviado.
    Dispara o processamento com inteligência artificial para avaliar o relatório após a alteração.
    """
    permission_classes = [IsCoordenador]

    @extend_schema(
        request=AtualizarRelatorioSerializer,
        responses={200: AtualizarRelatorioSerializer}
    )
    def patch(self, request, id, *args, **kwargs):
        processo = get_processo_seguro(id, request.user)
        relatorio = processo.relatorio_set.last()
        if not relatorio:
            return Response({"detail": "Relatório não encontrado."}, status=status.HTTP_404_NOT_FOUND)

        serializer = AtualizarRelatorioSerializer(relatorio, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        auditoria.registrar(request, RegistroAuditoria.Acao.RELATORIO_ALTERADO, relatorio, campos=sorted(request.data.keys()))

        if FeatureFlag.objects.is_active("report_evaluation_ai"):
            from core.tasks import avaliarRelatorioComIa
            enfileirar(avaliarRelatorioComIa, relatorio.id)

        return Response(serializer.data, status=status.HTTP_200_OK)

class AlunoGradeAPIView(APIView):
    permission_classes = [IsAluno]

    @extend_schema(
        responses={200: HorariosSerializer(many=True)}
    )
    def get(self, request, *args, **kwargs):
        """
        Retorna a grade horária de aulas do aluno logado.
        """
        aluno = perfil_aluno(request.user)
        
        grade = aluno.grade.all().order_by('id')
        serializer = HorariosSerializer(grade, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @extend_schema(
        request=HorariosSerializer(many=True),
        responses={200: HorariosSerializer(many=True)}
    )
    def patch(self, request, *args, **kwargs):
        """
        Atualiza a grade horária de aulas do aluno logado.
        Recebe uma lista de slots contendo {dia, turno}.
        Exemplo: [{"dia": "segunda", "turno": "manha"}, ...]
        """
        aluno = perfil_aluno(request.user)

        slots = request.data
        if not isinstance(slots, list):
            return Response({"detail": "Os dados devem ser uma lista de horários."}, status=status.HTTP_400_BAD_REQUEST)

        # Validar as escolhas recebidas antes de realizar qualquer alteração
        from core.enums import DiasDaSemana, Turno
        valid_dias = [choice[0] for choice in DiasDaSemana.choices]
        valid_turnos = [choice[0] for choice in Turno.choices]

        horarios_instancias = []
        for slot in slots:
            if not isinstance(slot, dict):
                return Response(
                    {"detail": "Cada horário deve ser um objeto no formato {\"dia\": ..., \"turno\": ...}."},
                    status=status.HTTP_400_BAD_REQUEST
                )
            dia = slot.get('dia')
            turno = slot.get('turno')
            if dia not in valid_dias or turno not in valid_turnos:
                return Response(
                    {"detail": f"Dia '{dia}' ou Turno '{turno}' inválido."},
                    status=status.HTTP_400_BAD_REQUEST
                )
            # Obter o slot correspondente (deve já existir na tabela de Horarios)
            try:
                horario = Horarios.objects.get(dia=dia, turno=turno)
            except Horarios.DoesNotExist:
                return Response(
                    {"detail": f"O horário '{dia}' - '{turno}' não está disponível no sistema."},
                    status=status.HTTP_400_BAD_REQUEST
                )
            horarios_instancias.append(horario)


        # Atualiza a relação no M2M
        aluno.grade.set(horarios_instancias)
        aluno.save()

        # Notificar a secretaria por email utilizando a configuração do settings
        from django.conf import settings
        from core.services.email_service import EmailNotificationService
        from core.enums import DiasDaSemana, Turno
        dias_map = dict(DiasDaSemana.choices)
        turnos_map = dict(Turno.choices)

        grade_slots_formatted = [
            {
                'dia': dias_map.get(h.dia, h.dia),
                'turno': turnos_map.get(h.turno, h.turno)
            }
            for h in horarios_instancias
        ]

        dest_email = getattr(settings, 'SECRETARIA_DEFAULT_EMAIL', 'secretaria@ibmec.edu.br')

        EmailNotificationService.notificar_grade_atualizada(
            email_destino=dest_email,
            nome_aluno=aluno.nome,
            matricula_aluno=aluno.matricula,
            grade_slots=grade_slots_formatted
        )

        serializer = HorariosSerializer(aluno.grade.all().order_by('id'), many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

class MeuHistoricoAPIView(APIView):
    """
    Endpoint de auditoria pessoal: retorna todos os documentos
    que o Coordenador ou Secretária logado avaliou (aprovações e reprovações).
    Query Params opcionais: ?tipo=contrato|relatorio&veredito=aprovado|reprovado
    """
    permission_classes = [IsSecretaria | IsCoordenador]

    @extend_schema(
        summary="Meu Histórico de Avaliações",
        description="Retorna a lista unificada de avaliações realizadas pelo usuário logado.",
        parameters=[
            OpenApiParameter(name='tipo', description='Filtrar por tipo: contrato ou relatorio', required=False, type=str),
            OpenApiParameter(name='veredito', description='Filtrar por veredito: aprovado ou reprovado', required=False, type=str),
        ],
        responses={200: inline_serializer(
            name='MeuHistoricoResponse',
            fields={
                'id_historico': serializers.IntegerField(),
                'tipo_documento': serializers.CharField(),
                'documento_id': serializers.IntegerField(),
                'nome_aluno': serializers.CharField(),
                'nome_empresa': serializers.CharField(),
                'data_avaliacao': serializers.DateTimeField(),
                'veredito': serializers.CharField(),
                'observacoes': serializers.CharField(),
                'justificativa': serializers.CharField(),
            },
            many=True,
        )},
    )
    def get(self, request, *args, **kwargs):
        from .models import HistoricoAvaliacaoContrato, HistoricoAvaliacaoRelatorio
        from .serializers import MeuHistoricoSerializer

        tipo_filtro = request.query_params.get('tipo', None)
        veredito_filtro = request.query_params.get('veredito', None)

        resultados = []

        # Buscar avaliações de Contratos (feitas por Secretaria)
        if tipo_filtro is None or tipo_filtro == 'contrato':
            if is_secretaria(request.user):
                secretaria = perfil_secretaria(request.user)
                qs_contratos = HistoricoAvaliacaoContrato.objects.filter(
                    avaliador=secretaria
                ).select_related('contrato_id__processoId__aluno')

                if veredito_filtro:
                    qs_contratos = qs_contratos.filter(veredito=veredito_filtro)

                for h in qs_contratos:
                    contrato = h.contrato_id
                    processo = contrato.processoId
                    resultados.append({
                        'id_historico': h.id,
                        'tipo_documento': 'Contrato',
                        'documento_id': contrato.id,
                        'nome_aluno': processo.aluno.nome,
                        'nome_empresa': processo.nome_empresa,
                        'data_avaliacao': h.data_avaliacao,
                        'veredito': h.veredito,
                        'observacoes': h.observacoes,
                        'justificativa': h.justificativa or '',
                    })

        # Buscar avaliações de Relatórios (feitas por Coordenador)
        if tipo_filtro is None or tipo_filtro == 'relatorio':
            if hasattr(request.user, 'coordenador'):
                coordenador = perfil_coordenador(request.user)
                qs_relatorios = HistoricoAvaliacaoRelatorio.objects.filter(
                    avaliador=coordenador
                ).select_related('relatorio_id__processo_id__aluno')

                if veredito_filtro:
                    qs_relatorios = qs_relatorios.filter(veredito=veredito_filtro)

                for h in qs_relatorios:
                    relatorio = h.relatorio_id
                    processo = relatorio.processo_id
                    resultados.append({
                        'id_historico': h.id,
                        'tipo_documento': 'Relatório',
                        'documento_id': relatorio.id,
                        'nome_aluno': processo.aluno.nome,
                        'nome_empresa': processo.nome_empresa,
                        'data_avaliacao': h.data_avaliacao,
                        'veredito': h.veredito,
                        'observacoes': h.observacoes,
                        'justificativa': h.justificativa or '',
                    })

        # Ordenar por data mais recente primeiro
        resultados.sort(key=lambda x: x['data_avaliacao'], reverse=True)

        serializer = MeuHistoricoSerializer(resultados, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

