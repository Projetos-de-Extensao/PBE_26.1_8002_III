"""
Limite de tamanho do corpo das requisições.

O validador de PDF (5 MB) só roda depois que o Django já recebeu e gravou o arquivo inteiro.
Aqui o envio grande é recusado antes: pelo Content-Length declarado (middleware) e, se o
cliente não declarar o tamanho, durante a leitura (upload handler).
"""
from django.conf import settings
from django.core.files.uploadhandler import FileUploadHandler, StopUpload
from django.http import JsonResponse


def _limite() -> int:
    """
    Consulta o tamanho máximo permitido para o corpo de uma requisição HTTP (por padrão 6 MB,
    suficiente para PDFs de até 5 MB mais os metadados do multipart).

    Recebe:
        Nada (lê `settings.LIMITE_CORPO_REQUISICAO`).
    Retorna:
        int: Limite máximo do corpo da requisição em bytes.
    """
    return settings.LIMITE_CORPO_REQUISICAO


class LimiteUploadMiddleware:
    def __init__(self, get_response):
        """
        Inicializa o middleware que barra requisições acima do tamanho permitido antes de processar as views.

        Recebe:
            get_response (Callable): Próximo elo da cadeia de middlewares/views do Django.
        Retorna:
            None.
        """
        self.get_response = get_response

    def __call__(self, request):
        """
        Inspeciona o cabeçalho `Content-Length` logo na entrada da requisição e recusa imediatamente
        com HTTP 400 se o tamanho declarado ultrapassar `_limite()`, poupando CPU, disco e memória.

        Recebe:
            request (HttpRequest): Requisição HTTP recebida pela API.
        Retorna:
            HttpResponse: `JsonResponse` 400 caso exceda o limite, ou a resposta normal da cadeia.
        """
        try:
            tamanho = int(request.META.get("CONTENT_LENGTH") or 0)
        except ValueError:
            tamanho = 0
        if tamanho > _limite():
            return JsonResponse({"detail": "Requisição inválida."}, status=400)
        return self.get_response(request)


class LimiteUploadHandler(FileUploadHandler):
    """Interrompe o recebimento quando os arquivos enviados passam do limite."""

    def __init__(self, request=None):
        """
        Prepara o contador de bytes recebidos em streaming para monitorar uploads multipart
        (inclusive quando o cliente omite ou falsifica o `Content-Length`).

        Recebe:
            request (HttpRequest | None): Requisição HTTP associada ao upload em andamento.
        Retorna:
            None.
        """
        super().__init__(request)
        self.recebido = 0

    def receive_data_chunk(self, raw_data, start):
        """
        Acumula o tamanho de cada bloco recebido durante o streaming do upload e aborta a conexão
        na hora (`StopUpload`) se o total ultrapassar `_limite()`, antes do arquivo ser salvo inteiro.

        Recebe:
            raw_data (bytes): Bloco de bytes recém-lido do corpo multipart.
            start (int): Posição inicial do bloco no arquivo.
        Retorna:
            bytes: O mesmo `raw_data` para o próximo handler continuar gravando, caso esteja dentro do limite.
        """
        self.recebido += len(raw_data)
        if self.recebido > _limite():
            raise StopUpload(connection_reset=True)
        return raw_data

    def file_complete(self, file_size):
        """
        Finaliza a inspeção de tamanho do arquivo e delega a criação do objeto de arquivo final
        para os handlers padrão do Django (`MemoryFileUploadHandler` / `TemporaryFileUploadHandler`).

        Recebe:
            file_size (int): Tamanho total do arquivo enviado em bytes.
        Retorna:
            None: Sinaliza ao Django que o próximo upload handler da lista deve assumir o arquivo.
        """
        return None
