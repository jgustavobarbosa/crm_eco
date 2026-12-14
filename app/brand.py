"""Marca da instalação (white-label): o mesmo código atende empresas diferentes.

Cada instalação escolhe a marca pela variável BRAND (padrão: ecoia). Os dados ficam sempre
no banco daquela instalação; a marca muda só nome, logotipo, cores e textos.
Para uma marca nova: acrescente uma entrada em BRANDS e os arquivos em static/brands/<id>/.
"""
import json
import os
from dataclasses import asdict, dataclass, field
from functools import lru_cache


@dataclass(frozen=True)
class Brand:
    id: str
    company: str                 # nome da empresa ("ECOIA")
    product: str                 # nome do sistema ("CRM ECOIA"), usado em títulos e e-mails
    wordmark: list               # [[texto, "accent" | "ink"], ...]
    symbol: str                  # caminho do símbolo (servido de /static)
    favicon: str
    touch_icon: str
    tagline: str
    symbol_is_letter: bool = False  # True quando o símbolo é a primeira letra do nome (InnovaIA)
    colors: dict = field(default_factory=dict)
    seed_demo: bool = False      # cria o projeto HemoDigital de exemplo no primeiro acesso


BRANDS = {
    "ecoia": Brand(
        id="ecoia", company="ECOIA", product="CRM ECOIA",
        wordmark=[["Eco.", "accent"], ["IA", "ink"], ["360", "accent"]],
        symbol="/brands/ecoia/logo-symbol.svg", favicon="/brands/ecoia/favicon.png",
        touch_icon="/brands/ecoia/apple-touch-icon.png",
        tagline="CRM de oportunidades, execução e prestação de contas dos projetos da ECOIA.",
        colors={"brand": "#2050F3", "brand_d": "#173fd0", "brand_dark": "#3D89F6", "brand_d_dark": "#2f74dd",
                "word": "#2a9cc4", "word_dark": "#52B3D0", "navy": "#030816", "soft": "#e7eefe", "soft_dark": "#0f2550"},
        seed_demo=True,
    ),
    "innovaia": Brand(
        id="innovaia", company="InnovaIA", product="CRM InnovaIA",
        wordmark=[["nnova", "ink"], ["IA", "accent"]],
        symbol="/brands/innovaia/logo-symbol.png", favicon="/brands/innovaia/favicon.png",
        touch_icon="/brands/innovaia/apple-touch-icon.png",
        tagline="CRM de oportunidades, execução e prestação de contas da InnovaIA.",
        symbol_is_letter=True,
        colors={"brand": "#007FAA", "brand_d": "#006a8e", "brand_dark": "#1FB0E0", "brand_d_dark": "#139bc8",
                "word": "#009ACD", "word_dark": "#1FB0E0", "navy": "#05080D", "soft": "#e2f4fb", "soft_dark": "#062a3a"},
    ),
}


@lru_cache
def get_brand() -> Brand:
    key = os.getenv("BRAND", "ecoia").strip().lower() or "ecoia"
    if key not in BRANDS:
        raise RuntimeError(f"BRAND desconhecida: {key}. Opções: {', '.join(BRANDS)}.")
    brand = BRANDS[key]
    overrides = {k: os.getenv(f"BRAND_{k.upper()}", "").strip() for k in ("company", "product", "tagline")}
    overrides = {k: v for k, v in overrides.items() if v}
    if overrides:
        brand = Brand(**(asdict(brand) | overrides))
    return brand


def brand_js(brand: Brand) -> str:
    """Script carregado no <head>: define window.BRAND e já troca título e ícones (sem piscar)."""
    data = json.dumps({k: v for k, v in asdict(brand).items() if k != "seed_demo"}, ensure_ascii=False)
    return (
        f"window.BRAND={data};\n"
        "document.title=window.BRAND.product;\n"
        "(function(b){var i=document.querySelector('link[rel=icon]');if(i)i.href=b.favicon;"
        "var t=document.querySelector('link[rel=apple-touch-icon]');if(t)t.href=b.touch_icon;})(window.BRAND);\n"
    )


def brand_css(brand: Brand) -> str:
    c = brand.colors
    return (
        f":root{{--brand:{c['brand']};--brand-d:{c['brand_d']};--brand-soft:{c['soft']};--word:{c['word']};"
        f"--word-on-dark:{c['word_dark']};--navy:{c['navy']};--c1:{c['brand']};--q5:{c['brand']}}}\n"
        f":root[data-theme=dark]{{--brand:{c['brand_dark']};--brand-d:{c['brand_d_dark']};--brand-soft:{c['soft_dark']};"
        f"--word:{c['word_dark']};--c1:{c['brand_dark']}}}\n"
    )
