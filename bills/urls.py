from django.urls import path

from . import views

app_name = "bills"

urlpatterns = [
    path("", views.index, name="index"),
    path("manual/", views.manual, name="manual"),
    path("calculate/", views.calculate, name="calculate"),
    path("edit/", views.edit, name="edit"),
]
