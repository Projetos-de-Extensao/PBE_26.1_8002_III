import pytest
import sys
from unittest.mock import patch
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
User = get_user_model()
from django.contrib.admin import AdminSite
from django.core.files.uploadedfile import SimpleUploadedFile

from core.models import FeatureFlag, Contrato
from core.admin import FeatureFlagAdmin


@pytest.fixture(autouse=True)
def clear_django_cache():
    """Limpa o cache do Django antes de cada teste."""
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
class TestFeatureFlagModel:

    def test_create_feature_flag_populates_cache(self):
        """Salvar uma feature flag deve atualizar o cache imediatamente sem expiração."""
        flag = FeatureFlag.objects.create(name="test_flag", is_enabled=True)
        
        # O cache deve conter o valor True imediatamente
        cached_val = cache.get("feature_flag:test_flag")
        assert cached_val is True

    def test_update_feature_flag_updates_cache(self):
        """Atualizar o status de uma feature flag deve refletir no cache imediatamente."""
        flag = FeatureFlag.objects.create(name="test_flag", is_enabled=True)
        assert cache.get("feature_flag:test_flag") is True

        flag.is_enabled = False
        flag.save()
        assert cache.get("feature_flag:test_flag") is False

    def test_is_active_cache_hit(self):
        """Se o valor estiver no cache, deve retornar o valor do cache sem consultar o banco."""
        # Coloca manualmente no cache
        cache.set("feature_flag:cache_only_flag", True, timeout=60)
        
        # Como o cache tem prioridade, deve retornar True mesmo não existindo no banco
        assert FeatureFlag.is_active("cache_only_flag") is True

    def test_is_active_cache_miss_found_in_db(self):
        """Se houver cache miss, deve buscar no banco, salvar no cache por 24h e retornar o valor."""
        flag = FeatureFlag.objects.create(name="db_flag", is_enabled=True)
        # Limpa o cache após a criação automática para simular cache miss
        cache.clear()
        assert cache.get("feature_flag:db_flag") is None

        # Primeira chamada (cache miss) -> busca no banco e cacheia
        assert FeatureFlag.is_active("db_flag") is True
        
        # O valor deve ter sido salvo no cache (Cache-Aside)
        assert cache.get("feature_flag:db_flag") is True

    def test_is_active_not_found(self):
        """Se a flag não existir nem no cache nem no banco, retorna False."""
        assert FeatureFlag.is_active("non_existent_flag") is False

    def test_validation_invalid_names(self):
        """Validadores devem impedir nomes com letras maiúsculas, espaços ou caracteres especiais."""
        invalid_names = ["TestFlag", "test-flag", "test flag", "test_flag!", "TEST_FLAG"]
        
        for name in invalid_names:
            flag = FeatureFlag(name=name, is_enabled=True)
            with pytest.raises(ValidationError):
                flag.full_clean()

    def test_validation_valid_name(self):
        """Validadores devem aceitar nomes com letras minúsculas, números e sublinhados."""
        valid_names = ["test_flag", "async_contract_ai", "flag_123", "flag"]
        for name in valid_names:
            flag = FeatureFlag(name=name, is_enabled=True)
            # Não deve lançar ValidationError
            flag.full_clean()


@pytest.mark.django_db
class TestFeatureFlagAdmin:

    def test_save_model_sets_updated_by(self):
        """O método save_model do admin deve associar automaticamente o usuário logado."""
        site = AdminSite()
        admin_instance = FeatureFlagAdmin(FeatureFlag, site)

        # Mock de request com usuário autenticado
        class MockRequest:
            def __init__(self, user):
                self.user = user

        user = User.objects.create(matricula="admin_user", nome="Admin User", email="admin@ibmec.edu.br", password=make_password("admin_pass"))
        request = MockRequest(user)
        
        flag = FeatureFlag(name="admin_flag", is_enabled=True)
        
        # Executa save_model
        admin_instance.save_model(request, flag, form=None, change=False)
        
        assert flag.updated_by == user
        assert FeatureFlag.objects.filter(name="admin_flag", updated_by=user).exists()


@pytest.fixture
def run_in_prod():
    """Remove 'pytest' de sys.modules temporariamente para simular ambiente de produção."""
    pytest_entry = sys.modules.get('pytest')
    if 'pytest' in sys.modules:
        del sys.modules['pytest']
    yield
    if pytest_entry is not None:
        sys.modules['pytest'] = pytest_entry


@pytest.mark.django_db
class TestFeatureFlagIntegration:

    def test_upload_contrato_with_flag_active(self, api_client, processo, run_in_prod):
        """Se a flag 'async_contract_ai' estiver ativa, deve agendar a task no Celery."""
        # Ativa a feature flag
        FeatureFlag.objects.create(name="async_contract_ai", is_enabled=True)

        arquivo = SimpleUploadedFile(
            "contrato.pdf",
            b"%PDF-1.4 fake content for test",
            content_type="application/pdf"
        )
        
        with patch('core.tasks.processarContratoComIa.delay') as mock_delay:
            response = api_client.post(
                f"/processo/{processo.id}/contrato/",
                {"arquivo": arquivo},
                format="multipart"
            )
            assert response.status_code == 201
            mock_delay.assert_called_once()

    def test_upload_contrato_with_flag_inactive(self, api_client, processo, run_in_prod):
        """Se a flag 'async_contract_ai' estiver inativa, NÃO deve agendar a task no Celery."""
        # Cria a feature flag inativa
        FeatureFlag.objects.create(name="async_contract_ai", is_enabled=False)

        arquivo = SimpleUploadedFile(
            "contrato.pdf",
            b"%PDF-1.4 fake content for test",
            content_type="application/pdf"
        )
        
        with patch('core.tasks.processarContratoComIa.delay') as mock_delay:
            response = api_client.post(
                f"/processo/{processo.id}/contrato/",
                {"arquivo": arquivo},
                format="multipart"
            )
            assert response.status_code == 201
            mock_delay.assert_not_called()

    def test_upload_contrato_without_flag_in_db(self, api_client, processo, run_in_prod):
        """Se a flag 'async_contract_ai' não existir no banco, assume inativa (NÃO agenda Celery)."""
        # Garante que não existe nenhuma flag
        FeatureFlag.objects.all().delete()

        arquivo = SimpleUploadedFile(
            "contrato.pdf",
            b"%PDF-1.4 fake content for test",
            content_type="application/pdf"
        )
        
        with patch('core.tasks.processarContratoComIa.delay') as mock_delay:
            response = api_client.post(
                f"/processo/{processo.id}/contrato/",
                {"arquivo": arquivo},
                format="multipart"
            )
            assert response.status_code == 201
            mock_delay.assert_not_called()


@pytest.mark.django_db
class TestInvalidacaoCacheFeatureFlag:
    def test_apagar_flag_remove_do_cache(self):
        from django.core.cache import cache
        flag = FeatureFlag.objects.create(name="flag_apagada", is_enabled=True)
        assert FeatureFlag.objects.is_active("flag_apagada") is True
        flag.delete()
        assert cache.get("feature_flag:flag_apagada") is None
        assert FeatureFlag.objects.is_active("flag_apagada") is False

    def test_apagar_em_lote_remove_do_cache(self):
        FeatureFlag.objects.create(name="lote_a", is_enabled=True)
        FeatureFlag.objects.create(name="lote_b", is_enabled=True)
        FeatureFlag.objects.filter(name__startswith="lote_").delete()
        assert FeatureFlag.objects.is_active("lote_a") is False
        assert FeatureFlag.objects.is_active("lote_b") is False

    def test_renomear_flag_invalida_o_nome_antigo(self):
        flag = FeatureFlag.objects.create(name="nome_antigo", is_enabled=True)
        flag.name = "nome_novo"
        flag.save()
        assert FeatureFlag.objects.is_active("nome_antigo") is False
        assert FeatureFlag.objects.is_active("nome_novo") is True

    def test_cache_da_flag_tem_validade(self):
        from unittest.mock import patch
        with patch("django.core.cache.cache.set") as cache_set:
            FeatureFlag.objects.create(name="com_validade", is_enabled=True)
        assert cache_set.call_args.kwargs["timeout"] == FeatureFlag.CACHE_TIMEOUT


@pytest.mark.django_db
class TestEmailFeatureFlag:
    """Testes da feature flag de e-mail (env + dados de configuração + banco via seed)."""

    def test_sem_seed_flag_nao_existe_no_banco_e_bloqueia_email(self, caplog):
        import logging
        from django.core import mail
        from core.models import EmailLog
        from core.services.email_service import EmailNotificationService

        assert not FeatureFlag.objects.filter(name=FeatureFlag.EMAIL_FLAG).exists()
        assert FeatureFlag.objects.is_email_enabled(logar=False) is False

        with caplog.at_level(logging.WARNING, logger="core.services.email_service"):
            enviado = EmailNotificationService.notificar_novo_envio(
                email_destino="secretaria@ibmec.edu.br",
                nome_aluno="João Silva",
                nome_documento="Contrato de Estágio",
            )

        assert enviado is False
        assert len(mail.outbox) == 0
        assert EmailLog.objects.count() == 0
        assert any(
            "não está ativado por causa de feature flag no banco" in rec.getMessage()
            and FeatureFlag.EMAIL_FLAG in rec.getMessage()
            for rec in caplog.records
        )

    def test_desativa_e_loga_quando_env_email_enabled_false(self, settings, caplog):
        import logging
        from django.core import mail
        from core.models import EmailLog
        from core.services.email_service import EmailNotificationService

        FeatureFlag.objects.create(name=FeatureFlag.EMAIL_FLAG, is_enabled=True)
        settings.EMAIL_ENABLED = False
        mail.outbox.clear()

        with caplog.at_level(logging.WARNING, logger="core.services.email_service"):
            enviado = EmailNotificationService.notificar_novo_envio(
                email_destino="secretaria@ibmec.edu.br",
                nome_aluno="João Silva",
                nome_documento="Contrato de Estágio",
            )

        assert enviado is False
        assert len(mail.outbox) == 0
        assert EmailLog.objects.count() == 0
        assert any(
            "não está ativado por causa de feature flag na env" in rec.getMessage()
            and "EMAIL_ENABLED=False" in rec.getMessage()
            for rec in caplog.records
        )

    @pytest.mark.parametrize(
        "attr_setting,valor_invalido,nome_env_esperado",
        [
            ("EMAIL_HOST_USER", "", "EMAIL_USER"),
            ("EMAIL_HOST_PASSWORD", "", "EMAIL_PASSWORD"),
            ("EMAIL_HOST", "   ", "EMAIL_HOST"),
            ("EMAIL_PORT", None, "EMAIL_PORT"),
            ("EMAIL_PORT", 0, "EMAIL_PORT"),
            ("DEFAULT_FROM_EMAIL", "", "DEFAULT_FROM_EMAIL"),
            ("EMAIL_BACKEND", "", "EMAIL_BACKEND"),
        ],
    )
    def test_desativa_e_loga_quando_falta_dado_na_env(
        self, settings, caplog, attr_setting, valor_invalido, nome_env_esperado
    ):
        import logging
        from django.core import mail
        from core.models import EmailLog
        from core.services.email_service import EmailNotificationService, obter_dados_email_faltando

        FeatureFlag.objects.create(name=FeatureFlag.EMAIL_FLAG, is_enabled=True)
        setattr(settings, attr_setting, valor_invalido)
        mail.outbox.clear()

        assert nome_env_esperado in obter_dados_email_faltando()

        with caplog.at_level(logging.WARNING, logger="core.services.email_service"):
            enviado = EmailNotificationService.notificar_avaliacao(
                email_destino="aluno@ibmec.edu.br",
                nome_aluno="Maria Souza",
                status="aprovado",
            )

        assert enviado is False
        assert len(mail.outbox) == 0
        assert EmailLog.objects.count() == 0
        assert any(
            "não está ativado por causa de env" in rec.getMessage()
            and nome_env_esperado in rec.getMessage()
            for rec in caplog.records
        )

    def test_desativa_e_loga_quando_flag_no_banco_inativa_e_reativa_ao_ligar(self, caplog):
        import logging
        from django.core import mail
        from core.models import EmailLog
        from core.services.email_service import EmailNotificationService

        flag = FeatureFlag.objects.create(name=FeatureFlag.EMAIL_FLAG, is_enabled=False)
        mail.outbox.clear()

        with caplog.at_level(logging.WARNING, logger="core.services.email_service"):
            enviado = EmailNotificationService.notificar_novo_envio(
                email_destino="secretaria@ibmec.edu.br",
                nome_aluno="João Silva",
                nome_documento="Contrato de Estágio",
            )

        assert enviado is False
        assert len(mail.outbox) == 0
        assert EmailLog.objects.count() == 0
        assert any(
            "não está ativado por causa de feature flag no banco" in rec.getMessage()
            and FeatureFlag.EMAIL_FLAG in rec.getMessage()
            for rec in caplog.records
        )

        # Reativar no banco deve atualizar o cache imediatamente e permitir o envio
        flag.is_enabled = True
        flag.save()

        enviado_apos_reativar = EmailNotificationService.notificar_novo_envio(
            email_destino="secretaria@ibmec.edu.br",
            nome_aluno="João Silva",
            nome_documento="Contrato de Estágio",
        )
        assert enviado_apos_reativar is True
        assert len(mail.outbox) == 1
        assert EmailLog.objects.count() == 1

    def test_esqueci_senha_nao_envia_email_quando_desativado_mas_mantem_resposta_200(
        self, settings, aluno, caplog
    ):
        import logging
        from django.core import mail
        from rest_framework.test import APIClient

        FeatureFlag.objects.create(name=FeatureFlag.EMAIL_FLAG, is_enabled=True)
        settings.EMAIL_HOST_USER = ""
        settings.EMAIL_HOST_PASSWORD = ""
        mail.outbox.clear()

        with caplog.at_level(logging.WARNING, logger="core.services.email_service"):
            resp = APIClient().post("/auth/esqueci-senha/", {"matricula": aluno.matricula})

        assert resp.status_code == 200
        assert len(mail.outbox) == 0
        assert any(
            "EMAIL_USER" in rec.getMessage() and "EMAIL_PASSWORD" in rec.getMessage()
            for rec in caplog.records
        )

    def test_tasks_celery_bloqueiam_envio_direto_quando_email_desativado(self, settings, caplog):
        import logging
        from core.email_tasks import (
            enviar_email_avaliacao,
            enviar_email_grade_atualizada,
            enviar_email_novo_envio,
            enviar_email_redefinicao_senha,
        )
        from core.models import EmailLog

        FeatureFlag.objects.create(name=FeatureFlag.EMAIL_FLAG, is_enabled=True)
        settings.EMAIL_ENABLED = False

        with patch("core.email_tasks.EmailMultiAlternatives") as mock_smtp, caplog.at_level(
            logging.WARNING, logger="core.services.email_service"
        ):
            enviar_email_novo_envio("sec@ibmec.edu.br", "João", "Contrato")
            enviar_email_avaliacao("aluno@ibmec.edu.br", "João", "aprovado")
            enviar_email_grade_atualizada("sec@ibmec.edu.br", "João", "20260001", [])
            enviar_email_redefinicao_senha("aluno@ibmec.edu.br", "João", "20260001", "http://link")

        mock_smtp.assert_not_called()
        assert EmailLog.objects.count() == 0
        assert len(caplog.records) == 4

    def test_verificacao_startup_loga_env_flag_e_dados_faltando_juntos(self, settings, caplog):
        import logging
        from core.services.email_service import verificar_configuracao_email_startup

        FeatureFlag.objects.create(name=FeatureFlag.EMAIL_FLAG, is_enabled=True)
        settings.EMAIL_ENABLED = False
        settings.EMAIL_HOST_PASSWORD = ""

        with caplog.at_level(logging.WARNING, logger="core.services.email_service"):
            ativo = verificar_configuracao_email_startup()

        assert ativo is False
        assert any(
            "EMAIL_ENABLED=False" in rec.getMessage() and "EMAIL_PASSWORD" in rec.getMessage()
            for rec in caplog.records
        )
