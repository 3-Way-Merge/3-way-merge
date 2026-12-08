"""F08: 위키 CRUD · 직접 편집 저장(user_edited 보호, 409 충돌 방지) API 뷰 (구현 예정)."""

from rest_framework import generics, serializers

from wiki.models import Job


class JobSerializer(serializers.ModelSerializer):
    job_id = serializers.UUIDField(source="id", read_only=True)

    class Meta:
        model = Job
        fields = [
            "job_id",
            "job_type",
            "status",
            "result_summary",
            "error_message",
            "started_at",
            "finished_at",
        ]


class JobDetailView(generics.RetrieveAPIView):
    queryset = Job.objects.all()
    serializer_class = JobSerializer
    lookup_url_kwarg = "job_id"
