from django.urls import path

from . import security_views as views

app_name = "security"

urlpatterns = [
    path("", views.alerts_page, name="index"),
    path("<int:pk>/unlock/", views.unlock, name="unlock"),
]
