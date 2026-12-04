"""A raiz fixada é a ISRG Root YR (fingerprint conferido) e entra no contexto TLS."""

import hashlib
import ssl

from chatrt_ingest.fontes.tls import RAIZ_ISRG_YR, contexto

SHA256 = "E57B7E6F150C419102E8D5C055729FF967B9D1A829BF00CEC89CA604EBF4A86F"


def test_raiz_fixada_tem_o_fingerprint_publicado() -> None:
    der = ssl.PEM_cert_to_DER_cert(RAIZ_ISRG_YR.read_text(encoding="ascii"))
    assert hashlib.sha256(der).hexdigest().upper() == SHA256


def test_contexto_verifica_certificado_e_nome() -> None:
    ctx = contexto()
    assert ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname is True
