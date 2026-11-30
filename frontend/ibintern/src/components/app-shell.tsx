import { Link, Outlet, useNavigate, useRouterState } from "@tanstack/react-router";
import { useEffect, useState, type ReactNode } from "react";
import {
  BarChart3,
  ClipboardCheck,
  FileCheck2,
  History,
  LayoutDashboard,
  Loader2,
  LogOut,
  Menu,
  PanelLeft,
  PanelLeftOpen,
  ShieldCheck,
  UserRound,
  Users,
} from "lucide-react";
import { homeForRole, useAppStore, type Role } from "@/store/app-store";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { TermosDialog } from "@/components/termos-dialog";

interface NavItem {
  to: string;
  label: string;
  /** Texto curto que explica a tela (aparece como dica no menu). */
  dica: string;
  icon: React.ComponentType<{ className?: string }>;
  roles: Role[];
}

const NAV: NavItem[] = [
  {
    to: "/dashboard/aluno",
    label: "Meu estágio",
    dica: "Acompanhe seu processo e envie documentos",
    icon: LayoutDashboard,
    roles: ["aluno"],
  },
  {
    to: "/inbox/avaliador",
    label: "Contratos",
    dica: "Contratos (TCE) para validar",
    icon: FileCheck2,
    roles: ["secretaria"],
  },
  {
    to: "/inbox/coordenador",
    label: "Relatórios",
    dica: "Relatórios de estágio para avaliar",
    icon: ClipboardCheck,
    roles: ["coordenador"],
  },
  {
    to: "/alunos",
    label: "Alunos",
    dica: "Cadastro e situação dos alunos",
    icon: Users,
    roles: ["secretaria", "coordenador"],
  },
  {
    to: "/historico",
    label: "Minhas avaliações",
    dica: "Tudo o que você já avaliou",
    icon: History,
    roles: ["secretaria", "coordenador"],
  },
  {
    to: "/dashboards",
    label: "Indicadores",
    dica: "Números do estágio dos alunos",
    icon: BarChart3,
    roles: ["secretaria", "coordenador"],
  },
];

export const ROLE_LABEL: Record<Role, string> = {
  aluno: "Aluno",
  secretaria: "Secretaria",
  coordenador: "Coordenação",
};

function iniciais(nome: string): string {
  const partes = nome.trim().split(/\s+/);
  const primeira = partes[0]?.[0] ?? "";
  const ultima = partes.length > 1 ? partes[partes.length - 1][0] : (partes[0]?.[1] ?? "");
  return (primeira + ultima).toUpperCase();
}

function NavLinks({
  items,
  pathname,
  collapsed = false,
  onNavigate,
}: {
  items: NavItem[];
  pathname: string;
  collapsed?: boolean;
  onNavigate?: () => void;
}) {
  return (
    <nav aria-label="Menu principal" className="space-y-1">
      {items.map((it) => {
        const active = pathname.startsWith(it.to);
        const Icon = it.icon;
        return (
          <Link
            key={it.to}
            to={it.to}
            onClick={onNavigate}
            aria-current={active ? "page" : undefined}
            title={collapsed ? it.label : it.dica}
            className={`relative flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors ${
              collapsed ? "justify-center" : ""
            } ${
              active
                ? "bg-primary text-primary-foreground"
                : "text-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
            }`}
          >
            {active && (
              <span
                aria-hidden
                className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-brand-gold"
              />
            )}
            <Icon className="h-4 w-4 shrink-0" />
            {!collapsed && <span className="truncate">{it.label}</span>}
          </Link>
        );
      })}
    </nav>
  );
}

/**
 * Layout das páginas autenticadas.
 * `roles` restringe a página a determinados perfis: quem não tem acesso volta para a sua página inicial.
 */
export function AppShell({ children, roles }: { children?: ReactNode; roles?: Role[] }) {
  const user = useAppStore((s) => s.user);
  const isHydrating = useAppStore((s) => s.isHydrating);
  const logout = useAppStore((s) => s.logout);
  const navigate = useNavigate();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const [collapsed, setCollapsed] = useState(false);
  const [menuAberto, setMenuAberto] = useState(false);

  const semPermissao = !!user && !!roles && !roles.includes(user.role);

  useEffect(() => {
    if (isHydrating) return;
    if (!user) navigate({ to: "/" });
    else if (semPermissao) navigate({ to: homeForRole(user.role) });
  }, [user, isHydrating, semPermissao, navigate]);

  if (isHydrating) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background" role="status">
        <Loader2 className="h-6 w-6 animate-spin text-muted-foreground" />
        <span className="sr-only">Carregando…</span>
      </div>
    );
  }

  if (!user || semPermissao) return null;

  const items = NAV.filter((n) => n.roles.includes(user.role));
  const nome = user.nome || user.username;
  const sair = () => {
    logout();
    navigate({ to: "/" });
  };

  const rodapeConta = (compacto: boolean) => (
    <div className="border-t p-3 flex flex-col gap-1">
      <Link
        to="/perfil"
        onClick={() => setMenuAberto(false)}
        title={compacto ? `${nome} — meu perfil` : "Meu perfil"}
        aria-current={pathname.startsWith("/perfil") ? "page" : undefined}
        className={`flex items-center gap-3 rounded-md p-2 hover:bg-sidebar-accent transition-colors ${
          compacto ? "justify-center" : ""
        } ${pathname.startsWith("/perfil") ? "bg-sidebar-accent" : ""}`}
      >
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground text-xs font-semibold">
          {iniciais(nome)}
        </div>
        {!compacto && (
          <div className="min-w-0">
            <p className="text-sm font-medium leading-tight truncate">{nome}</p>
            <p className="text-xs text-muted-foreground leading-tight truncate">
              {ROLE_LABEL[user.role]} · Meu perfil
            </p>
          </div>
        )}
      </Link>
      {!compacto && (
        <Link
          to="/privacidade"
          onClick={() => setMenuAberto(false)}
          className="flex items-center gap-2 rounded-md px-2 py-1.5 text-xs text-muted-foreground hover:text-foreground"
        >
          <ShieldCheck className="h-3.5 w-3.5" /> Privacidade e seus dados
        </Link>
      )}
      <Button
        variant="ghost"
        size="sm"
        className={`w-full gap-2 text-muted-foreground hover:text-foreground ${compacto ? "justify-center px-0" : "justify-start"}`}
        onClick={sair}
        title={compacto ? "Sair" : undefined}
      >
        <LogOut className="h-4 w-4 shrink-0" />
        {!compacto && <span>Sair</span>}
      </Button>
    </div>
  );

  return (
    <div className="flex min-h-screen w-full bg-background">
      <a
        href="#conteudo"
        className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:rounded-md focus:bg-primary focus:px-3 focus:py-2 focus:text-sm focus:text-primary-foreground"
      >
        Pular para o conteúdo
      </a>

      <aside
        className={`hidden md:flex sticky top-0 h-screen shrink-0 flex-col border-r bg-sidebar transition-all duration-300 ${collapsed ? "w-16" : "w-60"}`}
      >
        <div
          className={`flex border-b h-16 ${collapsed ? "items-center justify-center px-0" : "items-center justify-between pl-5 pr-2"}`}
        >
          {collapsed ? (
            <button
              onClick={() => setCollapsed(false)}
              title="Expandir menu"
              aria-label="Expandir menu"
              className="group relative flex h-10 w-10 items-center justify-center rounded-md transition-colors hover:bg-sidebar-accent"
            >
              <img
                src="/logo-barra-colapsada.png"
                alt=""
                className="h-7 w-7 object-contain transition-opacity duration-200 group-hover:opacity-0"
              />
              <PanelLeftOpen className="absolute h-5 w-5 text-foreground/80 opacity-0 transition-opacity duration-200 group-hover:opacity-100" />
            </button>
          ) : (
            <>
              <Link to={homeForRole(user.role)} aria-label="Ir para a página inicial">
                <img src="/logo.png" alt="IbIntern" className="h-8 object-contain" />
              </Link>
              <Button
                variant="ghost"
                size="icon"
                onClick={() => setCollapsed(true)}
                title="Recolher menu"
                aria-label="Recolher menu"
              >
                <PanelLeft className="h-5 w-5 text-foreground/70" />
              </Button>
            </>
          )}
        </div>
        <div className="flex-1 overflow-y-auto px-3 py-4">
          {!collapsed && (
            <p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              {ROLE_LABEL[user.role]}
            </p>
          )}
          <NavLinks items={items} pathname={pathname} collapsed={collapsed} />
        </div>
        {rodapeConta(collapsed)}
      </aside>

      <div className="flex-1 flex flex-col min-w-0">
        {/* Cabeçalho e menu no celular */}
        <header className="md:hidden sticky top-0 z-30 flex items-center justify-between border-b bg-card h-14 px-3">
          <Sheet open={menuAberto} onOpenChange={setMenuAberto}>
            <SheetTrigger asChild>
              <Button variant="ghost" size="icon" aria-label="Abrir menu">
                <Menu className="h-5 w-5" />
              </Button>
            </SheetTrigger>
            <SheetContent side="left" className="w-72 p-0 flex flex-col">
              <SheetTitle className="flex h-14 items-center border-b px-5">
                <img src="/logo.png" alt="IbIntern" className="h-7 object-contain" />
              </SheetTitle>
              <div className="flex-1 overflow-y-auto px-3 py-4">
                <NavLinks
                  items={items}
                  pathname={pathname}
                  onNavigate={() => setMenuAberto(false)}
                />
              </div>
              {rodapeConta(false)}
            </SheetContent>
          </Sheet>
          <Link to={homeForRole(user.role)} aria-label="Ir para a página inicial">
            <img src="/logo.png" alt="IbIntern" className="h-7 object-contain" />
          </Link>
          <Link
            to="/perfil"
            aria-label="Meu perfil"
            className="flex h-9 w-9 items-center justify-center rounded-full bg-primary text-primary-foreground text-xs font-semibold"
          >
            {iniciais(nome)}
          </Link>
        </header>
        <main id="conteudo" className="flex-1 min-w-0">
          {children ?? <Outlet />}
        </main>
      </div>

      <TermosDialog />
    </div>
  );
}

export function PageHeader({
  title,
  description,
  action,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-4 mb-6 pb-5 border-b">
      <div>
        <h1 className="font-display text-2xl font-semibold tracking-tight text-primary">{title}</h1>
        {description && <p className="text-sm text-muted-foreground mt-1">{description}</p>}
      </div>
      {action}
    </div>
  );
}

const STATUS_LABELS: Record<string, string> = {
  // Processo
  aberto: "Aberto",
  pendente: "Pendente",
  em_andamento: "Em Andamento",
  reprovado: "Reprovado",
  concluido: "Concluído",
  cancelado: "Cancelado",
  // Contrato
  analise_sec: "Análise Secretaria",
  aprovado: "Aprovado",
  // Relatório
  aguardando_validacao: "Aguardando Validação",
  analise_coord: "Análise Coordenação",
};

const STATUS_STYLES: Record<string, string> = {
  pendente: "bg-card-alt text-foreground/70 border-border",
  aberto: "bg-card-alt text-foreground/70 border-border",
  aguardando_validacao: "bg-card-alt text-foreground/70 border-border",
  em_andamento: "bg-primary/10 text-primary border-primary/20",
  analise_sec: "bg-primary/10 text-primary border-primary/20",
  analise_coord: "bg-primary/10 text-primary border-primary/20",
  aprovado: "bg-success text-success-foreground border-success/30",
  concluido: "bg-success text-success-foreground border-success/30",
  reprovado: "bg-destructive/10 text-destructive border-destructive/20",
  cancelado: "bg-destructive/10 text-destructive border-destructive/20",
};

export function StatusBadge({ status }: { status: string }) {
  const label = STATUS_LABELS[status] ?? status;
  const style = STATUS_STYLES[status] ?? "bg-muted text-muted-foreground";
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${style}`}
    >
      {label}
    </span>
  );
}
