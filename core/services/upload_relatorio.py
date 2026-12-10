import os
import uuid

def upload_relatorio_path(instance, filename):
    """
    Define o caminho onde o PDF do relatório de estágio é gravado no bucket S3 ou em `MEDIA_ROOT`,
    usando apenas um UUID aleatório e extensão `.pdf` fixa para não expor dados do aluno no link
    temporário de download nem confiar no nome de arquivo enviado pelo usuário.

    Recebe:
        instance (Relatorio): Instância do relatório sendo salvo.
        filename (str): Nome original enviado no upload (ignorado por segurança).
    Retorna:
        str: Caminho relativo no storage no formato `relatorios/<uuid>.pdf`.
    """
    return os.path.join("relatorios", f"{uuid.uuid4()}.pdf")
