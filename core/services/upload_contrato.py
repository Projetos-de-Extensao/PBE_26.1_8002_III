import os
import uuid

def upload_contrato_path(instance, filename):
    """
    Define o caminho onde o PDF do contrato é gravado no bucket S3 ou em `MEDIA_ROOT`, usando apenas
    um UUID aleatório e extensão `.pdf` fixa para não expor matrícula/nome do aluno nas URLs assinadas
    nem aceitar nomes de arquivo maliciosos enviados pelo cliente.

    Recebe:
        instance (Contrato): Instância do contrato sendo salvo.
        filename (str): Nome original enviado no upload (ignorado por segurança).
    Retorna:
        str: Caminho relativo no storage no formato `contratos/<uuid>.pdf`.
    """
    return os.path.join("contratos", f"{uuid.uuid4()}.pdf")
