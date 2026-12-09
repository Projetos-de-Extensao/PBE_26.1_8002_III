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
    return settings.LIMITE_CORPO_REQUISICAO


class LimiteUploadMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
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
        super().__init__(request)
        self.recebido = 0

    def receive_data_chunk(self, raw_data, start):
        self.recebido += len(raw_data)
        if self.recebido > _limite():
            raise StopUpload(connection_reset=True)
        return raw_data

    def file_complete(self, file_size):
        return None
