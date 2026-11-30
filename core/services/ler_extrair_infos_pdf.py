from pypdf import PdfReader


def ler_pdf_modo_layout(caminho_pdf):
    """
    Lê um arquivo PDF e extrai o texto de todas as páginas preservando
    o layout visual (tabelas, colunas e espaçamentos).
    
    Args:
        caminho_pdf (str): O caminho para o arquivo PDF no sistema.
        
    Returns:
        str: O texto extraído de todas as páginas, concatenado.
    """
    reader = PdfReader(caminho_pdf)
    textos = ""
    for pagina in reader.pages:
        textos += pagina.extract_text(extraction_mode="layout") or ""
    
    return textos
