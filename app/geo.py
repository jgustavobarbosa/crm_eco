"""Estados brasileiros: normaliza o campo livre "UF/Estado" das oportunidades para a sigla."""
import unicodedata

UFS = {
    "AC": "Acre", "AL": "Alagoas", "AP": "Amapá", "AM": "Amazonas", "BA": "Bahia", "CE": "Ceará",
    "DF": "Distrito Federal", "ES": "Espírito Santo", "GO": "Goiás", "MA": "Maranhão",
    "MT": "Mato Grosso", "MS": "Mato Grosso do Sul", "MG": "Minas Gerais", "PA": "Pará",
    "PB": "Paraíba", "PR": "Paraná", "PE": "Pernambuco", "PI": "Piauí", "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte", "RS": "Rio Grande do Sul", "RO": "Rondônia", "RR": "Roraima",
    "SC": "Santa Catarina", "SP": "São Paulo", "SE": "Sergipe", "TO": "Tocantins",
}


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(text.lower().replace("-", " ").split())


_BY_NAME = {_plain(name): uf for uf, name in UFS.items()}


def uf_of(value: str | None) -> str | None:
    """'GO', 'go', 'Goiás', 'GO - Goiânia' → 'GO'. Devolve None se não reconhecer."""
    if not value:
        return None
    raw = value.strip()
    head = raw[:2].upper()
    if head in UFS and (len(raw) == 2 or not raw[2].isalpha()):
        return head
    plain = _plain(raw)
    if plain in _BY_NAME:
        return _BY_NAME[plain]
    for name, uf in sorted(_BY_NAME.items(), key=lambda x: -len(x[0])):
        if plain.startswith(name):
            return uf
    return None
