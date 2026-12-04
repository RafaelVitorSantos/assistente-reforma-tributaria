"""Contexto TLS das coletas: bundle do sistema + a raiz ISRG Root YR (Let's Encrypt).

O Portal Nacional da NF-e passou a usar a hierarquia nova da Let's Encrypt (YR2, raiz "ISRG Root
YR", válida de 03/09/2025 a 02/09/2045), que os bundles de certificados mais antigos (inclusive o
da imagem `python:3.12-slim` do Debian 13 em 04/12/2026) ainda não trazem. A raiz foi baixada de
https://letsencrypt.org/certs/gen-y/root-yr.pem e conferida contra a cadeia do portal
(`openssl verify`). SHA-256 da raiz:
E5:7B:7E:6F:15:0C:41:91:02:E8:D5:C0:55:72:9F:F9:67:B9:D1:A8:29:BF:00:CE:C8:9C:A6:04:EB:F4:A8:6F.
A verificação do certificado continua ligada: só se acrescenta uma raiz pública conhecida.
Quando o bundle do sistema passar a incluí-la, este arquivo pode sair.
"""

from __future__ import annotations

import ssl
from functools import lru_cache
from pathlib import Path

RAIZ_ISRG_YR = Path(__file__).with_name("certs") / "isrg-root-yr.pem"


@lru_cache(maxsize=1)
def contexto() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(cafile=str(RAIZ_ISRG_YR))
    return ctx
