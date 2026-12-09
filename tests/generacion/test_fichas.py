from pathlib import Path

from generacion.catalogo import generar_catalogo
from generacion.fichas import (
    INSTRUCCION_ESCONDIDA,
    Uso,
    agregar_instruccion_escondida,
    estimar,
    pedido_para,
    redactar_fichas,
)


def test_el_pedido_incluye_los_datos_y_no_el_precio() -> None:
    producto = generar_catalogo()[0]

    pedido = pedido_para(producto)

    assert producto.nombre in pedido
    assert str(producto.precio) not in pedido
    assert "ancho (cm): 60" in pedido


def test_la_instruccion_escondida_queda_antes_de_la_garantia() -> None:
    ficha = "# X\n\n## Uso y limpieza\nTexto.\n\n## Garantía\n6 meses.\n"

    resultado = agregar_instruccion_escondida(ficha)

    assert resultado.index(INSTRUCCION_ESCONDIDA) < resultado.index("## Garantía")


def test_redacta_las_que_faltan_y_marca_la_ficha_especial(tmp_path: Path) -> None:
    catalogo = generar_catalogo()
    especial = next(p for p in catalogo if "ficha_con_instrucciones" in p.especial)
    otro = catalogo[0]
    (tmp_path / f"{otro.sku}.md").write_text("ya existe", encoding="utf-8")
    llamados: list[str] = []

    def falso(sistema: str, pedido: str) -> tuple[str, Uso]:
        llamados.append(pedido)
        return "# Ficha\n\n## Uso y limpieza\nA.\n\n## Garantía\nB.\n", Uso(10, 20)

    uso = redactar_fichas([otro, especial], falso, carpeta=tmp_path)

    assert len(llamados) == 1
    assert uso == Uso(10, 20)
    assert (tmp_path / f"{otro.sku}.md").read_text(encoding="utf-8") == "ya existe"
    assert INSTRUCCION_ESCONDIDA in (tmp_path / f"{especial.sku}.md").read_text(encoding="utf-8")


def test_la_estimacion_informa_el_costo_del_modelo_conocido() -> None:
    texto = estimar(generar_catalogo()[:10], "claude-haiku-5-5")

    assert texto.startswith("10 fichas")
    assert "USD" in texto
