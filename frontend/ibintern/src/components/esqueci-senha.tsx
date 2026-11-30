import { useState } from "react";
import { Loader2, MailCheck, User } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { auth } from "@/lib/api/endpoints";

/** Pedido de link para criar uma nova senha (fluxo "Esqueci minha senha"). */
export function EsqueciSenha({
  matriculaInicial,
  onVoltar,
}: {
  matriculaInicial: string;
  onVoltar: () => void;
}) {
  const [matricula, setMatricula] = useState(matriculaInicial);
  const [enviando, setEnviando] = useState(false);
  const [enviado, setEnviado] = useState<string | null>(null);

  async function enviar(e: React.FormEvent) {
    e.preventDefault();
    if (!matricula.trim()) {
      toast.error("Informe sua matrícula.");
      return;
    }
    setEnviando(true);
    try {
      const resp = await auth.esqueciSenha(matricula.trim());
      setEnviado(resp.detail);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Não foi possível enviar o link.");
    } finally {
      setEnviando(false);
    }
  }

  if (enviado) {
    return (
      <div>
        <div className="mb-4 flex h-10 w-10 items-center justify-center rounded-md bg-brand-gold-soft text-brand-gold-strong">
          <MailCheck className="h-5 w-5" />
        </div>
        <h2 className="font-display text-2xl font-semibold text-primary mb-2">
          Verifique seu e-mail
        </h2>
        <p className="text-sm text-muted-foreground">{enviado}</p>
        <p className="mt-3 text-sm text-muted-foreground">
          Não recebeu? Confira a caixa de spam ou procure a Secretaria do seu curso.
        </p>
        <Button className="mt-8 w-full" variant="outline" onClick={onVoltar}>
          Voltar para o login
        </Button>
      </div>
    );
  }

  return (
    <div>
      <h2 className="font-display text-2xl font-semibold text-primary mb-2">Esqueci minha senha</h2>
      <p className="text-sm text-muted-foreground mb-8">
        Informe sua matrícula. Enviaremos um link para o seu e-mail institucional para você criar
        uma nova senha.
      </p>
      <form onSubmit={enviar} className="space-y-4">
        <div>
          <Label htmlFor="matricula-recuperar">Matrícula</Label>
          <div className="relative mt-1.5">
            <User className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
            <Input
              id="matricula-recuperar"
              value={matricula}
              onChange={(e) => setMatricula(e.target.value)}
              className="pl-9"
              autoComplete="username"
              autoFocus
            />
          </div>
        </div>
        <Button type="submit" className="w-full gap-2" disabled={enviando}>
          {enviando && <Loader2 className="h-4 w-4 animate-spin" />}
          Enviar link
        </Button>
        <Button type="button" variant="ghost" className="w-full" onClick={onVoltar}>
          Voltar para o login
        </Button>
      </form>
    </div>
  );
}
