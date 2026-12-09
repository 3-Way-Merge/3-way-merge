from django.urls import path

from wiki.schema.views import WikiSchemaListView
from wiki.views import JobDetailView

urlpatterns = [
    path("jobs/<uuid:job_id>/", JobDetailView.as_view(), name="job-detail"),
    path("schemas/", WikiSchemaListView.as_view(), name="schema-list"),
]
