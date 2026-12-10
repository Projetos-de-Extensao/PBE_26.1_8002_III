"""
Exportação de documentos em segundo plano.

Fluxo:
1. `POST /exportacoes/` registra o pedido (status "pendente") e responde 202 na hora.
2. A task `gerar_exportacao` (worker do Celery) monta o arquivo em disco temporário,
   lendo os PDFs do bucket um a um, e grava o resultado no bucket.
3. `GET /exportacoes/<id>/` mostra o status; quando pronto, devolve um link temporário.

Arquivos de exportação valem por EXPORTACAO_VALIDADE_HORAS e depois são apagados
(`python manage.py limpar_exportacoes` e na próxima consulta).
"""
import csv
import io
import logging
import re
import tempfile
import zipfile
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.files import File
from django.db.models import Prefetch
from django.utils import timezone

logger = logging.getLogger("ibintern.exportacoes")

def limite_itens() -> int:
    """
    Obtém a quantidade máxima de itens (PDFs no ZIP ou linhas no CSV) que o worker inclui
    em uma única exportação, evitando consumo excessivo de disco temporário e tempo de worker.

    Recebe:
        Nada (lê `settings.EXPORTACAO_LIMITE_ITENS`, padrão 2000).
    Retorna:
        int: Limite máximo de itens processados por arquivo exportado.
    """
    return int(getattr(settings, "EXPORTACAO_LIMITE_ITENS", 2000))


def validade_horas() -> int:
    """
    Obtém por quantas horas o arquivo gerado por uma exportação permanece disponível para download
    antes de ser considerado vencido e removido do bucket.

    Recebe:
        Nada (lê `settings.EXPORTACAO_VALIDADE_HORAS`, padrão 24).
    Retorna:
        int: Prazo de validade da exportação em horas.
    """
    return int(getattr(settings, "EXPORTACAO_VALIDADE_HORAS", 24))


def _nome_seguro(texto: str, limite: int = 40) -> str:
    """
    Sanitiza textos livres (matrícula, nome do aluno, nome da empresa) para compor nomes de arquivos
    seguros dentro do ZIP, removendo barras, espaços e caracteres especiais que quebrariam caminhos.

    Recebe:
        texto (str): Texto original a ser limpo.
        limite (int): Tamanho máximo do trecho resultante (padrão 40 caracteres).
    Retorna:
        str: Trecho contendo apenas letras, números, `_` e `-`, ou `"sem-nome"` se ficar vazio.
    """
    texto = re.sub(r"[^\w\-]+", "-", (texto or "").strip(), flags=re.UNICODE).strip("-")
    return (texto or "sem-nome")[:limite]


def processos_do_escopo(usuario, filtros: dict):
    """
    Monta o queryset de processos visíveis para quem pediu a exportação (todos para Secretaria;
    apenas cursos da própria área para Coordenação), aplicando filtros opcionais e pré-carregando
    contratos e relatórios para evitar consultas N+1 durante a montagem do arquivo no worker.

    Recebe:
        usuario (Usuario): Solicitante da exportação.
        filtros (dict): Filtros validados no pedido (`status`, `curso`, `unidade`).
    Retorna:
        QuerySet[Processo]: Processos ordenados com `aluno__curso`, `contrato_set` e `relatorio_set` carregados.
    """
    from core.models import Contrato, Processo, Relatorio
    from core.permissions import perfil_coordenador

    processos = Processo.objects.select_related("aluno__curso").order_by("id")
    if hasattr(usuario, "coordenador") and not hasattr(usuario, "secretaria"):
        processos = processos.filter(aluno__curso__areaId__coordenador=perfil_coordenador(usuario))
    if filtros.get("status"):
        processos = processos.filter(status=filtros["status"])
    if filtros.get("curso"):
        processos = processos.filter(aluno__curso_id=filtros["curso"])
    if filtros.get("unidade"):
        processos = processos.filter(aluno__unidade=filtros["unidade"])
    return processos.prefetch_related(
        Prefetch("contrato_set", queryset=Contrato.objects.order_by("id")),
        Prefetch("relatorio_set", queryset=Relatorio.objects.order_by("id")),
    )


def _ultimo(lista):
    """
    Seleciona a versão mais recente (última enviada, ordenada por `id`) de uma coleção
    pré-carregada de contratos ou relatórios de um processo.

    Recebe:
        lista (Iterable): Contratos ou relatórios associados ao processo.
    Retorna:
        Model | None: Último documento enviado ou `None` quando o processo ainda não possui envio.
    """
    itens = list(lista)
    return itens[-1] if itens else None


def _montar_zip(processos, documento: str, destino) -> int:
    """
    Empacota em um arquivo ZIP (escrito direto em disco temporário, em blocos de 1 MB) o último
    contrato ou relatório de cada processo filtrado, respeitando `limite_itens()` e ignorando
    arquivos ausentes no storage sem abortar toda a exportação.

    Recebe:
        processos (Iterable[Processo]): Processos do escopo do solicitante.
        documento (str): `"contrato"` ou `"relatorio"`.
        destino (IO[bytes]): Arquivo binário aberto onde o ZIP será gravado.
    Retorna:
        int: Quantidade total de PDFs efetivamente adicionados ao pacote ZIP.
    """
    total = 0
    max_itens = limite_itens()
    with zipfile.ZipFile(destino, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if max_itens <= 0:
            return 0
        for processo in processos:
            doc = _ultimo(processo.contrato_set.all() if documento == "contrato" else processo.relatorio_set.all())
            if doc is None or not doc.arquivo:
                continue
            nome = (
                f"{_nome_seguro(processo.aluno.matricula)}_{_nome_seguro(processo.aluno.nome)}_"
                f"{_nome_seguro(processo.nome_empresa)}_{documento}-{doc.id}.pdf"
            )
            try:
                with doc.arquivo.open("rb") as origem, zf.open(nome, "w") as saida:
                    for bloco in iter(lambda: origem.read(1024 * 1024), b""):
                        saida.write(bloco)
            except (FileNotFoundError, OSError):
                logger.warning("Arquivo ausente no armazenamento: %s %s", documento, doc.id)
                continue
            total += 1
            if total >= max_itens:
                break
    return total


def _montar_csv(processos, destino) -> int:
    """
    Gera uma planilha CSV (UTF-8 com BOM e separador `;`, pronta para abrir no Excel) resumindo
    dados do aluno, status do processo e situação do último contrato e relatório, limitada a `limite_itens()`.

    Recebe:
        processos (Iterable[Processo]): Processos visíveis e filtrados para o solicitante.
        destino (IO[bytes]): Arquivo binário temporário onde o CSV será escrito sem fechar o descritor.
    Retorna:
        int: Quantidade de linhas de processos gravadas na planilha (sem contar o cabeçalho).
    """
    texto = io.TextIOWrapper(destino, encoding="utf-8-sig", newline="")  # BOM: abre certo no Excel
    escritor = csv.writer(texto, delimiter=";")
    escritor.writerow([
        "processo", "matricula", "aluno", "curso", "unidade", "periodo", "empresa",
        "status_processo", "aberto_em", "status_contrato", "inicio_contrato", "termino_contrato",
        "status_relatorio", "relatorio_fora_do_prazo",
    ])
    total = 0
    max_itens = limite_itens()
    if max_itens > 0:
        for p in processos:
            contrato = _ultimo(p.contrato_set.all())
            relatorio = _ultimo(p.relatorio_set.all())
            escritor.writerow([
                p.id, p.aluno.matricula, p.aluno.nome, p.aluno.curso.nome, p.aluno.unidade, p.aluno.periodo,
                p.nome_empresa, p.status, p.data_criacao.isoformat() if p.data_criacao else "",
                contrato.status if contrato else "",
                contrato.data_inicio.isoformat() if contrato and contrato.data_inicio else "",
                contrato.data_termino.isoformat() if contrato and contrato.data_termino else "",
                relatorio.status if relatorio else "",
                "sim" if relatorio and relatorio.fora_do_prazo else "",
            ])
            total += 1
            if total >= max_itens:
                break
    texto.flush()
    texto.detach()
    return total


@shared_task(bind=True, max_retries=2, acks_late=True, name="core.gerar_exportacao")
def gerar_exportacao(self, exportacao_id: str):
    """
    Task assíncrona do Celery responsável por produzir o arquivo `.csv` ou `.zip` em segundo plano.
    Marca o pedido como `processando`, monta o arquivo em disco temporário (sem estourar a RAM do worker),
    envia o resultado para o bucket/storage e define `expira_em`. Em falhas transitórias fora do modo eager,
    agenda até 2 retentativas antes de marcar o pedido como `falhou`.

    Recebe:
        self (Task): Instância da task Celery (`bind=True`) usada para controle de `retry`.
        exportacao_id (str): UUID em string do registro `Exportacao` criado pela view.
    Retorna:
        None: O resultado é persistido diretamente nos campos do model `Exportacao` e no storage.
    """
    from core.models import Exportacao

    try:
        exportacao = Exportacao.objects.select_related("solicitante").get(pk=exportacao_id)
    except Exportacao.DoesNotExist:
        return
    if exportacao.status not in (Exportacao.Status.PENDENTE, Exportacao.Status.PROCESSANDO):
        return

    exportacao.status = Exportacao.Status.PROCESSANDO
    exportacao.iniciado_em = timezone.now()
    exportacao.save(update_fields=["status", "iniciado_em"])

    try:
        processos = processos_do_escopo(exportacao.solicitante, exportacao.filtros or {})
        # Arquivo temporário em disco: o worker não segura a exportação inteira na memória.
        with tempfile.TemporaryFile() as temporario:
            if exportacao.tipo == Exportacao.Tipo.PROCESSOS_CSV:
                total = _montar_csv(processos, temporario)
                extensao = "csv"
            else:
                documento = "contrato" if exportacao.tipo == Exportacao.Tipo.CONTRATOS else "relatorio"
                total = _montar_zip(processos, documento, temporario)
                extensao = "zip"
            temporario.seek(0)
            exportacao.arquivo.save(f"{exportacao.id}.{extensao}", File(temporario), save=False)

        agora = timezone.now()
        exportacao.total_itens = total
        exportacao.status = Exportacao.Status.CONCLUIDA
        exportacao.concluido_em = agora
        exportacao.expira_em = agora + timedelta(hours=validade_horas())
        exportacao.save(update_fields=["arquivo", "total_itens", "status", "concluido_em", "expira_em"])
        logger.info("Exportação concluída", extra={"exportacao": str(exportacao.id), "itens": total})
    except Exception as exc:  # noqa: BLE001 - qualquer falha vira status "falhou" para o usuário
        logger.exception("Falha ao gerar exportação %s", exportacao.id)
        if self.request.retries < self.max_retries and not getattr(self.request, "is_eager", False):
            exportacao.status = Exportacao.Status.PENDENTE
            exportacao.save(update_fields=["status"])
            raise self.retry(exc=exc, countdown=30)
        exportacao.status = Exportacao.Status.FALHOU
        exportacao.concluido_em = timezone.now()
        exportacao.save(update_fields=["status", "concluido_em"])


def expirar(exportacao) -> bool:
    """
    Verifica se uma exportação concluída já ultrapassou seu horário `expira_em`; caso tenha vencido,
    apaga o arquivo físico do bucket/storage para liberar espaço e muda o status para `expirada`.
    Chamada tanto preguiçosamente ao consultar/baixar na API quanto pelo comando `limpar_exportacoes`.

    Recebe:
        exportacao (Exportacao): Instância da exportação a ser verificada.
    Retorna:
        bool: `True` se a exportação estava vencida e acabou de ser expirada; `False` caso contrário.
    """
    from core.models import Exportacao

    if exportacao.status != Exportacao.Status.CONCLUIDA or not exportacao.expira_em:
        return False
    if exportacao.expira_em > timezone.now():
        return False
    if exportacao.arquivo:
        exportacao.arquivo.delete(save=False)
    exportacao.status = Exportacao.Status.EXPIRADA
    exportacao.save(update_fields=["arquivo", "status"])
    return True
