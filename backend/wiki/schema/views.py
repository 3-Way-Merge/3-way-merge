from rest_framework import generics, serializers

from wiki.models import WikiSchema


class WikiSchemaSerializer(serializers.ModelSerializer):
    class Meta:
        model = WikiSchema
        fields = ["id", "name", "mode", "revision", "rules_json", "created_at"]


class WikiSchemaListView(generics.ListAPIView):
    queryset = WikiSchema.objects.order_by("created_at", "id")
    serializer_class = WikiSchemaSerializer
