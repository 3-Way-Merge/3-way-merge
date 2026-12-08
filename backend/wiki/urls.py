from django.urls import path

from wiki.views import JobDetailView

urlpatterns = [
    path("jobs/<uuid:job_id>/", JobDetailView.as_view(), name="job-detail"),
]
