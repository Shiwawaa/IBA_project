from django.urls import path

from . import views

app_name = "travel"

urlpatterns = [
    path("<str:pnr>/", views.notebook, name="notebook"),
    path("<str:pnr>/lu/", views.acknowledge, name="acknowledge"),
    path("<str:pnr>/imprimer/", views.printable, name="printable"),
]
