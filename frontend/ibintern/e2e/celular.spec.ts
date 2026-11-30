import { expect, test } from "@playwright/test";
import { entrar } from "./helpers";

test("no celular o menu abre pelo botão e leva às telas", async ({ page }) => {
  await entrar(page, "sec01");
  await page.getByRole("button", { name: "Abrir menu" }).click();
  await page.getByRole("dialog").getByRole("link", { name: "Alunos" }).click();
  await expect(page).toHaveURL(/\/alunos/);
  await expect(page.getByRole("heading", { name: "Alunos", level: 1 })).toBeVisible();
});
