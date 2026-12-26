import os
import re
import sys

# Insert project root directory into sys.path
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '../../'))
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from flask import Flask
from flask_cors import CORS

from server.main.debug.debug import debug_bp
from server.main.health_check import health_check_bp
from server.main.users.user_handling import auth_bp
from server.main.videos.group_handling import groups_bp
from server.main.videos.playlists import playlist_bp
from server.main.videos.subscription import subscriptions_bp
from server.main.videos.ticket import tickets_bp
from server.main.videos.videos import videos_bp
from server.main.videos.watch_items import watch_items_bp

# The sites that may use the API with a visitor's session: the live sites, and any port of this computer.
DEFAULT_ALLOWED_ORIGINS = ['https://the-jar-team.github.io', re.compile(r'http://(localhost|127\.0\.0\.1)(:\d+)?$')]


def get_allowed_origins():
    """
    Reads CORS_ALLOWED_ORIGINS: complete origins separated by commas, which replace the default ones.
    Patterns are refused, because one that is too wide would let any site act for a signed-in user.
    """
    origins = [origin.strip().rstrip('/') for origin in os.getenv('CORS_ALLOWED_ORIGINS', '').split(',') if origin.strip()]
    for origin in origins:
        if not re.fullmatch(r'https?://[\w.-]+(:\d+)?', origin):
            raise ValueError(f'CORS_ALLOWED_ORIGINS: "{origin}" is not an origin like https://example.com')
    return origins or DEFAULT_ALLOWED_ORIGINS


app = Flask(__name__)
CORS(app, origins=get_allowed_origins(), supports_credentials=True)


# --- Blueprint Registration ---
# All blueprints are now registered with the '/api' prefix.

app.register_blueprint(auth_bp, url_prefix='/api')
app.register_blueprint(playlist_bp, url_prefix='/api')
app.register_blueprint(videos_bp, url_prefix='/api')
app.register_blueprint(subscriptions_bp, url_prefix='/api')
app.register_blueprint(watch_items_bp, url_prefix='/api')
app.register_blueprint(tickets_bp, url_prefix='/api')

# Nested prefixes are now under /api as well
app.register_blueprint(groups_bp, url_prefix='/api/group')
app.register_blueprint(debug_bp, url_prefix='/api/debug')

# Health checks are often kept at the root for simplicity, so we leave it here.
app.register_blueprint(health_check_bp, url_prefix='/api')


if __name__ == '__main__':
    # When running in Cloud Run, Google sets the PORT environment variable.
    # Use it if it exists, otherwise default to a local port like 5000.
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)