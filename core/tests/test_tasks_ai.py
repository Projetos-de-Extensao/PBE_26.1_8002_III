import pytest
from unittest.mock import patch
from celery.exceptions import Retry
from core.tasks import processarContratoComIa


@pytest.mark.django_db
@patch('core.tasks.processarContratoComIa.retry')
@patch('core.tasks.lerContrato')
@patch('core.tasks.ler_pdf_modo_layout')
def test_processar_contrato_com_ia_retry_on_timeout(mock_pdf, mock_ler_contrato, mock_retry, contrato):
    mock_pdf.return_value = "texto fake do contrato"
    mock_ler_contrato.side_effect = Exception("AI Connection Timeout")
    mock_retry.side_effect = Retry()

    with pytest.raises(Retry):
        processarContratoComIa(contrato.id)

    mock_retry.assert_called_once()
    kwargs = mock_retry.call_args.kwargs
    assert kwargs['countdown'] == 60
    assert "AI Connection Timeout" in str(kwargs['exc'])
