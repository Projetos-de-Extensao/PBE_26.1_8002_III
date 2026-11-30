import { expect, test } from "@playwright/test";
import { abrir, entrar } from "./helpers";

test.describe("Login", () => {
  test("senha errada mostra a mensagem sem sair da tela", async ({ page }) => {
    await abrir(page, "/");
    await page.getByLabel("Matrícula").fill("sec01");
    await page.getByLabel("Senha", { exact: true }).fill("senha-errada");
    await page.getByRole("button", { name: "Entrar", exact: true }).click();
    await expect(page.getByText("Matrícula ou senha inválidos.")).toBeVisible();
    await expect(page).toHaveURL(/\/$/);
  });

  test("esqueci minha senha responde sem revelar se a matrícula existe", async ({ page }) => {
    await abrir(page, "/");
    await page.getByRole("button", { name: "Esqueci minha senha" }).click();
    await page.getByLabel("Matrícula").fill("matricula-que-nao-existe");
    await page.getByRole("button", { name: "Enviar link" }).click();
    await expect(page.getByRole("heading", { name: "Verifique seu e-mail" })).toBeVisible();
  });

  test("a política de privacidade é pública", async ({ page }) => {
    await abrir(page, "/privacidade");
    await expect(
      page.getByRole("heading", { name: "Termos de Uso e Política de Privacidade" }),
    ).toBeVisible();
  });
});

test.describe("Aluno", () => {
  test("vê o próximo passo e não acessa telas da Secretaria", async ({ page }) => {
    await entrar(page, "aluno01");
    await expect(page).toHaveURL(/\/dashboard\/aluno/);
    await expect(page.getByRole("region", { name: "Próximo passo" }).first()).toBeVisible();

    await page.goto("/alunos");
    await expect(page).toHaveURL(/\/dashboard\/aluno/);

    await page.goto("/dashboards");
    await expect(page).toHaveURL(/\/dashboard\/aluno/);
  });

  test("recarregar a página mantém o usuário na mesma tela", async ({ page }) => {
    await entrar(page, "aluno01");
    await page.goto("/perfil");
    await page.reload();
    await expect(page).toHaveURL(/\/perfil/);
    await expect(page.getByRole("button", { name: "Baixar meus dados" })).toBeVisible();
  });
});

test.describe("Secretaria", () => {
  test("abre os contratos e os indicadores", async ({ page }) => {
    await entrar(page, "sec01");
    await expect(page).toHaveURL(/\/inbox\/avaliador/);
    await expect(page.getByRole("heading", { name: "Contratos", level: 1 })).toBeVisible();
    await expect(page.getByRole("tab", { name: /Aguardando análise/ })).toHaveAttribute(
      "aria-selected",
      "true",
    );

    await page.getByRole("link", { name: "Indicadores" }).click();
    await expect(page.getByRole("heading", { name: "Indicadores", level: 1 })).toBeVisible();
    await expect(page.getByText("Alunos estagiando").first()).toBeVisible();
  });

  test("indicadores: abas e filtros ficam no endereço e sobrevivem ao F5", async ({ page }) => {
    await entrar(page, "sec01");
    await abrir(page, "/dashboards");
    await expect(page.getByRole("tab", { name: "Resumo" })).toHaveAttribute(
      "aria-selected",
      "true",
    );

    await page.getByRole("tab", { name: "Processos" }).click();
    await expect(page).toHaveURL(/aba=processos/);
    await expect(page.getByText("Empresas com mais estagiários")).toBeVisible();

    await page.getByLabel("Unidade").click();
    await page.getByRole("option", { name: "Barra" }).click();
    await expect(page).toHaveURL(/unidade=barra/);
    await expect(page.getByText("Mostrando apenas:")).toBeVisible();

    await page.reload();
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("tab", { name: "Processos" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await expect(page.getByText("Mostrando apenas:")).toBeVisible();

    await page.getByRole("button", { name: "Limpar filtros" }).click();
    await expect(page).not.toHaveURL(/unidade=/);
  });

  test("lista de alunos com filtro por situação", async ({ page }) => {
    await entrar(page, "sec01");
    await page.getByRole("link", { name: "Alunos" }).click();
    await expect(page.getByRole("heading", { name: "Alunos", level: 1 })).toBeVisible();
    await page.getByRole("tab", { name: /Sem processo/ }).click();
    await expect(page.getByRole("tab", { name: /Sem processo/ })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });
});

test.describe("Coordenação", () => {
  test("abre a fila de relatórios", async ({ page }) => {
    await entrar(page, "coord01");
    await expect(page).toHaveURL(/\/inbox\/coordenador/);
    await expect(page.getByRole("heading", { name: "Relatórios", level: 1 })).toBeVisible();
  });
});
