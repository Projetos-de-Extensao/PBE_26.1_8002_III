import { create } from "zustand";
import { getAccessToken, getRefreshToken, setTokens, clearTokens } from "@/lib/api/client";
import { auth } from "@/lib/api/endpoints";

export type Role = "aluno" | "secretaria" | "coordenador";

export interface AuthUser {
  id: number;
  username: string; // matrícula
  nome: string;
  email: string;
  role: Role;
  /** Aceitou a versão vigente dos termos de uso e privacidade. */
  aceiteTermos: boolean;
}

/** Página inicial de cada perfil. */
export function homeForRole(role: Role): string {
  if (role === "aluno") return "/dashboard/aluno";
  if (role === "coordenador") return "/inbox/coordenador";
  return "/inbox/avaliador";
}

interface AppState {
  user: AuthUser | null;
  isAuthenticated: boolean;
  /** true enquanto a sessão salva ainda está sendo restaurada (evita redirecionar no F5). */
  isHydrating: boolean;

  setAuth: (user: AuthUser, access: string, refresh: string) => void;
  setUser: (user: AuthUser) => void;
  logout: () => void;
  hydrateFromToken: () => Promise<void>;
}

export const useAppStore = create<AppState>()((set, get) => ({
  user: null,
  isAuthenticated: !!getAccessToken(),
  isHydrating: true,

  setAuth: (user, access, refresh) => {
    setTokens(access, refresh);
    set({ user, isAuthenticated: true, isHydrating: false });
  },

  setUser: (user) => {
    set({ user });
  },

  logout: () => {
    const refresh = getRefreshToken();
    // Best-effort blacklist — don't block on failure
    if (refresh) {
      fetch(`${import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000"}/auth/logout/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh }),
      }).catch(() => {});
    }
    clearTokens();
    set({ user: null, isAuthenticated: false });
  },

  hydrateFromToken: async () => {
    const token = getAccessToken();
    if (!token) {
      set({ user: null, isAuthenticated: false, isHydrating: false });
      return;
    }
    try {
      const me = await auth.me();
      const role = me.role.toLowerCase() as Role;
      set({
        isAuthenticated: true,
        isHydrating: false,
        user: {
          id: me.id,
          username: me.matricula,
          nome: me.nome,
          email: me.email,
          role,
          aceiteTermos: me.aceite_lgpd,
        },
      });
    } catch {
      // Token is invalid or expired — clear state
      clearTokens();
      set({ user: null, isAuthenticated: false, isHydrating: false });
    }
  },
}));
