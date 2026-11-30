import os
import uuid

def upload_contrato_path(instance, filename):
    matricula = instance.processoId.aluno.matricula
    # A extensão é fixa: os arquivos são validados como PDF, e o nome enviado pelo usuário não é confiável.
    nome_novo = f"{uuid.uuid4()}.pdf"
    return os.path.join(matricula, "contratos", nome_novo)
