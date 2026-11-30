import { expect, type Page } from "@playwright/test";

/** Senha das contas criadas pelo seed.py (ambiente de testes). */
export const SENHA_SEED = "senha123";

/**
 * Abre uma página e espera o React assumir a página renderizada no servidor
 * (antes disso, digitar nos campos não tem efeito).
 */
export async function abrir(page: Page, caminho: string) {
  await page.goto(caminho);
  await page.waitForLoadState("networkidle");
}

/** Faz login pelo formulário e aceita os termos, se forem pedidos. */
export async function entrar(page: Page, matricula: string, senha = SENHA_SEED) {
  await abrir(page, "/");
  await page.getByLabel("Matrícula").fill(matricula);
  await page.getByLabel("Senha", { exact: true }).fill(senha);
  await page.getByRole("button", { name: "Entrar", exact: true }).click();
  await expect(page).not.toHaveURL(/\/$/);

  const termos = page.getByRole("dialog", { name: "Termos de uso e privacidade" });
  if (await termos.isVisible({ timeout: 2_000 }).catch(() => false)) {
    await termos.getByRole("checkbox").check();
    await termos.getByRole("button", { name: "Aceitar e continuar" }).click();
    await expect(termos).toBeHidden();
  }
}
