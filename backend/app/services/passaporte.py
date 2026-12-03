"""Geração da imagem do Passaporte da Qualidade (seção 17), no visual SDQ26.

A imagem é montada no servidor para que o arquivo baixado seja igual para
todos, independentemente do navegador, e para que os carimbos venham de dados
do banco, não de algo que o cliente possa alterar.

O desenho segue o modelo aprovado da campanha (pacote SDQ26, Passaporte da
Qualidade): fundo azul-marinho, páginas em papel creme e os seis carimbos,
recortados da arte original (``app/recursos/carimbos``).

As fontes são as do pacote, guardadas em ``app/fontes`` (Google Fonts,
licença OFL, com a licença de cada família ao lado): Space Grotesk nos
títulos, números e valores; Inter nos rótulos e no texto; Space Mono nas
linhas de máquina; Caveat na assinatura. Sem esses arquivos, o passaporte sai
com as fontes do sistema.
"""

from __future__ import annotations

import io
import math
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from app.core.armazenamento import caminho_absoluto

Fonte = ImageFont.FreeTypeFont | ImageFont.ImageFont

LARGURA = 1080
ALTURA = 1350

# Identidade SDQ26 (dossiê, seção 8).
MARINHO = (25, 39, 68)
AMARELO = (252, 203, 48)
LARANJA = (254, 143, 51)
PAPEL = (247, 242, 231)
DOURADO = (233, 185, 73)
TINTA = (217, 99, 30)
TINTA_MARINHO = (31, 53, 102)
BRANCO = (255, 255, 255)
BRANCO_SUAVE = (196, 202, 214)
CINZA_PAPEL = (150, 150, 150)

PASTA_CARIMBOS = Path(__file__).resolve().parent.parent / "recursos" / "carimbos"
PASTA_FONTES = Path(__file__).resolve().parent.parent / "fontes"

# Papéis de texto do passaporte, como no desenho do pacote ("Plataforma – Meu
# Passaporte"): arquivo e peso. Inter, Space Grotesk e Caveat são variáveis e
# recebem o peso pelo eixo "Weight"; o peso padrão do Space Grotesk é o fino
# (300), por isso ele precisa ser sempre informado.
FONTES_PACOTE: dict[str, tuple[str, int | None]] = {
    "titulo": ("spacegrotesk/SpaceGrotesk[wght].ttf", 700),
    "texto": ("inter/Inter[opsz,wght].ttf", 400),
    "texto_forte": ("inter/Inter[opsz,wght].ttf", 700),
    "mono": ("spacemono/SpaceMono-Regular.ttf", None),
    "mono_forte": ("spacemono/SpaceMono-Bold.ttf", None),
    "assinatura": ("caveat/Caveat[wght].ttf", 600),
}
PAPEIS_NEGRITO = frozenset({"titulo", "texto_forte", "mono_forte"})

# Reserva, se as fontes do pacote faltarem: fontes do sistema, em ordem de
# preferência. Sem nenhuma, vale a embutida do Pillow, que cobre o alfabeto
# latino com acentos — o passaporte sai legível em qualquer contêiner.
FONTES_CANDIDATAS = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/segoeuib.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
)
FONTES_MONO = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "C:/Windows/Fonts/consola.ttf",
    "C:/Windows/Fonts/cour.ttf",
)


def _nome_do_eixo(eixo: dict) -> str:
    nome = eixo.get("name", b"")
    return (nome.decode("latin-1") if isinstance(nome, bytes) else str(nome)).lower()


def _fonte_do_pacote(papel: str, tamanho: int) -> ImageFont.FreeTypeFont | None:
    """A fonte do pacote para o papel, já no peso certo; None se não der."""
    arquivo, peso = FONTES_PACOTE[papel]
    caminho = PASTA_FONTES / arquivo
    if not caminho.is_file():
        return None
    try:
        fonte = ImageFont.truetype(str(caminho), tamanho)
    except OSError:
        return None
    if peso is None:
        return fonte
    try:
        valores = []
        for eixo in fonte.get_variation_axes():
            nome = _nome_do_eixo(eixo)
            if nome.startswith("weight"):
                alvo = peso
            elif nome.startswith("optical"):
                # O tamanho óptico (Inter: 14 a 32) acompanha o do texto.
                alvo = tamanho
            else:
                alvo = eixo["default"]
            valores.append(max(eixo["minimum"], min(eixo["maximum"], alvo)))
        fonte.set_variation_by_axes(valores)
    except (OSError, AttributeError, KeyError):
        # Sem suporte a fontes variáveis o arquivo sairia no peso padrão — no
        # Space Grotesk, o fino. A fonte do sistema fica melhor.
        return None
    return fonte


def _carregar(papel: str, tamanho: int) -> Fonte:
    fonte = _fonte_do_pacote(papel, tamanho)
    if fonte is not None:
        return fonte
    if papel.startswith("mono"):
        return _fonte_mono(tamanho)
    return _fonte(tamanho, negrito=papel in PAPEIS_NEGRITO)


class _Fontes:
    """As fontes de uma imagem, carregadas uma vez por papel e tamanho.

    O cache vale só para uma geração: objetos de fonte não são compartilhados
    entre requisições, que podem rodar em threads diferentes.
    """

    def __init__(self) -> None:
        self._cache: dict[tuple[str, int], Fonte] = {}

    def __call__(self, papel: str, tamanho: int) -> Fonte:
        chave = (papel, tamanho)
        if chave not in self._cache:
            self._cache[chave] = _carregar(papel, tamanho)
        return self._cache[chave]


def _fonte(tamanho: int, negrito: bool = False) -> Fonte:
    """Fonte do sistema (reserva)."""
    for caminho in FONTES_CANDIDATAS:
        arquivo = Path(caminho)
        if not arquivo.is_file():
            continue
        nome = arquivo.name.lower()
        e_negrito = "bold" in nome or nome.endswith("bd.ttf") or nome.endswith("b.ttf")
        if negrito != e_negrito:
            continue
        try:
            return ImageFont.truetype(str(arquivo), tamanho)
        except OSError:
            continue
    return ImageFont.load_default(size=tamanho)


def _fonte_mono(tamanho: int) -> Fonte:
    """Fonte monoespaçada do sistema (reserva)."""
    for caminho in FONTES_MONO:
        if Path(caminho).is_file():
            try:
                return ImageFont.truetype(caminho, tamanho)
            except OSError:
                continue
    return ImageFont.load_default(size=tamanho)


def _encurtar(
    desenho: ImageDraw.ImageDraw,
    texto: str,
    fonte: Fonte,
    largura_max: int,
) -> str:
    if desenho.textlength(texto, font=fonte) <= largura_max:
        return texto
    while texto and desenho.textlength(texto + "…", font=fonte) > largura_max:
        texto = texto[:-1]
    return texto + "…"


def _pontos(valor: object) -> str:
    """"171.00" → "171"; "85.50" → "85,5": como os pontos aparecem na tela."""
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError):
        return str(valor)
    texto = f"{numero.normalize():f}" if numero == numero.to_integral() else f"{numero:.2f}"
    return texto.rstrip("0").rstrip(".").replace(".", ",") if "." in texto else texto


def _espacado(texto: str) -> str:
    """Caixa alta com espaço entre letras, como nos títulos do modelo."""
    return " ".join(texto.upper())


def _mrz(texto: str, tamanho: int) -> str:
    """Linha de máquina dos passaportes: sem acento, separadores viram "<"."""
    sem_acento = "".join(
        letra
        for letra in unicodedata.normalize("NFKD", texto)
        if not unicodedata.combining(letra)
    ).upper()
    limpo = "".join(letra if letra.isalnum() else "<" for letra in sem_acento)
    return limpo.ljust(tamanho, "<")[:tamanho]


def _colar_foto(imagem: Image.Image, foto_path: str | None, caixa: tuple[int, int, int, int]) -> bool:
    """Cola a foto do colaborador na caixa da página de identificação."""
    if not foto_path:
        return False
    try:
        arquivo = caminho_absoluto(foto_path)
    except ValueError:
        return False
    if not arquivo.is_file():
        return False

    largura, altura = caixa[2] - caixa[0], caixa[3] - caixa[1]
    try:
        foto = Image.open(arquivo).convert("RGB")
    except OSError:
        return False
    # Recorte central na proporção da caixa, como uma foto 3x4.
    proporcao = largura / altura
    if foto.width / foto.height > proporcao:
        nova = int(foto.height * proporcao)
        foto = foto.crop(((foto.width - nova) // 2, 0, (foto.width + nova) // 2, foto.height))
    else:
        nova = int(foto.width / proporcao)
        foto = foto.crop((0, (foto.height - nova) // 2, foto.width, (foto.height + nova) // 2))
    imagem.paste(foto.resize((largura, altura), Image.Resampling.LANCZOS), caixa[:2])
    return True


def _circulo_tracejado(
    desenho: ImageDraw.ImageDraw, centro: tuple[int, int], raio: int, cor: tuple[int, int, int]
) -> None:
    caixa = (centro[0] - raio, centro[1] - raio, centro[0] + raio, centro[1] + raio)
    for inicio in range(0, 360, 12):
        desenho.arc(caixa, inicio, inicio + 6, fill=cor, width=3)


def _guilloche(
    imagem: Image.Image,
    caixa: tuple[int, int, int, int],
    cor: tuple[int, int, int],
    *,
    centro_x: float = 0.5,
    rx: float,
    ry: float,
    elipses: int = 40,
    ondas: int = 9,
    amplitude: float,
    periodo: float,
    opacidade: float = 0.07,
    raio_canto: int = 0,
) -> None:
    """Fundo de segurança das páginas, como no modelo e na tela do passaporte.

    Uma rosácea de elipses giradas juntas meia volta e linhas onduladas de cima
    a baixo, em traço fino e quase transparente. É desenhado em escala dupla e
    reduzido, para o traço sair liso; ``centro_x`` é a posição da rosácea na
    largura da caixa (0 a 1).
    """
    escala = 2
    largura, altura = caixa[2] - caixa[0], caixa[3] - caixa[1]
    mascara = Image.new("L", (largura * escala, altura * escala), 0)
    traco = ImageDraw.Draw(mascara)

    cx, cy = largura * centro_x * escala, altura / 2 * escala
    for indice in range(elipses):
        angulo = math.pi * indice / elipses
        cos_a, sen_a = math.cos(angulo), math.sin(angulo)
        pontos = []
        for passo in range(121):
            t = 2 * math.pi * passo / 120
            x, y = rx * math.cos(t), ry * math.sin(t)
            pontos.append(
                (cx + (x * cos_a - y * sen_a) * escala, cy + (x * sen_a + y * cos_a) * escala)
            )
        traco.line(pontos, fill=255, width=escala)

    for linha in range(ondas):
        base = altura * (linha + 0.5) / ondas
        fase = linha * 1.3
        pontos = [
            (x * escala, (base + amplitude * math.sin(2 * math.pi * x / periodo + fase)) * escala)
            for x in range(0, largura + 6, 5)
        ]
        traco.line(pontos, fill=255, width=escala)

    mascara = mascara.resize((largura, altura), Image.Resampling.LANCZOS)
    mascara = mascara.point(lambda valor: round(valor * opacidade))
    if raio_canto:
        # Nada de traço fora do papel nos cantos arredondados.
        recorte = Image.new("L", (largura, altura), 0)
        ImageDraw.Draw(recorte).rounded_rectangle(
            (0, 0, largura - 1, altura - 1), radius=raio_canto, fill=255
        )
        mascara = ImageChops.multiply(mascara, recorte)
    imagem.paste(Image.new("RGB", (largura, altura), cor), caixa[:2], mascara)


def _carimbo(atitude: str) -> Image.Image | None:
    arquivo = PASTA_CARIMBOS / f"{atitude.lower()}.png"
    if not arquivo.is_file():
        return None
    try:
        return Image.open(arquivo).convert("RGBA")
    except OSError:
        return None


def gerar(dados: dict) -> bytes:
    """Monta o passaporte em PNG.

    ``dados`` vem de ``PassaporteSaida`` convertido em dicionário.
    """
    imagem = Image.new("RGB", (LARGURA, ALTURA), MARINHO)
    desenho = ImageDraw.Draw(imagem)
    fonte = _Fontes()
    margem = 72

    # --- Cabeçalho -------------------------------------------------------
    desenho.text(
        (margem, 64),
        _espacado("Meu passaporte da qualidade"),
        font=fonte("texto_forte", 21),
        fill=AMARELO,
    )
    primeiro_nome = (dados["nome_completo"].split() or ["Tripulante"])[0]
    fonte_titulo = fonte("titulo", 52)
    # Como na tela: quem carimbou todas as estações vê a jornada como concluída.
    concluiu = bool(dados["total_estacoes"]) and (
        dados["estacoes_concluidas"] == dados["total_estacoes"]
    )
    saudacao = "Jornada concluída" if concluiu else "Boa jornada"
    desenho.text(
        (margem, 104),
        _encurtar(desenho, f"{saudacao}, {primeiro_nome}!", fonte_titulo, LARGURA - 2 * margem),
        font=fonte_titulo,
        fill=BRANCO,
    )
    fonte_campanha = fonte("texto", 26)
    desenho.text(
        (margem, 178),
        _encurtar(desenho, dados["campanha"], fonte_campanha, LARGURA - 2 * margem),
        font=fonte_campanha,
        fill=BRANCO_SUAVE,
    )

    total = dados["total_estacoes"] or 1
    concluidas = dados["estacoes_concluidas"]
    barra_x0, barra_x1, barra_y = margem, LARGURA - margem - 130, 246
    desenho.rounded_rectangle(
        (barra_x0, barra_y, barra_x1, barra_y + 16), radius=8, fill=(52, 66, 96)
    )
    preenchido = barra_x0 + int((barra_x1 - barra_x0) * concluidas / total)
    if preenchido > barra_x0:
        desenho.rounded_rectangle(
            (barra_x0, barra_y, preenchido, barra_y + 16), radius=8, fill=AMARELO
        )
    # Âncoras "lm" e "ls": alinham pelo meio da barra e pela linha de base,
    # porque fontes diferentes têm alturas diferentes.
    desenho.text(
        (barra_x1 + 24, barra_y + 8),
        f"{concluidas} de {total}",
        font=fonte("titulo", 28),
        fill=BRANCO,
        anchor="lm",
    )
    pontos = _pontos(dados["pontos_confirmados"])
    fonte_pontos = fonte("titulo", 30)
    desenho.text((margem, 316), pontos, font=fonte_pontos, fill=AMARELO, anchor="ls")
    desenho.text(
        (margem + desenho.textlength(pontos, font=fonte_pontos) + 12, 316),
        "pontos no ranking",
        font=fonte("texto", 26),
        fill=BRANCO_SUAVE,
        anchor="ls",
    )

    # --- Página de identificação ------------------------------------------
    topo = 350
    altura_pagina = 476
    desenho.rounded_rectangle(
        (margem, topo, LARGURA - margem, topo + altura_pagina), radius=22, fill=PAPEL
    )
    desenho.rounded_rectangle(
        (margem, topo, LARGURA - margem, topo + 58), radius=22, fill=MARINHO, outline=(52, 66, 96)
    )
    desenho.rectangle((margem, topo + 30, LARGURA - margem, topo + 58), fill=MARINHO)
    desenho.text(
        (margem + 28, topo + 29),
        _espacado("Passaporte da qualidade"),
        font=fonte("texto_forte", 17),
        fill=DOURADO,
        anchor="lm",
    )
    hashtag = dados.get("hashtag") or "#SDQ26"
    fonte_hashtag = fonte("titulo", 24)
    desenho.text(
        (LARGURA - margem - 28, topo + 29),
        hashtag,
        font=fonte_hashtag,
        fill=BRANCO,
        anchor="rm",
    )

    # Fundo de segurança sob dados e assinatura; a linha de máquina fica lisa.
    _guilloche(
        imagem,
        (margem, topo + 58, LARGURA - margem, topo + 400),
        MARINHO,
        centro_x=0.62,
        rx=300,
        ry=160,
        amplitude=10,
        periodo=330,
    )

    caixa_foto = (margem + 28, topo + 86, margem + 28 + 170, topo + 86 + 210)
    if not _colar_foto(imagem, dados.get("_foto_path"), caixa_foto):
        desenho.rectangle(caixa_foto, fill=(255, 252, 245))
        # Sem foto, a moldura ganha o guilhoché laranja do modelo.
        _guilloche(
            imagem,
            caixa_foto,
            LARANJA,
            rx=70,
            ry=34,
            elipses=28,
            amplitude=6,
            periodo=62,
            opacidade=0.2,
        )
        iniciais = "".join(parte[0] for parte in dados["nome_completo"].split()[:2]).upper()
        desenho.text(
            ((caixa_foto[0] + caixa_foto[2]) // 2, (caixa_foto[1] + caixa_foto[3]) // 2),
            iniciais,
            font=fonte("titulo", 64),
            fill=TINTA,
            anchor="mm",
        )
    desenho.rectangle(caixa_foto, outline=TINTA_MARINHO, width=2)

    coluna = caixa_foto[2] + 40
    largura_coluna = LARGURA - margem - 28 - coluna
    metade = largura_coluna // 2
    rotulo, valor = fonte("texto_forte", 15), fonte("titulo", 26)
    # Linhas da página: (rótulo, valor) ocupando a coluna toda, ou dois pares
    # lado a lado, como RE e turno no modelo.
    linhas: list[list[tuple[str, str]]] = [
        [("PASSAPORTE Nº", f"SDQ26-{dados['matricula']}")],
        [("NOME COMPLETO", dados["nome_completo"])],
        [("RE", dados["matricula"]), ("TURNO", dados.get("turno") or "—")],
        [("ÁREA / SETOR", dados.get("setor") or "—")],
    ]
    y = topo + 80
    for pares in linhas:
        largura_par = largura_coluna if len(pares) == 1 else metade - 12
        for posicao, (titulo, conteudo) in enumerate(pares):
            x = coluna + posicao * metade
            desenho.text((x, y), titulo, font=rotulo, fill=CINZA_PAPEL)
            desenho.text(
                (x, y + 20),
                _encurtar(desenho, conteudo, valor, largura_par),
                font=valor,
                fill=TINTA_MARINHO,
            )
        y += 58

    # Assinatura do titular, em Caveat, como na página do pacote.
    largura_util = LARGURA - 2 * margem - 56
    assinatura = fonte("assinatura", 44)
    linha_assinatura = topo + 366
    desenho.text(
        (margem + 28, linha_assinatura - 6),
        _encurtar(desenho, dados["nome_completo"], assinatura, largura_util),
        font=assinatura,
        fill=TINTA_MARINHO,
        anchor="ls",
    )
    desenho.line(
        (margem + 28, linha_assinatura, LARGURA - margem - 28, linha_assinatura),
        fill=(150, 160, 182),
        width=2,
    )
    desenho.text(
        (margem + 28, linha_assinatura + 8),
        _espacado("Assinatura do titular"),
        font=fonte("texto_forte", 12),
        fill=CINZA_PAPEL,
    )

    mono = fonte("mono", 22)
    separador = topo + 400
    desenho.line(
        (margem, separador, LARGURA - margem, separador), fill=(220, 212, 196), width=2
    )
    desenho.text(
        (margem + 28, separador + 12),
        f"P<SDQ26{_mrz(dados['nome_completo'], 30)}",
        font=mono,
        fill=TINTA_MARINHO,
    )
    desenho.text(
        (margem + 28, separador + 40),
        f"{_mrz(dados['matricula'], 9)}<<MALLORY<QUALIDADE<2026<<<<<0{concluidas}",
        font=mono,
        fill=TINTA_MARINHO,
    )

    # --- Carimbos ---------------------------------------------------------
    topo = 350 + altura_pagina + 24
    altura_pagina = 430
    desenho.rounded_rectangle(
        (margem, topo, LARGURA - margem, topo + altura_pagina), radius=22, fill=PAPEL
    )
    _guilloche(
        imagem,
        (margem, topo, LARGURA - margem, topo + altura_pagina),
        MARINHO,
        centro_x=0.4,
        rx=330,
        ry=176,
        amplitude=10,
        periodo=330,
        opacidade=0.06,
        raio_canto=22,
    )
    desenho.text(
        (margem + 28, topo + 34),
        _espacado("Carimbos da jornada"),
        font=fonte("texto_forte", 17),
        fill=TINTA_MARINHO,
        anchor="lm",
    )
    desenho.text(
        (LARGURA - margem - 28, topo + 34),
        f"{concluidas}/{total}",
        font=fonte("mono_forte", 22),
        fill=TINTA_MARINHO,
        anchor="rm",
    )
    desenho.line(
        (margem + 28, topo + 58, LARGURA - margem - 28, topo + 58), fill=(220, 212, 196), width=2
    )

    estacoes = dados["estacoes"][:6]
    largura_celula = (LARGURA - 2 * margem) // 3
    lado = 172
    for indice, estacao in enumerate(estacoes):
        linha, coluna_grade = divmod(indice, 3)
        centro_x = margem + largura_celula * coluna_grade + largura_celula // 2
        centro_y = topo + 156 + linha * 182
        concluida = estacao["status"] == "CONCLUIDA"
        carimbo = _carimbo(str(estacao["atitude"])) if concluida else None

        if carimbo is not None:
            reduzido = carimbo.resize((lado, lado), Image.Resampling.LANCZOS)
            # O recorte tem fundo transparente: só a tinta vai para o papel.
            imagem.paste(reduzido, (centro_x - lado // 2, centro_y - lado // 2), reduzido)
        else:
            _circulo_tracejado(desenho, (centro_x, centro_y), 76, (190, 184, 172))
            desenho.text(
                (centro_x, centro_y - 4),
                f"ESTAÇÃO 0{estacao['ordem']}",
                font=fonte("texto_forte", 15),
                fill=CINZA_PAPEL,
                anchor="ms",
            )
            desenho.text(
                (centro_x, centro_y + 6),
                str(estacao["atitude"]).capitalize(),
                font=fonte("titulo", 24),
                fill=(120, 120, 120),
                anchor="mt",
            )

    # --- Rodapé ----------------------------------------------------------
    rodape = (
        "Jornada concluída!"
        if dados["selo"]
        else "A cada estação concluída, você concorre aos brindes do dia."
    )
    desenho.text(
        (LARGURA // 2, ALTURA - 24), rodape, font=fonte("texto", 22), fill=BRANCO_SUAVE,
        anchor="ms",
    )

    # Uma linha fina laranja fecha a peça, como nas artes da campanha.
    desenho.rectangle((0, ALTURA - 8, LARGURA, ALTURA), fill=LARANJA)

    saida = io.BytesIO()
    imagem.save(saida, format="PNG", optimize=True)
    return saida.getvalue()
