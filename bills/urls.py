from django.urls import path

from . import views
from .scan_views import scan

app_name = "bills"

urlpatterns = [
    path("", views.index, name="index"),
    path("manual/", views.manual, name="manual"),
    path("scan/", scan, name="scan"),
    path("calculate/", views.calculate, name="calculate"),
    path("edit/", views.edit, name="edit"),
    path("invoice/", views.invoice, name="invoice"),
]