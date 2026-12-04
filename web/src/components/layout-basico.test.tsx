import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { AvisoLegal, TEXTO_AVISO_LEGAL } from "./aviso-legal";
import { ThemeProvider } from "./theme-provider";
import { ThemeToggle } from "./theme-toggle";

describe("AvisoLegal", () => {
  it("mostra o aviso obrigatório como landmark de rodapé", () => {
    render(<AvisoLegal />);
    expect(screen.getByRole("contentinfo")).toHaveTextContent(TEXTO_AVISO_LEGAL);
    expect(TEXTO_AVISO_LEGAL).toBe(
      "Apoio à decisão. Não substitui parecer de profissional contábil/jurídico.",
    );
  });
});

describe("ThemeToggle", () => {
  it("alterna o tema pelo teclado e atualiza o rótulo acessível", async () => {
    const user = userEvent.setup();
    render(
      <ThemeProvider>
        <ThemeToggle />
      </ThemeProvider>,
    );
    // o tema padrão é o escuro; o botão oferece o claro
    const botao = screen.getByRole("button", { name: "Ativar modo claro" });
    expect(document.documentElement).toHaveClass("dark");
    botao.focus();
    await user.keyboard("{Enter}");
    expect(screen.getByRole("button", { name: "Ativar modo escuro" })).toBeInTheDocument();
    expect(document.documentElement).not.toHaveClass("dark");
  });
});
