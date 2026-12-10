from django.db import transaction
from django.db.models import Max
from pydantic import ValidationError
from rest_framework import generics, serializers

from wiki.locks import advisory_xact_lock
from wiki.models import WikiSchema
from wiki.schema.rules import RulesJson


def next_revision(name: str) -> int:
    """같은 이름 스키마의 다음 개정 번호. 처음이면 1."""
    latest = WikiSchema.objects.filter(name=name).aggregate(n=Max("revision"))["n"]
    return (latest or 0) + 1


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
        # 같은 이름을 동시에 만들어도 revision이 겹치지 않도록 이름별로 직렬화한다
        with transaction.atomic():
            advisory_xact_lock(f"schema:{validated_data['name']}")
            validated_data["revision"] = next_revision(validated_data["name"])
            return super().create(validated_data)


class WikiSchemaListView(generics.ListCreateAPIView):
    queryset = WikiSchema.objects.order_by("created_at", "id")
    serializer_class = WikiSchemaSerializer
