from django.shortcuts import render

from core.permissions import staff_required


@staff_required()
def dashboard(request):
    return render(request, "console/dashboard.html")
