from django.shortcuts import get_object_or_404
from rest_framework import generics, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from wiki.models import WikiPage, WikiVersion
from wiki.review.services import rollback
from wiki.views import WikiPageDetailSerializer


class VersionSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = WikiVersion
        fields = ["id", "version_no", "body_md", "change_summary", "author_type", "created_at"]


class VersionListView(generics.ListAPIView):
    """버전 목록. Diff는 프론트엔드가 두 버전의 `body_md`로 계산한다."""

    serializer_class = VersionSummarySerializer

    def get_queryset(self):
        page = get_object_or_404(WikiPage, pk=self.kwargs["page_id"])
        return WikiVersion.objects.filter(wiki_page=page).order_by("-version_no")


class RollbackRequestSerializer(serializers.Serializer):
    version_no = serializers.IntegerField(min_value=1)


class RollbackView(APIView):
    def post(self, request, page_id):
        serializer = RollbackRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        page = rollback(page_id, serializer.validated_data["version_no"])
        return Response(WikiPageDetailSerializer(page).data)
