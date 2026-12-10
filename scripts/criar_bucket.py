"""
Cria o bucket privado de arquivos, se ainda não existir.

Usa as mesmas variáveis da API: STORAGE_BUCKET, STORAGE_ENDPOINT_URL, STORAGE_REGION,
STORAGE_ACCESS_KEY e STORAGE_SECRET_KEY. Útil no Docker local e no CI (bucket S3 local).
No Supabase, crie o bucket pelo painel (Storage → New bucket, sem acesso público).

    python scripts/criar_bucket.py
"""
import os
import sys
import time

import boto3
from botocore.exceptions import ClientError, EndpointConnectionError


def main() -> int:
    """
    Garante que o bucket S3 configurado em `STORAGE_BUCKET` exista antes de subir a API no Docker
    ou rodar testes de integração no CI, aguardando até 60s (30 tentativas) pela inicialização do serviço S3.

    Recebe:
        Nada (lê `STORAGE_BUCKET`, `STORAGE_ENDPOINT_URL`, `STORAGE_REGION`, `STORAGE_ACCESS_KEY` e `STORAGE_SECRET_KEY` do ambiente).
    Retorna:
        int: Código de saída `0` se o bucket não estiver configurado, já existir ou for criado; `1` se falhar a conexão.
    """
    bucket = os.environ.get("STORAGE_BUCKET", "").strip()
    if not bucket:
        print("STORAGE_BUCKET não definido; nada a fazer.")
        return 0
    s3 = boto3.client(
        "s3",
        endpoint_url=os.environ.get("STORAGE_ENDPOINT_URL") or None,
        region_name=os.environ.get("STORAGE_REGION") or "us-east-1",
        aws_access_key_id=os.environ.get("STORAGE_ACCESS_KEY"),
        aws_secret_access_key=os.environ.get("STORAGE_SECRET_KEY"),
    )
    for tentativa in range(30):  # o serviço pode levar alguns segundos para subir
        try:
            s3.head_bucket(Bucket=bucket)
            print(f"Bucket '{bucket}' já existe.")
            return 0
        except ClientError as erro:
            if erro.response.get("Error", {}).get("Code") in ("404", "NoSuchBucket", "NotFound"):
                s3.create_bucket(Bucket=bucket)
                print(f"Bucket '{bucket}' criado (privado).")
                return 0
            raise
        except EndpointConnectionError:
            time.sleep(2)
    print("Não foi possível conectar ao armazenamento.", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
