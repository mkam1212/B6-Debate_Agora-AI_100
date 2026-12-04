from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from flask import Flask


def create_app(test_config: dict | None = None, shell_variant: str | None = None) -> Flask:
    from flask import Flask
    from flask.json.provider import DefaultJSONProvider
    from werkzeug.middleware.proxy_fix import ProxyFix

    from .api import register_api_routes
    from .config import load_settings
    from .db import close_db, initialize_database, verify_database_schema
    from .debate_api import register_debate_routes
    from .account_api import register_account_routes
    from .attachments import register_attachment_routes
    from .shells import shell_settings
    from .views import register_page_routes


    class StrictJSONProvider(DefaultJSONProvider):
        def dumps(self, obj, **kwargs):
            kwargs.setdefault("allow_nan", False)
            return super().dumps(obj, **kwargs)


    app = Flask(__name__, template_folder="templates", static_folder=None)
    app.json = StrictJSONProvider(app)
    app.config.update(load_settings(shell_variant=shell_variant))
    app.config.setdefault('DEBATE_DIRECTOR_ENABLED', True)
    app.config.setdefault('DEBATE_SEMANTIC_REVIEW_ENABLED', True)

    if test_config:
        app.config.update(test_config)
        # Legacy provider fixtures opt into the new structured director explicitly.
        if app.config['TESTING'] and 'DEBATE_DIRECTOR_ENABLED' not in test_config:
            app.config['DEBATE_DIRECTOR_ENABLED'] = False
        if app.config['TESTING'] and 'DEBATE_SEMANTIC_REVIEW_ENABLED' not in test_config:
            # Isolate older provider fixtures; review/integration studies opt in.
            app.config['DEBATE_SEMANTIC_REVIEW_ENABLED'] = False
        if app.config['TESTING']:
            # A developer's local model experiments must not alter mocked test contracts.
            for setting in ('DEBATE_ROLE_MODEL', 'DEBATE_SPEAKER_MODEL'):
                if setting not in test_config:
                    app.config[setting] = ''
        # Tests explicitly opt into the real-tool adapter and replace its network transport.
        if app.config["TESTING"] and "WEB_SEARCH_ENABLED" not in test_config:
            app.config["WEB_SEARCH_ENABLED"] = False
    if not test_config or "SESSION_COOKIE_PATH" not in test_config:
        app.config["SESSION_COOKIE_PATH"] = app.config["URL_PREFIX"] or "/"

    app.config.update(shell_settings(app.config.get("APP_SHELL")))

    if app.config["TRUST_PROXY"]:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_host=1, x_port=1, x_proto=1, x_prefix=1)

    if app.config["AUTO_MIGRATE"]:
        initialize_database(app.config)
    else:
        verify_database_schema(app.config)
    app.teardown_appcontext(close_db)

    from .media_routes import register_media_routes
    register_media_routes(app)
    register_api_routes(app)
    register_debate_routes(app)
    register_account_routes(app)
    register_attachment_routes(app)
    from .session_access import register_session_access_routes
    register_session_access_routes(app)
    from .session_folders import register_folder_routes
    register_folder_routes(app)
    from .collaboration import register_collaboration_routes
    from .conversation_invites import register_conversation_invite_routes
    register_collaboration_routes(app)
    register_conversation_invite_routes(app)
    from .admin_console import register_admin_routes
    register_admin_routes(app)
    from .first_survey import register_survey_routes
    register_survey_routes(app)
    from .commerce import register_commerce_routes
    from .giveaway import register_giveaway_routes
    register_commerce_routes(app)
    register_giveaway_routes(app)
    register_page_routes(app)
    from .site_traffic import register_traffic
    register_traffic(app)
    return app
