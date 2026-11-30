import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useAppStore } from "@/store/app-store";

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children, to }: { children: React.ReactNode; to: string }) => (
    <a href={to}>{children}</a>
  ),
}));

const aceitarTermos = vi.fn(async () => ({ detail: "ok" }));
vi.mock("@/lib/api/endpoints", () => ({ auth: { aceitarTermos: () => aceitarTermos() } }));

import { TermosDialog } from "./termos-dialog";

const usuario = {
  id: 1,
  username: "aluno01",
  nome: "Aluno Teste",
  email: "aluno@ibmec.edu.br",
  role: "aluno" as const,
  aceiteTermos: false,
};

describe("TermosDialog", () => {
  beforeEach(() => {
    aceitarTermos.mockClear();
    useAppStore.setState({ user: usuario, isHydrating: false });
  });

  it("não aparece para quem já aceitou os termos", () => {
    useAppStore.setState({ user: { ...usuario, aceiteTermos: true } });
    render(<TermosDialog />);
    expect(screen.queryByText("Termos de uso e privacidade")).not.toBeInTheDocument();
  });

  it("só libera o botão depois de marcar a concordância e registra o aceite", async () => {
    render(<TermosDialog />);
    const botao = screen.getByRole("button", { name: "Aceitar e continuar" });
    expect(botao).toBeDisabled();

    await userEvent.click(screen.getByRole("checkbox"));
    expect(botao).toBeEnabled();

    await userEvent.click(botao);
    expect(aceitarTermos).toHaveBeenCalledTimes(1);
    expect(useAppStore.getState().user?.aceiteTermos).toBe(true);
  });
});
