"""El README declara cada modelo que se puede descargar, con su tamaño y licencia."""

from pathlib import Path

from busqueda.modelos_locales import EMBEDDINGS, REORDENADORES

README = Path("README.md").read_text(encoding="utf-8")


def test_el_readme_declara_los_modelos_por_defecto() -> None:
    from asistente.recursos import EMBEDDINGS_POR_DEFECTO, REORDENADOR_POR_DEFECTO

    for modelo in (EMBEDDINGS[EMBEDDINGS_POR_DEFECTO], REORDENADORES[REORDENADOR_POR_DEFECTO]):
        fila = next(linea for linea in README.splitlines() if modelo.repositorio in linea)
        assert f"{modelo.megabytes} MB" in fila
        assert modelo.licencia in fila


def test_el_readme_nombra_todas_las_opciones() -> None:
    for clave in [*EMBEDDINGS, *REORDENADORES, "ninguno"]:
        assert f"={clave}`" in README
