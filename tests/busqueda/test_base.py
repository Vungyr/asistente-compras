from busqueda.base import conninfo_de_la_base, sql_del_esquema


def test_conninfo_usa_las_variables_y_valores_por_defecto() -> None:
    texto = conninfo_de_la_base({"POSTGRES_USER": "u", "POSTGRES_PASSWORD": "p"})
    assert "host=127.0.0.1" in texto and "port=5432" in texto
    assert "user=u" in texto and "password=p" in texto and "dbname=tienda" in texto


def test_conninfo_permite_otra_base() -> None:
    texto = conninfo_de_la_base({"POSTGRES_DB": "tienda", "POSTGRES_HOST": "db"}, base="otra")
    assert "dbname=otra" in texto and "host=db" in texto


def test_el_esquema_es_idempotente_por_escrito() -> None:
    sql = sql_del_esquema()
    creaciones = [linea for linea in sql.splitlines() if linea.startswith("CREATE ")]
    assert creaciones
    assert all("IF NOT EXISTS" in linea for linea in creaciones)
