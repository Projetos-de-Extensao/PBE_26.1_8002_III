from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from django.contrib.auth.hashers import make_password
from .models import *
from .enums import *
from .services.validacao_arquivos import validar_pdf_e_tamanho_seguro


def _evento_avaliacao_contrato(historico):
    if historico.observacoes.startswith("Validação Automática pelo Sistema:"):
        return "Contrato validado automaticamente (aguardando a Secretaria)"
    if historico.veredito == Veredito.APROVADO:
        return "Contrato aprovado"
    return f"Contrato reprovado: {historico.justificativa or 'sem justificativa'}"


class NestedHistoricoContratoSerializer(serializers.ModelSerializer):
    avaliador_nome = serializers.CharField(source='avaliador.nome', read_only=True)

    class Meta:
        model = HistoricoAvaliacaoContrato
        fields = ['id', 'observacoes', 'data_avaliacao', 'veredito', 'avaliador_nome', 'justificativa']


class NestedHistoricoRelatorioSerializer(serializers.ModelSerializer):
    avaliador_nome = serializers.CharField(source='avaliador.nome', read_only=True)

    class Meta:
        model = HistoricoAvaliacaoRelatorio
        fields = ['id', 'observacoes', 'data_avaliacao', 'veredito', 'avaliador_nome', 'justificativa']


class NestedContratoSerializer(serializers.ModelSerializer):
    historico = NestedHistoricoContratoSerializer(
        source='historicoavaliacaocontrato_set', many=True, read_only=True
    )

    class Meta:
        model = Contrato
        fields = [
            'id', 'nome_empresa', 'cnpj_empresa', 'data_upload', 'data_inicio', 'data_termino',
            'status', 'conflito_grade', 'apolice_seguro', 'plano_atividade',
            'assinatura_aluno', 'assinatura_empresa', 'assinatura_faculdade', 'historico'
        ]


class NestedRelatorioSerializer(serializers.ModelSerializer):
    historico = NestedHistoricoRelatorioSerializer(
        source='historicoavaliacaorelatorio_set', many=True, read_only=True
    )

    class Meta:
        model = Relatorio
        fields = ['id', 'data_upload', 'status', 'fora_do_prazo', 'titulo', 'corpo', 'historico']

class EventoHistoricoSerializer(serializers.Serializer):
    data = serializers.CharField()
    evento = serializers.CharField()


class NestedProcessoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Processo
        fields = ["id", "nome_empresa", "status"]

class NestedAlunoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Aluno
        fields = ["nome", "matricula"]

# A matrícula da equipe é o login dela: não aparece para quem só consulta o processo.
class NestedCoordenacaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Coordenador
        fields = ["nome", "area", "unidade"]

class NestedSecretariaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Secretaria
        fields = ["nome", "unidade"]

class AlunoSerializer(serializers.ModelSerializer):
    """
    Serializer responsável pela leitura e escrita de dados de Alunos.
    Transforma senhas em hash (make_password) e garante que o campo 'senha'
    nunca seja retornado nas respostas (write_only=True).
    Sincroniza automaticamente a criação/edição do Aluno com o model `User` nativo do Django
    para manter a compatibilidade com a autenticação JWT.
    """
    senha = serializers.CharField(write_only=True, required=False)
    processos = NestedProcessoSerializer(source="aluno", many=True, read_only=True)
    curso_nome = serializers.CharField(source='curso.nome', read_only=True)

    class Meta:
        model = Aluno
        fields = ['nome', 'email', 'matricula', 'senha', 'cpf', 'is_ativo', 'unidade', 'periodo', 'curso', 'curso_nome', 'processos', 'aceite_lgpd']
        read_only_fields = ['id']
        extra_kwargs = {
            'senha': {'write_only': True},
            # UC-04: Mensagem customizada para unicidade
            'matricula': {'error_messages': {'unique': "A matrícula ou CPF informados já estão em uso por outro aluno."}},
            'cpf': {'error_messages': {'unique': "A matrícula ou CPF informados já estão em uso por outro aluno."}}
        }

    def to_representation(self, instance):
        """
        Converte a instância de `Aluno` em dicionário de saída da API, mascarando os dígitos das pontas
        do CPF para proteger o dado pessoal nas listagens e consultas.

        Recebe:
            instance (Aluno): Objeto do aluno recuperado do banco.
        Retorna:
            dict: Dados serializados do aluno com o campo `cpf` mascarado (`***.456.789-**`).
        """
        data = super().to_representation(instance)
        if data.get('cpf'):
            data['cpf'] = mascarar_cpf(data['cpf'])
        return data

    def validate(self, attrs):
        if self.instance is None and not attrs.get('senha'):
            raise serializers.ValidationError({"senha": "A senha é obrigatória no cadastro do aluno."})
        return attrs

    def create(self, validated_data):
        validated_data['password'] = make_password(validated_data.pop('senha'))
        validated_data['nome'] = validated_data['nome'].strip().title()
        aluno = Aluno.objects.create(**validated_data)
        return aluno

    def update(self, instance, validated_data):
        if 'senha' in validated_data:
            instance.password = make_password(validated_data.pop('senha'))
        if 'nome' in validated_data:
            validated_data['nome'] = validated_data['nome'].strip().title()
        for campo, valor in validated_data.items():
            setattr(instance, campo, valor)
        instance.save()
        return instance

class AlunoAtualizacaoSerializer(AlunoSerializer):
    """
    PATCH /aluno/. Senha só muda pelo fluxo de redefinição (com a política de senha) e o
    aceite da LGPD só pode ser dado pelo próprio titular. A Coordenação não altera CPF.
    """
    senha = None

    class Meta(AlunoSerializer.Meta):
        fields = ['nome', 'email', 'cpf', 'is_ativo', 'unidade', 'periodo', 'curso', 'curso_nome', 'processos']

    def __init__(self, *args, pode_alterar_cpf=True, **kwargs):
        """
        Configura o serializer usado no `PATCH /aluno/`, bloqueando edição de senha/matrícula/LGPD e
        tornando o `cpf` somente leitura quando o autor da requisição é da Coordenação.

        Recebe:
            *args, **kwargs: Argumentos padrão de `ModelSerializer`.
            pode_alterar_cpf (bool): `True` para Secretaria; `False` para Coordenação restrita.
        Retorna:
            None.
        """
        super().__init__(*args, **kwargs)
        if not pode_alterar_cpf:
            self.fields['cpf'].read_only = True


def mascarar_cpf(cpf: str) -> str:
    """
    Oculta os três primeiros dígitos e os dois dígitos verificadores do CPF para exibição segura
    nas respostas JSON da API e no Django Admin (`123.456.789-09` -> `***.456.789-**`).

    Recebe:
        cpf (str): CPF com ou sem pontuação.
    Retorna:
        str: CPF parcialmente mascarado, ou `'***'` caso o valor não possua 11 dígitos numéricos.
    """
    digitos = ''.join(c for c in str(cpf) if c.isdigit())
    if len(digitos) != 11:
        return '***'
    return f"***.{digitos[3:6]}.{digitos[6:9]}-**"


class ProcessoSerializer(serializers.ModelSerializer):
    matricula_aluno = serializers.SlugRelatedField(slug_field='matricula', queryset=Aluno.objects.all(), source='aluno', required=False)
    # Matrículas da equipe são login: aceitas na escrita, nunca devolvidas.
    matricula_secretaria = serializers.SlugRelatedField(slug_field='matricula', queryset=Secretaria.objects.all(), source='secretaria', required=False, write_only=True)
    matricula_coordenacao = serializers.SlugRelatedField(slug_field='matricula', queryset=Coordenador.objects.all(), source='coordenacao', required=False, write_only=True)

    aluno_id = serializers.CharField(source='aluno.id', read_only=True)
    aluno_nome = serializers.CharField(source='aluno.nome', read_only=True)
    secretaria_nome = serializers.CharField(source='secretaria.nome', read_only=True)
    coordenacao_nome = serializers.CharField(source='coordenacao.nome', read_only=True)
    matricula = serializers.CharField(source='aluno.matricula', read_only=True)
    curso = serializers.CharField(source='aluno.curso.nome', read_only=True)
    empresa = serializers.CharField(source='nome_empresa', read_only=True)
    criado_em = serializers.SerializerMethodField()
    contrato = serializers.SerializerMethodField()
    relatorios = NestedRelatorioSerializer(source='relatorio_set', many=True, read_only=True)
    historico = serializers.SerializerMethodField()

    class Meta:
        model = Processo
        fields = [
            "id", "nome_empresa", "empresa", "status", "matricula_aluno",
            "matricula_secretaria", "matricula_coordenacao", "aluno_id",
            "aluno_nome", "secretaria_nome", "coordenacao_nome", "matricula", "curso", "criado_em", "contrato",
            "relatorios", "historico"
        ]
        read_only_fields = ["id", "criado_em"]

    def get_criado_em(self, obj) -> str:
        if obj.data_criacao:
            return obj.data_criacao.strftime("%Y-%m-%d")
        return ""

    @extend_schema_field(NestedContratoSerializer(allow_null=True))
    def get_contrato(self, obj):
        # Usa a lista já carregada (prefetch) em vez de uma query extra por processo.
        contratos = sorted(obj.contrato_set.all(), key=lambda c: c.id)
        c = contratos[-1] if contratos else None
        if c:
            return NestedContratoSerializer(c).data
        return None

    @extend_schema_field(EventoHistoricoSerializer(many=True))
    def get_historico(self, obj):
        eventos = []
        if obj.data_criacao:
            eventos.append({"data": obj.data_criacao.strftime("%Y-%m-%d"), "evento": "Processo iniciado"})

        for c in obj.contrato_set.all():
            if c.data_upload:
                eventos.append({"data": c.data_upload.strftime("%Y-%m-%d"), "evento": "Contrato enviado para análise"})
            for h in c.historicoavaliacaocontrato_set.all():
                evento_nome = _evento_avaliacao_contrato(h)
                if h.data_avaliacao:
                    eventos.append({"data": h.data_avaliacao.strftime("%Y-%m-%d"), "evento": evento_nome})

        for r in obj.relatorio_set.all():
            if r.data_upload:
                eventos.append({"data": r.data_upload.strftime("%Y-%m-%d"), "evento": f"Relatório '{r.titulo or 'Sem Título'}' enviado"})
            for h in r.historicoavaliacaorelatorio_set.all():
                evento_nome = f"Relatório avaliado: {h.veredito} — {h.justificativa}" if h.justificativa else f"Relatório avaliado: {h.veredito}"
                if h.data_avaliacao:
                    eventos.append({"data": h.data_avaliacao.strftime("%Y-%m-%d"), "evento": evento_nome})

        eventos.sort(key=lambda x: x["data"])
        return eventos

    def validate(self, attrs):
        aluno = attrs.get('aluno') or (self.instance.aluno if self.instance else None)
        status_atual = attrs.get('status') or (self.instance.status if self.instance else None)
        if status_atual == StatusProcesso.ABERTO:
            query = Processo.objects.filter(aluno=aluno, status=StatusProcesso.ABERTO)
            if self.instance:
                query = query.exclude(id=self.instance.id)
            if query.exists():
                raise serializers.ValidationError({"status": "O aluno já tem processos em aberto"})
        return attrs

    def create(self, validated_data):
        return Processo.objects.create(**validated_data)

class ProcessoDetailSerializer(serializers.ModelSerializer):
    aluno = NestedAlunoSerializer(read_only=True)
    secretaria = NestedSecretariaSerializer(read_only=True)
    coordenacao = NestedCoordenacaoSerializer(read_only=True)
    contrato = NestedContratoSerializer(source='contrato_set', many=True, read_only=True)
    relatorio = NestedRelatorioSerializer(source='relatorio_set', many=True, read_only=True)
    historico = serializers.SerializerMethodField()

    class Meta:
        model = Processo
        fields = ["id", "nome_empresa", "status", "aluno", "secretaria", "coordenacao", "contrato", "relatorio", "historico"]

    @extend_schema_field(EventoHistoricoSerializer(many=True))
    def get_historico(self, obj):
        eventos = []
        if obj.data_criacao:
            eventos.append({"data": obj.data_criacao.strftime("%Y-%m-%d"), "evento": "Processo iniciado"})

        for c in obj.contrato_set.all():
            if c.data_upload:
                eventos.append({"data": c.data_upload.strftime("%Y-%m-%d"), "evento": "Contrato enviado para análise"})
            for h in c.historicoavaliacaocontrato_set.all():
                evento_nome = _evento_avaliacao_contrato(h)
                if h.data_avaliacao:
                    eventos.append({"data": h.data_avaliacao.strftime("%Y-%m-%d"), "evento": evento_nome})

        for r in obj.relatorio_set.all():
            if r.data_upload:
                eventos.append({"data": r.data_upload.strftime("%Y-%m-%d"), "evento": f"Relatório '{r.titulo or 'Sem Título'}' enviado"})
            for h in r.historicoavaliacaorelatorio_set.all():
                evento_nome = f"Relatório avaliado: {h.veredito} — {h.justificativa}" if h.justificativa else f"Relatório avaliado: {h.veredito}"
                if h.data_avaliacao:
                    eventos.append({"data": h.data_avaliacao.strftime("%Y-%m-%d"), "evento": evento_nome})

        eventos.sort(key=lambda x: x["data"])
        return eventos

class ContratoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contrato
        fields = [
            "id", "arquivo", 'status', 'conflito_grade'
        ]
        # O arquivo só sai por link temporário e auditado (/contrato/<id>/download/).
        extra_kwargs = {'arquivo': {'write_only': True}}
        read_only_fields = ["id", "status", "data_upload", "cnpj_empresa", "nome_empresa",
            "data_inicio", "data_termino", "apolice_seguro", "plano_atividade",
            "assinatura_aluno", "assinatura_empresa", "assinatura_faculdade",
            "processoId", "conflito_grade"]

    def create(self, validated_data):
        return Contrato.objects.create(**validated_data)

class RelatorioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Relatorio
        fields = [
            'processo_id', 'arquivo', 'data_upload',
            'status', 'fora_do_prazo'
        ]
        read_only_fields = ['id', 'data_upload', 'processo_id', 'status', 'fora_do_prazo']
        # O arquivo só sai por link temporário e auditado (/relatorio/<id>/download/).
        extra_kwargs = {'arquivo': {'required': True, 'allow_null': False, 'write_only': True}}

    def validate_arquivo(self, arquivo):
        try:
            validar_pdf_e_tamanho_seguro(arquivo)
        except DjangoValidationError as erro:
            raise serializers.ValidationError(erro.messages)
        return arquivo

    def create(self, validated_data):
        validated_data['status'] = StatusRelatorio.AGUARDANDO_VALIDACAO
        return Relatorio.objects.create(**validated_data)

class AtualizarContratoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contrato
        fields = [
            'cnpj_empresa', 'nome_empresa', 'data_inicio', 'data_termino',
            'apolice_seguro', 'plano_atividade', 'assinatura_aluno',
            'assinatura_empresa', 'assinatura_faculdade'
        ]

class AtualizarRelatorioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Relatorio
        fields = ['titulo', 'corpo']

class HistoricoAvaliacaoRelatorioSerializer(serializers.ModelSerializer):
    justificativa = serializers.CharField(required=False, allow_blank=True, default="")
    observacoes = serializers.CharField(required=False, allow_blank=True, default="")

    class Meta:
        model = HistoricoAvaliacaoRelatorio
        fields = ['observacoes', 'data_avaliacao', 'veredito', 'avaliador', 'relatorio_id', 'justificativa']
        # O avaliador é definido pela view a partir do usuário autenticado.
        read_only_fields = ['id', 'data_avaliacao', 'avaliador']

    def to_internal_value(self, data):
        if 'veredito' in data and isinstance(data['veredito'], str):
            data = data.copy()
            data['veredito'] = data['veredito'].lower()
        return super().to_internal_value(data)

    def validate(self, attrs):
        """
        Garante as regras de auditoria: se o coordenador decidir por 'REPROVADO',
        é estritamente necessário fornecer a justificativa para dar transparência ao aluno.
        """
        veredito = attrs.get('veredito')
        justificativa = attrs.get('justificativa', '')
        if veredito == Veredito.REPROVADO:
            if not justificativa or not str(justificativa).strip():
                raise serializers.ValidationError(
                    {"justificativa": "A justificativa é obrigatória em caso de reprovação."}
                )
        return attrs

class HistoricoAvaliacaoContratoSerializer(serializers.ModelSerializer):
    justificativa = serializers.CharField(required=False, allow_blank=True, default="")
    observacoes = serializers.CharField(required=False, allow_blank=True, default="")

    class Meta:
        model = HistoricoAvaliacaoContrato
        fields = ['observacoes', 'data_avaliacao', 'veredito', 'avaliador', 'contrato_id', 'justificativa']
        # O avaliador é definido pela view a partir do usuário autenticado.
        read_only_fields = ['id', 'data_avaliacao', 'avaliador']

    def to_internal_value(self, data):
        if 'veredito' in data and isinstance(data['veredito'], str):
            data = data.copy()
            data['veredito'] = data['veredito'].lower()
        return super().to_internal_value(data)

    def validate(self, attrs):
        """
        Validações de auditoria de Contrato:
        1. Reprovações exigem justificativa.
        2. Aprovações são vetadas se a duração for maior que 24 meses (para não-PCD),
           atendendo à Lei do Estágio.
        """
        veredito = attrs.get('veredito')
        justificativa = attrs.get('justificativa', '')
        contrato = attrs.get('contrato_id')

        # Validar justificativa obrigatória se veredito for REPROVADO (Issue 168)
        if veredito == Veredito.REPROVADO:
            if not justificativa or not str(justificativa).strip():
                raise serializers.ValidationError(
                    {"justificativa": "A justificativa é obrigatória em caso de reprovação."}
                )

        # Validar duração contratual superior a 24 meses (Issue 174)
        if veredito == Veredito.APROVADO and contrato:
            aluno = contrato.processoId.aluno
            if contrato.data_inicio and contrato.data_termino:
                from dateutil.relativedelta import relativedelta
                limite_fim = contrato.data_inicio + relativedelta(months=24)
                if contrato.data_termino > limite_fim and not getattr(aluno, 'is_pcd', False):
                    raise serializers.ValidationError(
                        {"veredito": "O contrato não pode ser aprovado pois a vigência supera 24 meses para alunos não-PCD."}
                    )
        return attrs

class HorariosSerializer(serializers.ModelSerializer):
    class Meta:
        model = Horarios
        fields = ['id', 'dia', 'turno']


class MeuHistoricoSerializer(serializers.Serializer):
    """
    Serializer de leitura para o endpoint /meu-historico/.
    Unifica registros de HistoricoAvaliacaoContrato e HistoricoAvaliacaoRelatorio
    num formato plano para exibição em timeline.
    """
    id_historico = serializers.IntegerField()
    tipo_documento = serializers.CharField()
    documento_id = serializers.IntegerField()
    nome_aluno = serializers.CharField()
    nome_empresa = serializers.CharField()
    data_avaliacao = serializers.DateTimeField()
    veredito = serializers.CharField()
    observacoes = serializers.CharField()
    justificativa = serializers.CharField(allow_blank=True)



class ProcessoAtualizacaoSerializer(serializers.ModelSerializer):
    """
    PATCH /processo/: só dados cadastrais. Status, aluno e responsáveis mudam apenas pelos
    fluxos de avaliação, para que ninguém conclua ou transfira um processo por fora deles.
    """
    class Meta:
        model = Processo
        fields = ['nome_empresa']
