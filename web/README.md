# web — interface do ChatRT

Next.js 16 (App Router, Cache Components) + Tailwind 4 + shadcn/ui (base-ui).

```bash
npm install
npm run dev        # http://localhost:3000 (API_URL padrão: http://localhost:8000)
npm test           # vitest
npm run typecheck
npm run lint
```

`API_URL` é lida **em runtime** pelo servidor Next (não é `NEXT_PUBLIC_`), então a mesma imagem
serve qualquer ambiente.
