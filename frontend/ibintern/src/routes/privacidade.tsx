import { createFileRoute, Link } from "@tanstack/react-router";
import type { ReactNode } from "react";
import { ArrowLeft } from "lucide-react";
import { homeForRole, useAppStore } from "@/store/app-store";

/** Versão exibida; deve acompanhar LGPD_VERSAO_TERMOS da API. */
const VERSAO = "2026.1";

export const Route = createFileRoute("/privacidade")({
  head: () => ({
    meta: [
      { title: "Privacidade e Termos de Uso — Ibmec Estágios" },
      {
        name: "description",
        content: "Como o sistema de estágios do Ibmec trata os seus dados pessoais.",
      },
    ],
  }),
  component: PrivacidadePage,
});

function Secao({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <section className="space-y-2">
      <h2 className="font-display text-lg font-semibold text-primary">{titulo}</h2>
      <div className="space-y-2 text-sm leading-relaxed text-foreground/90">{children}</div>
    </section>
  );
}

function PrivacidadePage() {
  const user = useAppStore((s) => s.user);
  const voltar = user ? homeForRole(user.role) : "/";

  return (
    <div className="min-h-screen bg-background">
      <header className="border-b bg-card">
        <div className="mx-auto flex h-14 max-w-3xl items-center justify-between px-4">
          <img src="/logo.png" alt="IbIntern" className="h-7 object-contain" />
          <Link
            to={voltar}
            className="inline-flex items-center gap-1.5 text-sm text-muted-foreground hover:text-foreground"
          >
            <ArrowLeft className="h-4 w-4" /> Voltar
          </Link>
        </div>
      </header>

      <main id="conteudo" className="mx-auto max-w-3xl space-y-8 px-4 py-10">
        <div className="border-b pb-6">
          <p className="text-xs font-semibold uppercase tracking-wider text-brand-gold-strong">
            Versão {VERSAO}
          </p>
          <h1 className="mt-1 font-display text-2xl font-semibold text-primary">
            Termos de Uso e Política de Privacidade
          </h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Este documento explica quais dados pessoais o sistema de gestão de estágios obrigatórios
            do Ibmec usa, para quê, com quem compartilha e como você exerce os seus direitos, de
            acordo com a Lei Geral de Proteção de Dados (Lei nº 13.709/2018).
          </p>
        </div>

        <Secao titulo="1. Para que o sistema existe">
          <p>
            O sistema organiza o envio, a análise e o acompanhamento dos documentos do estágio
            obrigatório (Termo de Compromisso de Estágio, plano de atividades e relatórios),
            conforme a Lei do Estágio (Lei nº 11.788/2008) e as regras acadêmicas do Ibmec.
          </p>
        </Secao>

        <Secao titulo="2. Quais dados usamos">
          <ul className="list-disc space-y-1 pl-5">
            <li>
              <strong>Cadastro:</strong> nome, matrícula, e-mail institucional, CPF, unidade, curso
              e período.
            </li>
            <li>
              <strong>Condição de PCD</strong> (dado pessoal sensível), quando informada: usada só
              para aplicar a regra legal sobre a duração máxima do estágio.
            </li>
            <li>
              <strong>Grade horária de aulas:</strong> para verificar se o horário do estágio
              conflita com as aulas.
            </li>
            <li>
              <strong>Documentos do estágio:</strong> contrato, relatórios e os dados extraídos
              deles (empresa, CNPJ, datas, apólice de seguro, assinaturas e horários).
            </li>
            <li>
              <strong>Avaliações:</strong> pareceres, justificativas e datas das análises da
              Secretaria e da Coordenação.
            </li>
            <li>
              <strong>Registros de acesso:</strong> data, ação realizada e endereço IP, para
              segurança e auditoria.
            </li>
          </ul>
        </Secao>

        <Secao titulo="3. Quem tem acesso">
          <ul className="list-disc space-y-1 pl-5">
            <li>Você vê apenas os seus próprios dados e processos.</li>
            <li>A Secretaria acessa os processos de todos os alunos para validar os contratos.</li>
            <li>A Coordenação acessa apenas os alunos dos cursos da sua área.</li>
          </ul>
        </Secao>

        <Secao titulo="4. Compartilhamento com outros serviços">
          <ul className="list-disc space-y-1 pl-5">
            <li>
              <strong>Leitura automática de documentos:</strong> quando ativada, o texto do contrato
              e do relatório é enviado ao serviço de inteligência artificial Google Gemini para
              extrair as informações e conferir as regras. Antes do envio, o sistema remove CPF e
              e-mails do texto.
            </li>
            <li>
              <strong>E-mail:</strong> um provedor de e-mail é usado para enviar avisos sobre o
              andamento do processo.
            </li>
            <li>
              <strong>Hospedagem:</strong> os dados ficam em servidores de banco de dados e de
              aplicação contratados pela instituição.
            </li>
          </ul>
          <p>Seus dados não são vendidos nem usados para publicidade.</p>
        </Secao>

        <Secao titulo="5. Segurança">
          <ul className="list-disc space-y-1 pl-5">
            <li>Senhas guardadas com criptografia (hash Argon2), nunca em texto.</li>
            <li>Acesso por perfil: cada pessoa só vê o que precisa para a sua função.</li>
            <li>Bloqueio temporário após tentativas de login sem sucesso.</li>
            <li>
              Registro de auditoria de acessos e decisões, que não pode ser apagado pelo sistema.
            </li>
            <li>CPF, e-mail e credenciais são mascarados nos registros técnicos (logs).</li>
          </ul>
        </Secao>

        <Secao titulo="6. Por quanto tempo guardamos">
          <p>
            Os dados ficam guardados enquanto forem necessários para o acompanhamento do estágio e
            para o cumprimento das obrigações legais e acadêmicas da instituição.{" "}
            <span className="rounded bg-brand-gold-soft px-1 text-brand-gold-strong">
              [Prazo de guarda a ser definido pela instituição]
            </span>
          </p>
        </Secao>

        <Secao titulo="7. Seus direitos">
          <p>Você pode, a qualquer momento:</p>
          <ul className="list-disc space-y-1 pl-5">
            <li>
              <strong>Ver e baixar seus dados:</strong> em <em>Meu perfil → Baixar meus dados</em>,
              você recebe um arquivo com tudo o que o sistema guarda sobre você.
            </li>
            <li>
              <strong>Corrigir dados:</strong> peça a correção à Secretaria do seu curso.
            </li>
            <li>
              <strong>Tirar dúvidas ou fazer solicitações</strong> sobre o tratamento dos seus dados
              com o encarregado de proteção de dados da instituição:{" "}
              <span className="rounded bg-brand-gold-soft px-1 text-brand-gold-strong">
                [contato do encarregado a ser informado pela instituição]
              </span>
            </li>
          </ul>
        </Secao>

        <Secao titulo="8. Mudanças neste documento">
          <p>
            Quando este documento mudar, o sistema pedirá que você leia e aceite a nova versão no
            próximo acesso.
          </p>
        </Secao>
      </main>
    </div>
  );
}
