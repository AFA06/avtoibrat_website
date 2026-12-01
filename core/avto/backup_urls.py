from django.urls import path

from . import backup_views as views

app_name = "backup"

urlpatterns = [
    path("", views.backup_page, name="index"),
    path("download/", views.backup_download, name="download"),
]
