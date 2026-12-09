"""The home-screen app: «Share → Add to Home Screen» opens AvtoIbrat full screen, without Safari's bars.

The scope is the whole site, so moving between the dashboard, tests, login and admin never leaves the app
(a page outside the scope is what makes iPhone show the ✕ bar and the back / share / reload buttons).
"""
from django.http import JsonResponse
from django.templatetags.static import static
from django.views.decorators.cache import cache_control

THEME = "#0d2530"


@cache_control(max_age=3600, public=True)
def manifest(request):
    data = {
        "id": "/",
        "name": "AvtoIbrat",
        "short_name": "AvtoIbrat",
        "description": "Avtoibrat avtomaktabi: imtihon testlari va darslar",
        "start_url": "/dashboard/?source=app",
        "scope": "/",
        "display": "standalone",
        "orientation": "any",
        "background_color": THEME,
        "theme_color": THEME,
        "icons": [
            {"src": static("brand/app-192.png"), "sizes": "192x192", "type": "image/png"},
            {"src": static("brand/app-512.png"), "sizes": "512x512", "type": "image/png"},
            {"src": static("brand/app-maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            {"src": static("brand/apple-touch-icon.png"), "sizes": "180x180", "type": "image/png"},
        ],
    }
    response = JsonResponse(data, json_dumps_params={"ensure_ascii": False})
    response["Content-Type"] = "application/manifest+json"
    return response
