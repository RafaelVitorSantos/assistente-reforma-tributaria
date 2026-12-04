"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { Sidebar } from "@/components/chat/sidebar";

type Menu = { menuVisivel: boolean; abrirMenu: () => void };
const MenuContext = createContext<Menu>({ menuVisivel: false, abrirMenu: () => {} });
/** O botão de menu do cabeçalho do chat aparece quando a barra lateral está fora da tela. */
export const useMenu = () => useContext(MenuContext);

const CHAVE = "chatrt:sidebar-recolhida";

export function AppShell({ children }: { children: React.ReactNode }) {
  const [aberta, setAberta] = useState(false); // gaveta no celular
  const [recolhida, setRecolhida] = useState(false); // desktop

  useEffect(() => {
    // preferência guardada; lida depois da hidratação para não divergir do HTML do servidor
    const salva = window.localStorage.getItem(CHAVE) === "1";
    if (salva) setRecolhida(true); // eslint-disable-line react-hooks/set-state-in-effect
  }, []);

  const recolher = useCallback((valor: boolean) => {
    setRecolhida(valor);
    window.localStorage.setItem(CHAVE, valor ? "1" : "0");
  }, []);

  useEffect(() => {
    if (!aberta) return;
    const esc = (e: KeyboardEvent) => e.key === "Escape" && setAberta(false);
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [aberta]);

  const abrirMenu = useCallback(() => {
    if (window.matchMedia("(min-width: 768px)").matches) recolher(false);
    else setAberta(true);
  }, [recolher]);

  return (
    <MenuContext.Provider value={{ menuVisivel: recolhida, abrirMenu }}>
      <div className="flex h-[calc(100dvh-2.25rem)] overflow-hidden bg-background">
        <Sidebar aberta={aberta} recolhida={recolhida} aoFechar={() => setAberta(false)} aoRecolher={() => recolher(true)} />
        <div className="flex min-w-0 flex-1 flex-col">{children}</div>
      </div>
    </MenuContext.Provider>
  );
}
