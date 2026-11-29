"""B1e-008: a Postgres password containing "/" breaks DatabaseConfig.local_url (run from backend/ with PYTHONPATH=.)."""
import environ

from config.databases import DatabaseConfig

for pw in ["p@ss:word", "a/b", "x#y?z", "pa/ss@w"]:
    url = DatabaseConfig.local_url("db", 5432, "lc", "lc", pw)
    try:
        c = DatabaseConfig(environ.Env(), conn_max_age=0)._config(url)
        print(repr(pw), "-> HOST", c["HOST"], "PASSWORD", "ok" if c["PASSWORD"] == pw else "WRONG")
    except Exception as e:
        print(repr(pw), "ERROR", type(e).__name__, e)
