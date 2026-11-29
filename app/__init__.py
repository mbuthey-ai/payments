"""Application de suivi des paiements mensuels."""
import os
import secrets

from flask import Flask, redirect, url_for
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
migrate = Migrate()

DEFAULT_DATABASE_URL = "postgresql+psycopg://localhost:5432/paiements"


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL),
        SECRET_KEY=os.environ.get("SECRET_KEY", secrets.token_hex(16)),
        JSON_AS_ASCII=False,
    )
    if config:
        app.config.update(config)

    db.init_app(app)
    migrate.init_app(app, db)

    from . import models  # noqa: F401  (enregistre les modèles)
    from .filters import register_filters
    from .routes.api import bp as api_bp
    from .routes.ordres import bp as ordres_bp
    from .routes.paiements import bp as paiements_bp
    from .routes.rapports import bp as rapports_bp
    from .routes.referentiels import bp as referentiels_bp
    from .cli import register_cli

    register_filters(app)
    register_cli(app)
    app.register_blueprint(paiements_bp)
    app.register_blueprint(ordres_bp)
    app.register_blueprint(referentiels_bp)
    app.register_blueprint(rapports_bp)
    app.register_blueprint(api_bp)

    @app.route("/")
    def index():
        return redirect(url_for("paiements.liste"))

    return app
