import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { CheckCircle2, Loader2, Lock } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { auth } from "@/lib/api/endpoints";

export const Route = createFileRoute("/redefinir-senha")({
  validateSearch: (search: Record<string, unknown>) => ({
    uid: typeof search.uid === "string" ? search.uid : "",
    token: typeof search.token === "string" ? search.token : "",
  }),
  head: () => ({
    meta: [{ title: "Criar nova senha — Ibmec Estágios" }],
  }),
  component: RedefinirSenhaPage,
});

function RedefinirSenhaPage() {
  const { uid, token } = Route.useSearch();
  const navigate = useNavigate();
  const [senha, setSenha] = useState("");
  const [confirmacao, setConfirmacao] = useState("");
  const [enviando, setEnviando] = useState(false);
  const [concluido, setConcluido] = useState(false);
  const linkIncompleto = !uid || !token;

  async function salvar(e: React.FormEvent) {
    e.preventDefault();
    if (senha.length < 8) {
      toast.error("A senha precisa ter pelo menos 8 caracteres.");
      return;
    }
    if (senha !== confirmacao) {
      toast.error("As senhas não coincidem.");
      return;
    }
    setEnviando(true);
    try {
      await auth.redefinirSenha({ uid, token, new_password: senha });
      setConcluido(true);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Não foi possível alterar a senha.");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <div className="min-h-screen bg-background">
      <header className="border-b bg-card">
        <div className="mx-auto flex h-14 max-w-md items-center px-4">
          <img src="/logo.png" alt="IbIntern" className="h-7 object-contain" />
        </div>
      </header>
      <main id="conteudo" className="mx-auto max-w-sm px-4 py-12">
        {concluido ? (
          <div>
            <CheckCircle2 className="h-8 w-8 text-primary" />
            <h1 className="mt-3 font-display text-2xl font-semibold text-primary">
              Senha alterada
            </h1>
            <p className="mt-2 text-sm text-muted-foreground">
              Use a nova senha para entrar. Por segurança, as sessões abertas em outros aparelhos
              foram encerradas.
            </p>
            <Button className="mt-8 w-full" onClick={() => navigate({ to: "/" })}>
              Ir para o login
            </Button>
          </div>
        ) : linkIncompleto ? (
          <div>
            <h1 className="font-display text-2xl font-semibold text-primary">Link incompleto</h1>
            <p className="mt-2 text-sm text-muted-foreground">
              Abra o link exatamente como chegou no e-mail ou peça um novo na tela de login, em
              “Esqueci minha senha”.
            </p>
            <Button className="mt-8 w-full" variant="outline" asChild>
              <Link to="/">Voltar para o login</Link>
            </Button>
          </div>
        ) : (
          <>
            <h1 className="font-display text-2xl font-semibold text-primary">Criar nova senha</h1>
            <p className="mt-2 mb-8 text-sm text-muted-foreground">
              Use pelo menos 8 caracteres, misturando letras e números. Evite datas e a sua
              matrícula.
            </p>
            <form onSubmit={salvar} className="space-y-4">
              <div>
                <Label htmlFor="nova-senha">Nova senha</Label>
                <div className="relative mt-1.5">
                  <Lock className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                  <Input
                    id="nova-senha"
                    type="password"
                    value={senha}
                    onChange={(e) => setSenha(e.target.value)}
                    className="pl-9"
                    autoComplete="new-password"
                    autoFocus
                  />
                </div>
              </div>
              <div>
                <Label htmlFor="confirmar-senha">Confirmar nova senha</Label>
                <div className="relative mt-1.5">
                  <Lock className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
                  <Input
                    id="confirmar-senha"
                    type="password"
                    value={confirmacao}
                    onChange={(e) => setConfirmacao(e.target.value)}
                    className="pl-9"
                    autoComplete="new-password"
                  />
                </div>
              </div>
              <Button type="submit" className="w-full gap-2" disabled={enviando}>
                {enviando && <Loader2 className="h-4 w-4 animate-spin" />}
                Salvar nova senha
              </Button>
            </form>
          </>
        )}
      </main>
    </div>
  );
}
