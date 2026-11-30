"""Registro de auditoria: grava no banco e emite um log no logger `ibintern.audit`."""
import logging

from .observability import get_request_id

logger = logging.getLogger("ibintern.audit")


def _ip(request):
    if request is None:
        return None
    encaminhado = request.META.get("HTTP_X_FORWARDED_FOR")
    ip = encaminhado.split(",")[0].strip() if encaminhado else request.META.get("REMOTE_ADDR")
    return ip or None


def registrar(request, acao, objeto=None, usuario=None, **detalhes):
    """
    Registra uma operação na trilha de auditoria.

    - `usuario`: por padrão, o usuário autenticado da requisição.
    - `objeto`: instância do model afetado (guarda o nome do model e o id).
    - `detalhes`: informações complementares SEM dados pessoais (ex.: veredito, status).
    Falhas aqui nunca interrompem a operação principal.
    """
    from .models import RegistroAuditoria

    if usuario is None and request is not None:
        autenticado = getattr(request, "user", None)
        if getattr(autenticado, "is_authenticated", False):
            usuario = autenticado
    try:
        registro = RegistroAuditoria.objects.create(
            usuario_id=getattr(usuario, "pk", None),
            acao=acao,
            recurso=objeto._meta.model_name if objeto is not None else "",
            recurso_id=str(objeto.pk) if objeto is not None else "",
            detalhes=detalhes,
            ip=_ip(request),
            request_id=getattr(request, "request_id", None) or get_request_id(),
        )
        logger.info(
            "auditoria %s %s:%s",
            acao,
            registro.recurso or "-",
            registro.recurso_id or "-",
            extra={"acao": acao, "recurso": registro.recurso, "recurso_id": registro.recurso_id, **detalhes},
        )
    except Exception:  # pragma: no cover - auditoria não pode quebrar o fluxo principal
        logger.exception("Falha ao registrar auditoria (%s)", acao)
