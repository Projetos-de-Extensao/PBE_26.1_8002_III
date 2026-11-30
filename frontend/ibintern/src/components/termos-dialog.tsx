import { useState } from "react";
import { Link } from "@tanstack/react-router";
import { Loader2, ShieldCheck } from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { auth } from "@/lib/api/endpoints";
import { useAppStore } from "@/store/app-store";

/**
 * Aceite obrigatório dos Termos de Uso e da Política de Privacidade (LGPD).
 * Aparece no primeiro acesso e sempre que uma nova versão dos termos é publicada.
 */
export function TermosDialog() {
  const user = useAppStore((s) => s.user);
  const setUser = useAppStore((s) => s.setUser);
  const logout = useAppStore((s) => s.logout);
  const [concordo, setConcordo] = useState(false);
  const [enviando, setEnviando] = useState(false);

  if (!user || user.aceiteTermos) return null;

  async function aceitar() {
    if (!user) return;
    setEnviando(true);
    try {
      await auth.aceitarTermos();
      setUser({ ...user, aceiteTermos: true });
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "Não foi possível registrar o aceite.");
    } finally {
      setEnviando(false);
    }
  }

  return (
    <Dialog open>
      <DialogContent
        className="sm:max-w-lg max-h-[90vh] overflow-y-auto [&>button]:hidden"
        onEscapeKeyDown={(e) => e.preventDefault()}
        onPointerDownOutside={(e) => e.preventDefault()}
      >
        <DialogHeader>
          <div className="mb-2 flex h-10 w-10 items-center justify-center rounded-md bg-brand-gold-soft text-brand-gold-strong">
            <ShieldCheck className="h-5 w-5" />
          </div>
          <DialogTitle>Termos de uso e privacidade</DialogTitle>
          <DialogDescription>
            Antes de continuar, leia como seus dados são usados neste sistema.
          </DialogDescription>
        </DialogHeader>

        <ul className="space-y-2 text-sm text-foreground/90">
          <li>
            Usamos seus dados de cadastro e os documentos de estágio apenas para analisar e
            acompanhar o seu estágio obrigatório.
          </li>
          <li>
            Os documentos podem ser lidos por um serviço de inteligência artificial para extrair
            datas e informações do contrato. CPF e e-mail são removidos antes do envio.
          </li>
          <li>Cada acesso e cada avaliação ficam registrados para segurança e auditoria.</li>
          <li>
            Você pode baixar todos os seus dados a qualquer momento em <strong>Meu perfil</strong>.
          </li>
        </ul>

        <div className="flex items-start gap-3 rounded-md border p-3 text-sm">
          <Checkbox
            id="aceite-termos"
            checked={concordo}
            onCheckedChange={(v) => setConcordo(v === true)}
            className="mt-0.5"
          />
          <label htmlFor="aceite-termos" className="cursor-pointer">
            Li e concordo com os{" "}
            <Link to="/privacidade" target="_blank" className="font-medium text-primary underline">
              Termos de Uso e a Política de Privacidade
            </Link>
            .
          </label>
        </div>

        <DialogFooter className="gap-2 sm:gap-0">
          <Button variant="ghost" onClick={() => logout()} disabled={enviando}>
            Sair
          </Button>
          <Button onClick={aceitar} disabled={!concordo || enviando}>
            {enviando && <Loader2 className="h-4 w-4 animate-spin" />}
            Aceitar e continuar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
