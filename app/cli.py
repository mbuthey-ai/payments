"""Commandes : `flask --app app creer-base`."""
import click
import psycopg
from sqlalchemy.engine import make_url


def register_cli(app):
    @app.cli.command("creer-base")
    def creer_base():
        """Crée la base PostgreSQL de l'application si elle n'existe pas encore."""
        url = make_url(app.config["SQLALCHEMY_DATABASE_URI"])
        nom = url.database
        params = {k: v for k, v in {
            "host": url.host, "port": url.port, "user": url.username, "password": url.password,
        }.items() if v}
        with psycopg.connect(dbname="postgres", autocommit=True, **params) as conn:
            existe = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (nom,)).fetchone()
            if existe:
                click.echo(f"La base « {nom} » existe déjà.")
                return
            conn.execute(f'CREATE DATABASE "{nom}"')
            click.echo(f"Base « {nom} » créée.")
