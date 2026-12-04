export const TEXTO_AVISO_LEGAL =
  "Apoio à decisão. Não substitui parecer de profissional contábil/jurídico.";

/** Aviso fixo e discreto exigido em todas as telas. */
export function AvisoLegal() {
  return (
    <footer
      role="contentinfo"
      className="sticky bottom-0 flex h-9 shrink-0 items-center justify-center border-t bg-background/95 px-4 text-center text-xs text-muted-foreground backdrop-blur"
    >
      {TEXTO_AVISO_LEGAL}
    </footer>
  );
}
