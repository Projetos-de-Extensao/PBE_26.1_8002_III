"""
Teste de carga simples da API (sem dependências externas).

Simula N usuários simultâneos que fazem login uma vez e depois navegam em loop
pelas telas mais usadas, medindo tempo de resposta e erros por endpoint.

Uso:
    python scripts/teste_carga.py --url http://localhost:8000 --usuarios 50 --duracao 60

Modo estresse: sobe o número de usuários em etapas (25, 50, 100, 200...) até a API
quebrar (erros acima de --limite-erros % ou p95 acima de --limite-p95 ms) ou chegar a
--max-usuarios, e informa até onde ela aguentou:
    python scripts/teste_carga.py --estresse --max-usuarios 800 --duracao-etapa 45

As contas usadas são as do seed.py (senha123). Rode contra um ambiente de testes,
nunca contra produção. Para o resultado não ser limitado pelo throttling da API,
suba a API com THROTTLE_USER e THROTTLE_ANON altos (ex.: 100000/hour).
"""
import argparse
import json
import random
import statistics
import threading
import time
import urllib.error
import urllib.request
from collections import defaultdict

CONTAS = {
    "secretaria": ["sec01"],
    "coordenador": ["coord01"],
    "aluno": ["aluno01", "aluno02", "aluno03"],
}

# Rotas visitadas por perfil (peso = quantas vezes aparece no sorteio).
ROTAS = {
    "secretaria": ["/auth/me/", "/processo/", "/processo/", "/aluno/", "/dashboard/indicadores/"],
    "coordenador": ["/auth/me/", "/processo/", "/aluno/", "/dashboard/indicadores/", "/meu-historico/"],
    "aluno": ["/auth/me/", "/processo/", "/processo/", "/aluno/grade/"],
}


class Resultado:
    def __init__(self):
        self.lock = threading.Lock()
        self.tempos = defaultdict(list)
        self.status = defaultdict(lambda: defaultdict(int))

    def registrar(self, rota, status, ms):
        with self.lock:
            self.tempos[rota].append(ms)
            self.status[rota][status] += 1


def requisitar(url, metodo="GET", corpo=None, token=None, timeout=30):
    dados = json.dumps(corpo).encode() if corpo is not None else None
    req = urllib.request.Request(url, data=dados, method=metodo)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    inicio = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            conteudo = resp.read()
            status = resp.status
    except urllib.error.HTTPError as erro:
        conteudo = erro.read()
        status = erro.code
    except Exception:
        conteudo = b""
        status = 0  # falha de conexão / timeout
    return status, (time.perf_counter() - inicio) * 1000, conteudo


def usuario_virtual(base, perfil, fim, resultado, pausa):
    matricula = random.choice(CONTAS[perfil])
    status, ms, corpo = requisitar(
        f"{base}/auth/login/", "POST", {"username": matricula, "password": "senha123"}
    )
    resultado.registrar("POST /auth/login/", status, ms)
    if status != 200:
        return
    token = json.loads(corpo)["access"]
    while time.time() < fim:
        rota = random.choice(ROTAS[perfil])
        status, ms, _ = requisitar(f"{base}{rota}", token=token)
        resultado.registrar(f"GET {rota}", status, ms)
        time.sleep(random.uniform(0, pausa))


def percentil(valores, p):
    ordenados = sorted(valores)
    k = max(0, min(len(ordenados) - 1, round(p / 100 * (len(ordenados) - 1))))
    return ordenados[k]


# Distribuição típica: a maioria dos acessos em pico é de alunos.
PERFIS = ["aluno"] * 8 + ["secretaria"] + ["coordenador"]


def rodada(base, usuarios, duracao, pausa):
    """Roda `usuarios` usuários virtuais por `duracao` segundos e devolve o resultado."""
    resultado = Resultado()
    fim = time.time() + duracao
    threads = []
    inicio = time.time()
    for i in range(usuarios):
        t = threading.Thread(
            target=usuario_virtual,
            args=(base, PERFIS[i % len(PERFIS)], fim, resultado, pausa),
            daemon=True,
        )
        t.start()
        threads.append(t)
        time.sleep(min(0.02, duracao / max(usuarios, 1) / 4))  # entrada gradual
    for t in threads:
        t.join()
    return resultado, time.time() - inicio


def resumo(resultado):
    todos = [ms for v in resultado.tempos.values() for ms in v]
    gets = [ms for rota, v in resultado.tempos.items() if rota.startswith("GET") for ms in v]
    total = len(todos)
    erros = sum(
        n for rota in resultado.status.values() for st, n in rota.items() if st == 0 or st >= 500
    )
    limitadas = sum(n for rota in resultado.status.values() for st, n in rota.items() if st == 429)
    return {
        "total": total,
        "erros": erros,
        "taxa_erros": erros / max(total, 1) * 100,
        "limitadas": limitadas,
        "p50": statistics.median(gets) if gets else 0,
        "p95": percentil(gets, 95) if gets else 0,
    }


def estresse(args):
    base = args.url.rstrip("/")
    etapas, n = [], args.usuarios_inicio
    while n <= args.max_usuarios:
        etapas.append(n)
        n *= 2
    print(f"Estresse contra {base}: etapas de {args.duracao_etapa}s com {etapas} usuários")
    print(f"Limites: erros <= {args.limite_erros}% e p95 (GET) <= {args.limite_p95:.0f} ms\n")
    print(f"{'usuários':>9}{'req':>8}{'req/s':>8}{'p50 ms':>9}{'p95 ms':>9}{'erros':>9}{'429':>6}  situação")
    linhas, aguentou, quebrou = [], None, None
    for usuarios in etapas:
        resultado, segundos = rodada(base, usuarios, args.duracao_etapa, args.pausa)
        r = resumo(resultado)
        ok = r["total"] > 0 and r["taxa_erros"] <= args.limite_erros and r["p95"] <= args.limite_p95
        situacao = "ok" if ok else "QUEBROU"
        print(f"{usuarios:>9}{r['total']:>8}{r['total'] / segundos:>8.1f}{r['p50']:>9.0f}"
              f"{r['p95']:>9.0f}{r['taxa_erros']:>8.1f}%{r['limitadas']:>6}  {situacao}")
        linhas.append({"usuarios": usuarios, "req_s": round(r["total"] / segundos, 1), **r, "ok": ok})
        if ok:
            aguentou = usuarios
        else:
            quebrou = usuarios
            break
        time.sleep(5)  # deixa a API respirar entre as etapas

    if quebrou is None:
        conclusao = f"Aguentou todas as etapas, até {aguentou} usuários simultâneos."
    elif aguentou is None:
        conclusao = f"Não aguentou nem a primeira etapa ({quebrou} usuários)."
    else:
        conclusao = f"Aguentou {aguentou} usuários simultâneos; quebrou com {quebrou}."
    print(f"\n{conclusao}")
    if args.relatorio:
        with open(args.relatorio, "w", encoding="utf-8") as arquivo:
            json.dump({"url": base, "conclusao": conclusao, "etapas": linhas}, arquivo, indent=2)
    raise SystemExit(0)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--usuarios", type=int, default=50)
    parser.add_argument("--duracao", type=int, default=60, help="segundos")
    parser.add_argument("--pausa", type=float, default=1.0, help="pausa máxima entre cliques (s)")
    parser.add_argument(
        "--max-erros", type=float, default=None,
        help="falha (código de saída 1) se a taxa de erros passar deste percentual",
    )
    parser.add_argument(
        "--max-p95", type=float, default=None,
        help="falha se o p95 de alguma rota GET passar deste valor (ms)",
    )
    estresse_grupo = parser.add_argument_group("modo estresse")
    estresse_grupo.add_argument("--estresse", action="store_true", help="sobe a carga em etapas até quebrar")
    estresse_grupo.add_argument("--usuarios-inicio", type=int, default=25)
    estresse_grupo.add_argument("--max-usuarios", type=int, default=800)
    estresse_grupo.add_argument("--duracao-etapa", type=int, default=45, help="segundos por etapa")
    estresse_grupo.add_argument("--limite-erros", type=float, default=1.0, help="%% de erros que conta como quebra")
    estresse_grupo.add_argument("--limite-p95", type=float, default=2000, help="p95 (ms) que conta como quebra")
    estresse_grupo.add_argument("--relatorio", default=None, help="grava o resultado em JSON")
    args = parser.parse_args()

    if args.estresse:
        estresse(args)

    resultado, total_s = rodada(args.url.rstrip("/"), args.usuarios, args.duracao, args.pausa)

    total = sum(len(v) for v in resultado.tempos.values())
    erros = sum(
        n for rota in resultado.status.values() for st, n in rota.items() if st == 0 or st >= 500
    )
    limitadas = sum(n for rota in resultado.status.values() for st, n in rota.items() if st == 429)
    print(f"\n{args.usuarios} usuários simultâneos por {args.duracao}s contra {args.url}")
    print(f"{total} requisições em {total_s:.1f}s = {total / total_s:.1f} req/s")
    print(f"erros (5xx/falha de conexão): {erros} ({erros / max(total, 1):.2%})"
          f" · limitadas (429): {limitadas}\n")
    print(f"{'rota':<34}{'n':>7}{'p50 ms':>9}{'p95 ms':>9}{'p99 ms':>9}  status")
    for rota in sorted(resultado.tempos):
        t = resultado.tempos[rota]
        status = ", ".join(f"{k}:{v}" for k, v in sorted(resultado.status[rota].items()))
        print(f"{rota:<34}{len(t):>7}{statistics.median(t):>9.0f}{percentil(t, 95):>9.0f}"
              f"{percentil(t, 99):>9.0f}  {status}")

    falhou = False
    if total == 0:
        print("\nFALHA: nenhuma requisição concluída")
        falhou = True
    if args.max_erros is not None and erros / max(total, 1) * 100 > args.max_erros:
        print(f"\nFALHA: taxa de erros acima de {args.max_erros}%")
        falhou = True
    if args.max_p95 is not None:
        for rota, t in resultado.tempos.items():
            if rota.startswith("GET") and percentil(t, 95) > args.max_p95:
                print(f"\nFALHA: p95 de {rota} acima de {args.max_p95} ms")
                falhou = True
    raise SystemExit(1 if falhou else 0)


if __name__ == "__main__":
    main()
