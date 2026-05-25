"""Bulk import (preview, commit, template) and the Excel report download."""

from __future__ import annotations

from typing import cast

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import BasePermission
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.catalog.exporters import build_report
from apps.catalog.importers import build_preview, commit_import, template_csv
from apps.catalog.models import ImportJob
from apps.common.audit import record_audit
from apps.common.permissions import HasScope, IsAdminRole, IsOperatorOrAdmin, either


class ImportJobSerializer(serializers.ModelSerializer[ImportJob]):
    class Meta:
        model = ImportJob
        fields = (
            "id", "status", "filename", "total_rows", "to_create", "to_update", "errors",
            "created_count", "updated_count", "created_at", "committed_at",
        )  # fmt: skip
        read_only_fields = fields


class ImportUploadSerializer(serializers.Serializer[dict[str, object]]):
    file = serializers.FileField()


class ImportJobViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet[ImportJob],
):
    """Upload a spreadsheet, review per-row errors, then commit the valid rows."""

    queryset = ImportJob.objects.all()
    serializer_class = ImportJobSerializer
    permission_classes = (IsAdminRole,)
    parser_classes = (MultiPartParser,)

    @extend_schema(request=ImportUploadSerializer, responses={201: ImportJobSerializer})
    @action(detail=False, methods=["post"], url_path="upload")
    def upload(self, request: Request) -> Response:
        data = ImportUploadSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        upload = data.validated_data["file"]
        job = build_preview(upload.name, upload.read(), actor=cast(User, request.user))
        return Response(ImportJobSerializer(job).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=ImportJobSerializer)
    @action(detail=True, methods=["post"], url_path="commit")
    def commit(self, request: Request, pk: str | None = None) -> Response:
        job = commit_import(self.get_object(), actor=cast(User, request.user))
        record_audit(
            "catalog.import_committed", request=request, target=job,
            metadata={"created": job.created_count, "updated": job.updated_count},
        )  # fmt: skip
        return Response(ImportJobSerializer(job).data)

    @extend_schema(request=None, responses=OpenApiTypes.BINARY)
    @action(detail=False, methods=["get"], url_path="template")
    def template(self, request: Request) -> HttpResponse:
        response = HttpResponse(template_csv(), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="products-template.csv"'
        return response


class ExcelExportView(APIView):
    """Download the styled workbook. Also available to API keys with `exports:read`."""

    required_scopes = ("exports:read",)

    def get_permissions(self) -> list[BasePermission]:
        return [either(IsOperatorOrAdmin, HasScope)]

    @extend_schema(responses=OpenApiTypes.BINARY)
    def get(self, request: Request) -> HttpResponse:
        response = HttpResponse(
            build_report(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        response["Content-Disposition"] = 'attachment; filename="marketpulse-report.xlsx"'
        return response
