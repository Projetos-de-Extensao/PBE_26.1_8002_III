"""
Teste de carga simples da API (sem dependências externas).

Simula N usuários simultâneos que fazem login uma vez e depois navegam em loop
pelas telas mais usadas, medindo tempo de resposta e erros por endpoint.

Uso:
    python scripts/teste_carga.py --url http://localhost:8000 --usuarios 50 --duracao 60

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
    args = parser.parse_args()

    # Distribuição típica: a maioria dos acessos em pico é de alunos.
    perfis = ["aluno"] * 8 + ["secretaria"] + ["coordenador"]
    resultado = Resultado()
    fim = time.time() + args.duracao
    threads = []
    inicio = time.time()
    for i in range(args.usuarios):
        t = threading.Thread(
            target=usuario_virtual,
            args=(args.url.rstrip("/"), perfis[i % len(perfis)], fim, resultado, args.pausa),
            daemon=True,
        )
        t.start()
        threads.append(t)
        time.sleep(0.02)  # entrada gradual
    for t in threads:
        t.join()
    total_s = time.time() - inicio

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
