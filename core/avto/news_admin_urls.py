from django.urls import path

from . import news_admin_views as views

app_name = "news_admin"

urlpatterns = [
    path("", views.news_list, name="list"),
    path("new/", views.news_form, name="create"),
    path("<int:pk>/", views.news_form, name="edit"),
    path("<int:pk>/<str:action>/", views.news_action, name="action"),
]
