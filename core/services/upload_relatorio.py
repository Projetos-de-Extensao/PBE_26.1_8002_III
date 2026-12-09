import os
import uuid

def upload_relatorio_path(instance, filename):
    # Só um UUID: o caminho aparece no link de download e não pode identificar o aluno.
    # A extensão é fixa: os arquivos são validados como PDF, e o nome enviado não é confiável.
    return os.path.join("relatorios", f"{uuid.uuid4()}.pdf")
