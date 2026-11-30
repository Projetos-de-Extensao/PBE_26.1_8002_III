import { QueryClient } from "@tanstack/react-query";
import { createRouter } from "@tanstack/react-router";
import { routeTree } from "./routeTree.gen";

export const getRouter = () => {
  // Evita recarregar a mesma lista a cada troca de aba/janela: em pico de acesso isso
  // multiplica as requisições sem ganho para o usuário. As telas invalidam o cache
  // explicitamente depois de cada envio ou avaliação.
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 30_000,
        refetchOnWindowFocus: false,
        retry: (falhas, erro) => {
          const status = (erro as { status?: number })?.status ?? 0;
          return status >= 500 && falhas < 2;
        },
      },
    },
  });

  const router = createRouter({
    routeTree,
    context: { queryClient },
    scrollRestoration: true,
    defaultPreloadStaleTime: 0,
  });

  return router;
};
