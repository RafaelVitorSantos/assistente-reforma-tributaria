export const TEXTO_AVISO_LEGAL =
  "Apoio à decisão. Não substitui parecer de profissional contábil/jurídico.";

/** Aviso fixo e discreto exigido em todas as telas. */
export function AvisoLegal() {
  return (
    <footer
      role="contentinfo"
      className="sticky bottom-0 border-t bg-background/95 px-4 py-2 text-center text-xs text-muted-foreground backdrop-blur"
    >
      {TEXTO_AVISO_LEGAL}
    </footer>
  );
}
