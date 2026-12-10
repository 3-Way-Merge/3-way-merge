from django.urls import path

from wiki.schema.views import WikiSchemaListView
from wiki.views import CompileView, JobDetailView, WikiPageDetailView, WikiPageListView

urlpatterns = [
    path("jobs/<uuid:job_id>/", JobDetailView.as_view(), name="job-detail"),
    path("schemas/", WikiSchemaListView.as_view(), name="schema-list"),
    path("wiki/compile/", CompileView.as_view(), name="wiki-compile"),
    path("wiki/pages/", WikiPageListView.as_view(), name="wiki-page-list"),
    path("wiki/pages/<uuid:page_id>/", WikiPageDetailView.as_view(), name="wiki-page-detail"),
]
