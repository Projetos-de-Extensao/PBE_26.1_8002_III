from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from django.contrib.auth.hashers import make_password
from .models import *
from .enums import *
from .observability import MENSAGEM_ERRO_VALIDACAO, registrar_erro_validacao, sanitizar_para_log
from .validators import validar_chave_extra_segura, validar_texto_puro_seguro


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
        fields = ['id', 'nota', 'observacoes', 'data_avaliacao', 'veredito', 'avaliador_nome', 'justificativa']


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
        fields = ['id', 'data_upload', 'status', 'fora_do_prazo', 'form', 'historico']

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

class NestedCoordenacaoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Coordenador
        fields = ["nome", "matricula", "area", "unidade"]

class NestedSecretariaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Secretaria
        fields = ["nome", "matricula", "unidade"]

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
        data = super().to_representation(instance)
        if 'cpf' in data and data['cpf']:
            cpf_original = data['cpf']
            if len(cpf_original) >= 11:
                data['cpf'] = f"***.***.{cpf_original[-5:]}"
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

class ProcessoSerializer(serializers.ModelSerializer):
    matricula_aluno = serializers.SlugRelatedField(slug_field='matricula', queryset=Aluno.objects.all(), source='aluno', required=False)
    matricula_secretaria = serializers.SlugRelatedField(slug_field='matricula', queryset=Secretaria.objects.all(), source='secretaria', required=False)
    matricula_coordenacao = serializers.SlugRelatedField(slug_field='matricula', queryset=Coordenador.objects.all(), source='coordenacao', required=False)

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
                eventos.append({"data": r.data_upload.strftime("%Y-%m-%d"), "evento": "Relatório de estágio enviado"})
            for h in r.historicoavaliacaorelatorio_set.all():
                nota_str = f" (nota {h.nota})" if getattr(h, "nota", None) is not None else ""
                evento_nome = (
                    f"Relatório avaliado: {h.veredito}{nota_str} — {h.justificativa}"
                    if h.justificativa
                    else f"Relatório avaliado: {h.veredito}{nota_str}"
                )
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
                eventos.append({"data": r.data_upload.strftime("%Y-%m-%d"), "evento": "Relatório de estágio enviado"})
            for h in r.historicoavaliacaorelatorio_set.all():
                nota_str = f" (nota {h.nota})" if getattr(h, "nota", None) is not None else ""
                evento_nome = (
                    f"Relatório avaliado: {h.veredito}{nota_str} — {h.justificativa}"
                    if h.justificativa
                    else f"Relatório avaliado: {h.veredito}{nota_str}"
                )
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
        read_only_fields = ["id", "status", "data_upload", "cnpj_empresa", "nome_empresa",
            "data_inicio", "data_termino", "apolice_seguro", "plano_atividade",
            "assinatura_aluno", "assinatura_empresa", "assinatura_faculdade",
            "processoId", "conflito_grade"]

    def create(self, validated_data):
        return Contrato.objects.create(**validated_data)

@extend_schema_field({"oneOf": [{"type": "string"}, {"type": "boolean"}]})
class TextoOuBooleanoSeguroField(serializers.Field):
    """
    Aceita exclusivamente `bool` (checkbox/radio booleano) ou `str` validada contra XSS/scripts.
    Não faz coerção automática de números, listas ou objetos e não expõe detalhes internos ao cliente.
    """
    def to_internal_value(self, data):
        request = self.context.get("request") if hasattr(self, "context") else None
        nome_campo = f"form.{self.field_name}" if self.field_name else "form"

        if type(data) is bool:
            return data
        if type(data) is str:
            try:
                return validar_texto_puro_seguro(data)
            except DjangoValidationError as erro:
                codigo = erro.code or "valor_invalido"
                registrar_erro_validacao(
                    campo=nome_campo,
                    codigo=codigo,
                    detalhe=f"Texto rejeitado (tamanho={len(data)})",
                    request=request,
                )
                raise serializers.ValidationError(MENSAGEM_ERRO_VALIDACAO, code=codigo)

        registrar_erro_validacao(
            campo=nome_campo,
            codigo="tipo_invalido",
            detalhe=f"Tipo não permitido: {type(data).__name__}",
            request=request,
        )
        raise serializers.ValidationError(MENSAGEM_ERRO_VALIDACAO, code="tipo_invalido")

    def to_representation(self, value):
        return value


@extend_schema_field({"type": "object", "additionalProperties": {"type": "string"}})
class ExtrasTextoSeguroField(serializers.Field):
    """
    Valida o dicionário `extras` dentro de `form`.
    Garante tipagem estrita `dict[str, str]`, limite de campos e proteção anti-XSS/script injection
    tanto nas chaves quanto nos valores. Registra falhas em log interno sem refletir chaves ou regras.
    """
    MAX_CAMPOS_EXTRAS = 20

    def to_internal_value(self, data):
        request = self.context.get("request") if hasattr(self, "context") else None

        if type(data) is not dict:
            registrar_erro_validacao(
                campo="form.extras",
                codigo="tipo_invalido",
                detalhe=f"Tipo recebido para extras: {type(data).__name__}",
                request=request,
            )
            raise serializers.ValidationError(MENSAGEM_ERRO_VALIDACAO, code="tipo_invalido")

        if len(data) > self.MAX_CAMPOS_EXTRAS:
            registrar_erro_validacao(
                campo="form.extras",
                codigo="limite_campos_excedido",
                detalhe=f"Quantidade de campos extras excedeu o limite ({len(data)} > {self.MAX_CAMPOS_EXTRAS})",
                request=request,
            )
            raise serializers.ValidationError(MENSAGEM_ERRO_VALIDACAO, code="limite_campos_excedido")

        validado = {}
        codigos_erro = []
        for chave, valor in data.items():
            try:
                chave_limpa = validar_chave_extra_segura(chave)
            except DjangoValidationError as erro:
                codigo = erro.code or "chave_extra_invalida"
                registrar_erro_validacao(
                    campo="form.extras",
                    codigo=codigo,
                    detalhe=f"Chave extra rejeitada: '{sanitizar_para_log(chave, 64)}'",
                    request=request,
                )
                codigos_erro.append(codigo)
                continue

            if type(valor) is not str:
                registrar_erro_validacao(
                    campo=f"form.extras.{chave_limpa}",
                    codigo="tipo_invalido",
                    detalhe=f"Tipo não permitido em campo extra: {type(valor).__name__}",
                    request=request,
                )
                codigos_erro.append("tipo_invalido")
                continue

            try:
                validado[chave_limpa] = validar_texto_puro_seguro(valor)
            except DjangoValidationError as erro:
                codigo = erro.code or "valor_invalido"
                registrar_erro_validacao(
                    campo=f"form.extras.{chave_limpa}",
                    codigo=codigo,
                    detalhe=f"Valor extra rejeitado (tamanho={len(valor)})",
                    request=request,
                )
                codigos_erro.append(codigo)

        if codigos_erro:
            raise serializers.ValidationError(MENSAGEM_ERRO_VALIDACAO, code=codigos_erro[0])

        return validado

    def to_representation(self, value):
        return value


class FormRelatorioSerializer(serializers.Serializer):
    CAMPOS_PERMITIDOS = frozenset({
        "atividades",
        "percepcao_evolucao",
        "qualidade_orientacao",
        "bolsa",
        "extras",
    })

    atividades = TextoOuBooleanoSeguroField(required=True)
    percepcao_evolucao = TextoOuBooleanoSeguroField(required=True)
    qualidade_orientacao = TextoOuBooleanoSeguroField(required=True)
    bolsa = TextoOuBooleanoSeguroField(required=True)
    extras = ExtrasTextoSeguroField(required=False, default=dict)

    def to_internal_value(self, data):
        request = self.context.get("request") if hasattr(self, "context") else None

        if type(data) is not dict:
            registrar_erro_validacao(
                campo="form",
                codigo="tipo_invalido",
                detalhe=f"Tipo recebido para form: {type(data).__name__}",
                request=request,
            )
            raise serializers.ValidationError(MENSAGEM_ERRO_VALIDACAO, code="tipo_invalido")

        chaves_desconhecidas = set(data.keys()) - self.CAMPOS_PERMITIDOS
        if chaves_desconhecidas:
            amostra = [sanitizar_para_log(c, 32) for c in sorted(chaves_desconhecidas, key=str)[:10]]
            registrar_erro_validacao(
                campo="form",
                codigo="campos_nao_permitidos",
                detalhe=f"Campos desconhecidos enviados na raiz de form: {amostra}",
                request=request,
            )
            raise serializers.ValidationError(MENSAGEM_ERRO_VALIDACAO, code="campos_nao_permitidos")

        return super().to_internal_value(data)


class RelatorioSerializer(serializers.ModelSerializer):
    form = FormRelatorioSerializer(required=True)

    class Meta:
        model = Relatorio
        fields = [
            'id', 'processo_id', 'form', 'data_upload',
            'status', 'fora_do_prazo'
        ]
        read_only_fields = ['id', 'data_upload', 'processo_id', 'status', 'fora_do_prazo']

    def create(self, validated_data):
        from django.utils import timezone
        validated_data['status'] = StatusRelatorio.AGUARDANDO_VALIDACAO
        validated_data.setdefault('data_upload', timezone.localdate())
        return Relatorio.objects.create(**validated_data)

class AtualizarContratoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Contrato
        fields = [
            'cnpj_empresa', 'nome_empresa', 'data_inicio', 'data_termino',
            'apolice_seguro', 'plano_atividade', 'assinatura_aluno',
            'assinatura_empresa', 'assinatura_faculdade'
        ]

class HistoricoAvaliacaoRelatorioSerializer(serializers.ModelSerializer):
    nota = serializers.IntegerField(
        min_value=1,
        max_value=10,
        required=True,
    )
    justificativa = serializers.CharField(required=False, allow_blank=True, default="")
    observacoes = serializers.CharField(required=False, allow_blank=True, default="")

    class Meta:
        model = HistoricoAvaliacaoRelatorio
        fields = ['observacoes', 'data_avaliacao', 'veredito', 'nota', 'avaliador', 'relatorio_id', 'justificativa']
        # O avaliador é definido pela view a partir do usuário autenticado.
        read_only_fields = ['id', 'data_avaliacao', 'avaliador']

    def to_internal_value(self, data):
        if 'veredito' in data and isinstance(data['veredito'], str):
            data = data.copy()
            data['veredito'] = data['veredito'].lower()
        return super().to_internal_value(data)

    def validate(self, attrs):
        """
        Regras de avaliação do Relatório pelo Coordenador:
        1. Relatórios já avaliados (aprovados/reprovados) não podem ser reavaliados.
        2. Nota inteira de 1 a 10 sem definir automaticamente o veredito.
        3. Em caso de 'REPROVADO', a nota deve ser menor que 5 e a justificativa é obrigatória.
        """
        request = self.context.get("request") if hasattr(self, "context") else None
        relatorio = attrs.get('relatorio_id')
        if relatorio and relatorio.status in (StatusRelatorio.APROVADO, StatusRelatorio.REPROVADO):
            registrar_erro_validacao(
                campo="relatorio_id",
                codigo="relatorio_ja_avaliado",
                detalhe=f"Tentativa de reavaliar relatório id={relatorio.id} (status={relatorio.status})",
                request=request,
            )
            raise serializers.ValidationError(MENSAGEM_ERRO_VALIDACAO, code="relatorio_ja_avaliado")

        veredito = attrs.get('veredito')
        nota = attrs.get('nota')
        justificativa = attrs.get('justificativa', '')

        if veredito == Veredito.REPROVADO:
            if nota is not None and nota >= 5:
                registrar_erro_validacao(
                    campo="nota",
                    codigo="nota_incompativel_reprovacao",
                    detalhe=f"Reprovação exige nota < 5 (recebido nota={nota})",
                    request=request,
                )
                raise serializers.ValidationError(MENSAGEM_ERRO_VALIDACAO, code="nota_incompativel_reprovacao")
            if not justificativa or not str(justificativa).strip():
                registrar_erro_validacao(
                    campo="justificativa",
                    codigo="justificativa_obrigatoria",
                    detalhe="Reprovação enviada sem justificativa preenchida",
                    request=request,
                )
                raise serializers.ValidationError(MENSAGEM_ERRO_VALIDACAO, code="justificativa_obrigatoria")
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
    nota = serializers.IntegerField(allow_null=True, required=False)
    observacoes = serializers.CharField()
    justificativa = serializers.CharField(allow_blank=True)

