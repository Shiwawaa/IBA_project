from django.urls import path

from . import views

app_name = "visas"

urlpatterns = [
    path("", views.country_list, name="list"),
    path("pays/<str:code>/", views.country_detail, name="country"),
    path("demande/<int:rule_id>/", views.new_application, name="new"),
    path("mes-demandes/", views.my_applications, name="mine"),
    path("mes-demandes/<str:reference>/", views.application, name="application"),
    path("mes-demandes/<str:reference>/document/<int:document_id>/", views.upload, name="upload"),
    path("mes-demandes/<str:reference>/renvoyer/", views.resubmit, name="resubmit"),
    path("mes-demandes/<str:reference>/visa/", views.granted_visa, name="granted_visa"),
]
