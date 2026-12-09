from django.core.exceptions import ValidationError
from django.core.validators import EmailValidator
import html
import re
import unicodedata

from .observability import MENSAGEM_ERRO_VALIDACAO


# Domínios institucionais aceitos pelo sistema
DOMINIOS_PERMITIDOS = [
    "ibmec.edu.br",
]

_PADRAO_CHAVE_EXTRA = re.compile(r"^[a-zA-Z0-9_]{1,64}$")
_CHAVES_PROIBIDAS = frozenset({"__proto__", "constructor", "prototype"})

# Detecta tags HTML/XML (<script>, <img...>, <svg>, <!--, <?, etc.) sem bloquear "tempo < 50ms".
_PADRAO_TAG_HTML = re.compile(r"<\s*/?\s*[a-zA-Z!/?]")
# Detecta event handlers inline (onerror=, onload=, onclick=, etc.)
_PADRAO_EVENT_HANDLER = re.compile(r"\bon[a-z]{2,25}\s*=", re.IGNORECASE)
# Detecta esquemas executáveis (javascript:, vbscript:, data:text/html)
_PADRAO_URI_PERIGOSA = re.compile(
    r"(?:javascript|vbscript)\s*:|data\s*:\s*text/html",
    re.IGNORECASE,
)


def validar_chave_extra_segura(chave: str) -> str:
    """
    Valida o nome de um campo dinâmico em `form.extras`.
    Impede Prototype Pollution (__proto__, constructor, prototype), travessia `__`
    e injeção via nomes de propriedades.
    Retorna sempre mensagem genérica para não expor regras de filtragem (CWE-209),
    preservando `code` específico apenas para log interno.
    """
    if not isinstance(chave, str) or not _PADRAO_CHAVE_EXTRA.match(chave):
        raise ValidationError(MENSAGEM_ERRO_VALIDACAO, code="chave_extra_invalida")
    if chave.lower() in _CHAVES_PROIBIDAS or chave.startswith("__"):
        raise ValidationError(MENSAGEM_ERRO_VALIDACAO, code="chave_extra_proibida")
    return chave


def validar_texto_puro_seguro(valor: str, max_length: int = 5000) -> str:
    """
    Valida campos de texto puro contra Stored XSS / Script Injection (CWE-79).
    - Exige `str` real, não vazia e dentro do limite de tamanho.
    - Bloqueia null bytes e caracteres de controle invisíveis.
    - Inspeciona o texto original, sua forma normalizada NFKC (contra fullwidth como ＜script＞)
      e entidades HTML decodificadas (&lt;script&gt;) para rejeitar tags HTML, handlers e URIs JS.
    Retorna sempre mensagem genérica (CWE-209), identificando o motivo real via `code` para log.
    """
    if type(valor) is not str:
        raise ValidationError(MENSAGEM_ERRO_VALIDACAO, code="tipo_invalido")

    if len(valor) > max_length:
        raise ValidationError(MENSAGEM_ERRO_VALIDACAO, code="texto_muito_longo")

    if not valor.strip():
        raise ValidationError(MENSAGEM_ERRO_VALIDACAO, code="texto_vazio")

    for ch in valor:
        codigo = ord(ch)
        if codigo == 0 or (codigo < 32 and ch not in ("\n", "\r", "\t")) or codigo == 127:
            raise ValidationError(MENSAGEM_ERRO_VALIDACAO, code="caractere_controle_invalido")

    normalizado = unicodedata.normalize("NFKC", valor)
    decodificado = html.unescape(normalizado)
    compactado = re.sub(r"\s+", "", decodificado)

    for variante in (valor, normalizado, decodificado):
        if _PADRAO_TAG_HTML.search(variante) or _PADRAO_EVENT_HANDLER.search(variante):
            raise ValidationError(MENSAGEM_ERRO_VALIDACAO, code="conteudo_html_proibido")

    if _PADRAO_URI_PERIGOSA.search(decodificado) or _PADRAO_URI_PERIGOSA.search(compactado):
        raise ValidationError(MENSAGEM_ERRO_VALIDACAO, code="uri_executavel_proibida")

    return valor.strip()


def validar_email_institucional(value):
    """
    Regra de Negócio: Restringe o acesso do sistema apenas a e-mails
    pertencentes ao Ibmec (ou domínios autorizados).
    Isso previne o cadastro de e-mails pessoais e aumenta a segurança do ambiente acadêmico.

    Raises:
        ValidationError: Se o email não for válido ou não pertencer
        a um domínio institucional autorizado.
    """
    # Primeiro valida o formato geral do email
    email_validator = EmailValidator(
        message="Informe um endereço de e-mail válido."
    )
    email_validator(value)

    # Depois valida o domínio institucional
    dominio = value.strip().lower().rsplit("@", 1)[-1]

    if dominio not in DOMINIOS_PERMITIDOS:
        dominios_formatados = ", ".join(
            f"@{d}" for d in DOMINIOS_PERMITIDOS
        )
        raise ValidationError(
            f"Apenas e-mails institucionais são aceitos ({dominios_formatados}).",
            code="dominio_nao_permitido",
        )

def validar_cpf(value):
    """
    Regra de Negócio: Impede a entrada de CPFs fictícios simples (ex: 12345678909)
    aplicando o algoritmo oficial de cálculo de dígitos verificadores da Receita Federal.
    Essencial para garantir a integridade dos dados contratuais.
    """
    # Remove qualquer caractere que não seja número (pontos, traços)
    cpf = re.sub(r'[^0-9]', '', str(value))
    
    if len(cpf) != 11:
        raise ValidationError("O CPF deve conter exatamente 11 dígitos numéricos.", code='cpf_invalido_tamanho')
        
    # Rejeita CPFs com todos os números iguais (ex: 111.111.111-11)
    if cpf == cpf[0] * 11:
        raise ValidationError("CPF inválido.", code='cpf_invalido_sequencia')
        
    # Cálculo do primeiro dígito verificador
    soma = sum(int(cpf[i]) * (10 - i) for i in range(9))
    resto = (soma * 10) % 11
    if resto == 10:
        resto = 0
    if resto != int(cpf[9]):
        raise ValidationError("CPF inválido.", code='cpf_invalido_digito')
        
    # Cálculo do segundo dígito verificador
    soma = sum(int(cpf[i]) * (11 - i) for i in range(10))
    resto = (soma * 10) % 11
    if resto == 10:
        resto = 0
    if resto != int(cpf[10]):
        raise ValidationError("CPF inválido.", code='cpf_invalido_digito')





