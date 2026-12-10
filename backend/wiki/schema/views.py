from pydantic import ValidationError
from rest_framework import generics, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from wiki.models import WikiSchema
from wiki.schema.rules import RulesJson
from wiki.schema.services import chat_schema, next_revision


def pydantic_errors(exc: ValidationError) -> list[str]:
    return [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]


class WikiSchemaSerializer(serializers.ModelSerializer):
    class Meta:
        model = WikiSchema
        fields = ["id", "name", "mode", "revision", "rules_json", "created_at"]
        read_only_fields = ["id", "revision", "created_at"]

    def validate_rules_json(self, value):
        try:
            return RulesJson.model_validate(value).model_dump()
        except ValidationError as exc:
            raise serializers.ValidationError(pydantic_errors(exc)) from exc

    def create(self, validated_data):
        validated_data["revision"] = next_revision(validated_data["name"])
        return super().create(validated_data)


class WikiSchemaListView(generics.ListCreateAPIView):
    queryset = WikiSchema.objects.order_by("created_at", "id")
    serializer_class = WikiSchemaSerializer


class SchemaChatRequestSerializer(serializers.Serializer):
    schema_id = serializers.PrimaryKeyRelatedField(
        queryset=WikiSchema.objects.all(), required=False, allow_null=True
    )
    message = serializers.CharField()


class SchemaChatView(APIView):
    def post(self, request):
        serializer = SchemaChatRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        base = serializer.validated_data.get("schema_id")
        schema, reply = chat_schema(base and base.pk, serializer.validated_data["message"])
        return Response({"schema": WikiSchemaSerializer(schema).data, "reply": reply})
