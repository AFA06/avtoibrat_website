from django.urls import path

from . import device_request_views as views

app_name = "device_requests"

urlpatterns = [
    path("", views.request_list, name="list"),
    path("student/<int:pk>/", views.request_create, name="create"),
    path("<int:pk>/decide/", views.request_decide, name="decide"),
    path("<int:pk>/cancel/", views.request_cancel, name="cancel"),
]
